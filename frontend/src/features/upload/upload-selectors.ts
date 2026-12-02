import type { UploadItem } from '../../types/api'
import type { ResultAssignment, UploadState } from './upload-types'

/** Matches upload response items to the entries that were sent, preserving order. */
export function matchResults(
  sent: { id: string; file: File }[],
  items: UploadItem[],
): ResultAssignment[] {
  const used = new Set<number>()
  return sent.map((entry, index) => {
    let found = items.findIndex((it, i) => !used.has(i) && it.filename === entry.file.name)
    if (found < 0 && !used.has(index) && index < items.length) found = index
    if (found < 0) return { id: entry.id, item: null }
    used.add(found)
    return { id: entry.id, item: items[found] ?? null }
  })
}

export function uploadableIds(state: UploadState): string[] {
  return state.entries
    .filter((entry) => entry.phase === 'selected' || entry.phase === 'error')
    .map((uploadEntry) => uploadEntry.id)
}

/**
 * Documents whose status should be polled. When auto-index is off, files stay "queued"
 * until re-indexed from My Files, so polling them would never finish.
 */
export function pollingDocumentIds(state: UploadState, autoIndex: boolean): string[] {
  return state.entries
    .filter(
      (entry) =>
        entry.phase === 'processing' &&
        entry.documentId &&
        (autoIndex || (entry.stage ?? 'queued') !== 'queued'),
    )
    .map((uploadEntry) => uploadEntry.documentId as string)
}

export function pollingJobIds(state: UploadState, autoIndex: boolean): string[] {
  const docIds = new Set(pollingDocumentIds(state, autoIndex))
  return state.entries
    .filter((entry) => entry.documentId && docIds.has(entry.documentId) && entry.jobId)
    .map((uploadEntry) => uploadEntry.jobId as string)
}

export function isBusy(state: UploadState, autoIndex: boolean): boolean {
  return (
    state.entries.some((entry) => entry.phase === 'uploading') ||
    pollingDocumentIds(state, autoIndex).length > 0
  )
}

export interface UploadSummary {
  indexed: number
  failed: number
  duplicates: number
  rejected: number
  invalid: number
  waiting: number
  inProgress: number
}

export function summarize(state: UploadState, autoIndex: boolean): UploadSummary {
  const uploadSummary: UploadSummary = {
    indexed: 0,
    failed: 0,
    duplicates: 0,
    rejected: 0,
    invalid: 0,
    waiting: 0,
    inProgress: 0,
  }
  for (const uploadEntry of state.entries) {
    if (uploadEntry.phase === 'indexed') uploadSummary.indexed += 1
    else if (uploadEntry.phase === 'failed' || uploadEntry.phase === 'error')
      uploadSummary.failed += 1
    else if (uploadEntry.phase === 'duplicate' || uploadEntry.phase === 'skipped')
      uploadSummary.duplicates += 1
    else if (uploadEntry.phase === 'rejected') uploadSummary.rejected += 1
    else if (uploadEntry.phase === 'invalid') uploadSummary.invalid += 1
    else if (uploadEntry.phase === 'processing') {
      if (!autoIndex && (uploadEntry.stage ?? 'queued') === 'queued') uploadSummary.waiting += 1
      else uploadSummary.inProgress += 1
    } else if (uploadEntry.phase === 'uploading') uploadSummary.inProgress += 1
  }
  return uploadSummary
}

/** One-line summary such as "2 indexed · 1 failed"; empty counts are omitted. */
export function summaryText(summary: UploadSummary): string {
  return [
    summary.indexed > 0 && `${summary.indexed} indexed`,
    summary.inProgress > 0 && `${summary.inProgress} in progress`,
    summary.waiting > 0 && `${summary.waiting} queued`,
    summary.failed > 0 && `${summary.failed} failed`,
    summary.duplicates > 0 && `${summary.duplicates} duplicate`,
    summary.rejected > 0 && `${summary.rejected} rejected`,
    summary.invalid > 0 && `${summary.invalid} not uploaded`,
  ]
    .filter(Boolean)
    .join(' · ')
}

/** True once something was uploaded and nothing is still in flight. */
export function hasFinishedUpload(state: UploadState, autoIndex: boolean): boolean {
  if (isBusy(state, autoIndex)) return false
  return state.entries.some(
    (entry) =>
      entry.documentId !== null || entry.phase === 'duplicate' || entry.phase === 'skipped',
  )
}
