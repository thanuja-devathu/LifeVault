import { describe, expect, it } from 'vitest'
import type { DocumentOut, JobOut, UploadItem } from '../../types/api'
import {
  hasFinishedUpload,
  isBusy,
  matchResults,
  pollingDocumentIds,
  pollingJobIds,
  summarize,
  summaryText,
  uploadableIds,
} from './upload-selectors'
import { initialUploadState, uploadReducer } from './upload-reducer'
import type { UploadAction, UploadState } from './upload-types'

function file(name: string, size = 10): File {
  return new File([new Uint8Array(size)], name)
}

function doc(overrides: Partial<DocumentOut> = {}): DocumentOut {
  return {
    id: 'doc1',
    original_filename: 'a.pdf',
    extension: 'pdf',
    mime_type: 'application/pdf',
    file_size_bytes: 10,
    sha256: 'x',
    created_at: '',
    modified_at: '',
    indexed_at: null,
    status: 'queued',
    page_count: null,
    language: null,
    category: null,
    summary: null,
    summary_source: null,
    keywords: [],
    error_code: null,
    error_message: null,
    chunk_count: 0,
    ocr_used: false,
    warnings: [],
    collections: [],
    job_id: 'job1',
    can_preview_native: true,
    ...overrides,
  }
}

const ok = { ok: true, reason: null }

function run(...actions: UploadAction[]): UploadState {
  return actions.reduce(uploadReducer, initialUploadState)
}

function accepted(filename: string, uploadedDoc: DocumentOut): UploadItem {
  return {
    filename,
    outcome: 'accepted',
    document: uploadedDoc,
    job_id: uploadedDoc.job_id,
    duplicate_of: null,
    error: null,
  }
}

describe('uploadReducer', () => {
  it('adds valid files as selected and invalid ones with their reason', () => {
    const state = run({
      type: 'add',
      candidates: [
        { id: '1', file: file('a.pdf'), check: ok },
        {
          id: '2',
          file: file('b.exe'),
          check: { ok: false, reason: '.exe files are not supported' },
        },
      ],
    })
    expect(state.entries.map((entry) => entry.phase)).toEqual(['selected', 'invalid'])
    expect(state.entries[1]?.reason).toBe('.exe files are not supported')
    expect(uploadableIds(state)).toEqual(['1'])
  })

  it('ignores the same file added twice', () => {
    const selectedFile = file('a.pdf')
    const state = run(
      { type: 'add', candidates: [{ id: '1', file: selectedFile, check: ok }] },
      { type: 'add', candidates: [{ id: '2', file: selectedFile, check: ok }] },
    )
    expect(state.entries).toHaveLength(1)
  })

  it('removes entries and clears', () => {
    const base: UploadAction = {
      type: 'add',
      candidates: [
        { id: '1', file: file('a.pdf'), check: ok },
        { id: '2', file: file('b.pdf'), check: ok },
      ],
    }
    expect(run(base, { type: 'remove', id: '1' }).entries.map((entry) => entry.id)).toEqual(['2'])
    expect(run(base, { type: 'clear' }).entries).toEqual([])
  })

  it('handles per-file outcomes without blocking the others', () => {
    const state = run(
      {
        type: 'add',
        candidates: [
          { id: '1', file: file('a.pdf'), check: ok },
          { id: '2', file: file('b.pdf'), check: ok },
          { id: '3', file: file('c.pdf'), check: ok },
        ],
      },
      { type: 'uploadStarted', ids: ['1', '2', '3'] },
      {
        type: 'uploadResults',
        results: [
          { id: '1', item: accepted('a.pdf', doc({ status: 'validating' })) },
          {
            id: '2',
            item: {
              filename: 'b.pdf',
              outcome: 'duplicate',
              document: null,
              job_id: null,
              duplicate_of: { id: 'old', original_filename: 'old.pdf' },
              error: null,
            },
          },
          {
            id: '3',
            item: {
              filename: 'c.pdf',
              outcome: 'rejected',
              document: null,
              job_id: null,
              duplicate_of: null,
              error: { code: 'FILE_TOO_LARGE', message: 'Too big' },
            },
          },
        ],
      },
    )
    const [firstEntry, secondEntry, thirdEntry] = state.entries
    expect(firstEntry).toMatchObject({
      phase: 'processing',
      stage: 'validating',
      documentId: 'doc1',
      jobId: 'job1',
    })
    expect(secondEntry).toMatchObject({
      phase: 'duplicate',
      duplicateOf: { original_filename: 'old.pdf' },
    })
    expect(thirdEntry).toMatchObject({ phase: 'rejected', reason: 'Too big' })
  })

  it('treats an upload request failure as retryable', () => {
    const state = run(
      { type: 'add', candidates: [{ id: '1', file: file('a.pdf'), check: ok }] },
      { type: 'uploadStarted', ids: ['1'] },
      { type: 'uploadFailed', ids: ['1'], message: 'offline' },
    )
    expect(state.entries[0]).toMatchObject({ phase: 'error', reason: 'offline' })
    expect(uploadableIds(state)).toEqual(['1'])
  })

  it('tracks real stages from polling and never invents progress', () => {
    const base = run(
      { type: 'add', candidates: [{ id: '1', file: file('a.pdf'), check: ok }] },
      { type: 'uploadResults', results: [{ id: '1', item: accepted('a.pdf', doc()) }] },
    )
    const extracting = uploadReducer(base, {
      type: 'statusUpdate',
      documents: [doc({ status: 'extracting' })],
    })
    expect(extracting.entries[0]).toMatchObject({
      phase: 'processing',
      stage: 'extracting',
      progress: null,
    })

    const job = { document_id: 'doc1', progress_value: 0.4 } as JobOut
    const measured = uploadReducer(extracting, {
      type: 'statusUpdate',
      documents: [doc({ status: 'embedding' })],
      jobs: [job],
    })
    expect(measured.entries[0]).toMatchObject({ stage: 'embedding', progress: 0.4 })

    const done = uploadReducer(measured, {
      type: 'statusUpdate',
      documents: [doc({ status: 'indexed' })],
    })
    expect(done.entries[0]).toMatchObject({ phase: 'indexed', stage: 'indexed', progress: null })
  })

  it('marks failed documents and supports retry', () => {
    const processing = run(
      { type: 'add', candidates: [{ id: '1', file: file('a.pdf'), check: ok }] },
      { type: 'uploadResults', results: [{ id: '1', item: accepted('a.pdf', doc()) }] },
    )
    const failed = uploadReducer(processing, {
      type: 'statusUpdate',
      documents: [doc({ status: 'failed', error_message: 'bad pdf' })],
    })
    expect(failed.entries[0]).toMatchObject({ phase: 'failed', reason: 'bad pdf' })
    expect(summarize(failed, true).failed).toBe(1)

    const retrying = uploadReducer(failed, { type: 'retryStarted', id: '1' })
    expect(retrying.entries[0]).toMatchObject({
      phase: 'processing',
      stage: 'queued',
      reason: null,
    })
    const failedAgain = uploadReducer(retrying, { type: 'retryFailed', id: '1', message: 'nope' })
    expect(failedAgain.entries[0]).toMatchObject({ phase: 'failed', reason: 'nope' })
  })

  it('records an already-indexed upload response immediately', () => {
    const state = run(
      { type: 'add', candidates: [{ id: '1', file: file('a.pdf'), check: ok }] },
      {
        type: 'uploadResults',
        results: [{ id: '1', item: accepted('a.pdf', doc({ status: 'indexed' })) }],
      },
    )
    expect(state.entries[0]?.phase).toBe('indexed')
  })

  it('skips a duplicate', () => {
    const state = run(
      { type: 'add', candidates: [{ id: '1', file: file('a.pdf'), check: ok }] },
      {
        type: 'uploadResults',
        results: [
          {
            id: '1',
            item: {
              filename: 'a.pdf',
              outcome: 'duplicate',
              document: null,
              job_id: null,
              duplicate_of: { id: 'o', original_filename: 'o.pdf' },
              error: null,
            },
          },
        ],
      },
      { type: 'skipDuplicate', id: '1' },
    )
    expect(state.entries[0]?.phase).toBe('skipped')
    expect(hasFinishedUpload(state, true)).toBe(true)
  })

  it('clears only finished entries', () => {
    const state = run(
      {
        type: 'add',
        candidates: [
          { id: '1', file: file('a.pdf'), check: ok },
          { id: '2', file: file('b.pdf'), check: ok },
        ],
      },
      {
        type: 'uploadResults',
        results: [{ id: '1', item: accepted('a.pdf', doc({ status: 'indexed' })) }],
      },
      { type: 'clearFinished' },
    )
    expect(state.entries.map((entry) => entry.id)).toEqual(['2'])
  })
})

