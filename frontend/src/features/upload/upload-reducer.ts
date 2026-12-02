import type { UploadItem } from '../../types/api'
import type { UploadAction, UploadEntry, UploadState } from './upload-types'

export const initialUploadState: UploadState = { entries: [] }

function fileKey(file: File): string {
  return `${file.name}:${file.size}:${file.lastModified}`
}

function patch(
  state: UploadState,
  ids: ReadonlySet<string>,
  change: (entry: UploadEntry) => Partial<UploadEntry>,
): UploadState {
  return {
    entries: state.entries.map((entry) =>
      ids.has(entry.id) ? { ...entry, ...change(entry) } : entry,
    ),
  }
}

function applyItem(uploadItem: UploadItem | null): Partial<UploadEntry> {
  if (!uploadItem) {
    return { phase: 'error', reason: 'The server returned no result for this file.' }
  }
  if (uploadItem.outcome === 'accepted') {
    const status = uploadItem.document?.status ?? 'queued'
    return {
      phase: status === 'failed' ? 'failed' : status === 'indexed' ? 'indexed' : 'processing',
      reason:
        status === 'failed' ? (uploadItem.document?.error_message ?? 'Indexing failed') : null,
      documentId: uploadItem.document?.id ?? null,
      jobId: uploadItem.job_id ?? uploadItem.document?.job_id ?? null,
      stage: status,
      progress: null,
      duplicateOf: null,
    }
  }
  if (uploadItem.outcome === 'duplicate') {
    return {
      phase: 'duplicate',
      reason: null,
      duplicateOf: uploadItem.duplicate_of,
      documentId: null,
      stage: null,
    }
  }
  return {
    phase: 'rejected',
    reason: uploadItem.error?.message ?? 'The file was rejected.',
  }
}

export function uploadReducer(state: UploadState, action: UploadAction): UploadState {
  switch (action.type) {
    case 'add': {
      const known = new Set(state.entries.map((entry) => fileKey(entry.file)))
      const added: UploadEntry[] = []
      for (const candidateFile of action.candidates) {
        const key = fileKey(candidateFile.file)
        if (known.has(key)) continue
        known.add(key)
        added.push({
          id: candidateFile.id,
          file: candidateFile.file,
          phase: candidateFile.check.ok ? 'selected' : 'invalid',
          reason: candidateFile.check.ok ? null : (candidateFile.check.reason ?? 'Not supported'),
          documentId: null,
          jobId: null,
          stage: null,
          progress: null,
          duplicateOf: null,
        })
      }
      return { entries: [...state.entries, ...added] }
    }
    case 'remove':
      return { entries: state.entries.filter((entry) => entry.id !== action.id) }
    case 'clear':
      return initialUploadState
    case 'clearFinished':
      return {
        entries: state.entries.filter(
          (entry) =>
            entry.phase === 'selected' ||
            entry.phase === 'uploading' ||
            entry.phase === 'processing',
        ),
      }
    case 'uploadStarted':
      return patch(state, new Set(action.ids), () => ({ phase: 'uploading', reason: null }))
    case 'uploadResults': {
      const byId = new Map(action.results.map((result) => [result.id, result.item]))
      return {
        entries: state.entries.map((entry) =>
          byId.has(entry.id) ? { ...entry, ...applyItem(byId.get(entry.id) ?? null) } : entry,
        ),
      }
    }
    case 'uploadFailed':
      return patch(state, new Set(action.ids), () => ({ phase: 'error', reason: action.message }))
    case 'statusUpdate': {
      const docs = new Map(action.documents.map((document) => [document.id, document]))
      const progress = new Map<string, number | null>()
      for (const job of action.jobs ?? []) {
        if (job.document_id) progress.set(job.document_id, job.progress_value)
      }
      return {
        entries: state.entries.map((entry) => {
          if (entry.phase !== 'processing' || !entry.documentId) return entry
          const doc = docs.get(entry.documentId)
          if (!doc) return entry
          if (doc.status === 'indexed') {
            return { ...entry, phase: 'indexed', stage: 'indexed', progress: null, reason: null }
          }
          if (doc.status === 'failed') {
            return {
              ...entry,
              phase: 'failed',
              stage: 'failed',
              progress: null,
              reason: doc.error_message ?? 'Indexing failed',
            }
          }
          return { ...entry, stage: doc.status, progress: progress.get(doc.id) ?? null }
        }),
      }
    }
    case 'retryStarted':
      return patch(state, new Set([action.id]), () => ({
        phase: 'processing',
        stage: 'queued',
        progress: null,
        reason: null,
      }))
    case 'retryFailed':
      return patch(state, new Set([action.id]), () => ({ phase: 'failed', reason: action.message }))
    case 'skipDuplicate':
      return patch(state, new Set([action.id]), () => ({ phase: 'skipped' }))
  }
}