describe('selectors', () => {
  const queued = run(
    { type: 'add', candidates: [{ id: '1', file: file('a.pdf'), check: ok }] },
    { type: 'uploadResults', results: [{ id: '1', item: accepted('a.pdf', doc()) }] },
  )

  it('polls queued documents only when auto-index is on', () => {
    expect(pollingDocumentIds(queued, true)).toEqual(['doc1'])
    expect(pollingJobIds(queued, true)).toEqual(['job1'])
    expect(isBusy(queued, true)).toBe(true)
    expect(pollingDocumentIds(queued, false)).toEqual([])
    expect(isBusy(queued, false)).toBe(false)
    expect(summarize(queued, false).waiting).toBe(1)
    expect(hasFinishedUpload(queued, false)).toBe(true)
  })

  it('formats a summary line without empty counts', () => {
    const summary = { ...summarize(queued, true), indexed: 2, failed: 1, invalid: 3 }
    expect(summaryText(summary)).toBe('2 indexed · 1 in progress · 1 failed · 3 not uploaded')
    expect(summaryText(summarize({ entries: [] }, true))).toBe('')
  })
})

describe('matchResults', () => {
  it('matches by filename in order, including repeated names', () => {
    const sent = [
      { id: '1', file: file('a.pdf') },
      { id: '2', file: file('a.pdf') },
      { id: '3', file: file('b.pdf') },
    ]
    const items = [
      accepted('b.pdf', doc({ id: 'B' })),
      accepted('a.pdf', doc({ id: 'A1' })),
      accepted('a.pdf', doc({ id: 'A2' })),
    ]
    const result = matchResults(sent, items)
    expect(result.map((resultAssignment) => resultAssignment.item?.document?.id)).toEqual([
      'A1',
      'A2',
      'B',
    ])
  })

  it('returns null for files without a result', () => {
    expect(matchResults([{ id: '1', file: file('a.pdf') }], [])[0]?.item).toBeNull()
  })
})
