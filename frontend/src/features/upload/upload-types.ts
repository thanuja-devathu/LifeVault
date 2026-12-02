import type { DocumentOut, FileStatus, JobOut, UploadItem } from '../../types/api'

/**
 * Types for the upload queue state machine. Every status shown in the UI comes from a
 * server response (upload result or document/job polling); nothing is simulated.
 */
export type UploadPhase =
  | 'selected' // valid, waiting for the user to press "Upload & Index"
  | 'invalid' // failed client-side validation, never uploaded
  | 'uploading' // request in flight
  | 'processing' // accepted, server is indexing (see `stage`)
  | 'duplicate' // identical SHA-256 already stored; user decides skip/replace
  | 'skipped' // user chose to skip the duplicate
  | 'rejected' // server rejected the file
  | 'error' // request failed (network/server); can be retried
  | 'indexed'
  | 'failed' // indexing failed; can be retried via reindex

export interface UploadEntry {
  id: string
  file: File
  phase: UploadPhase
  reason: string | null
  documentId: string | null
  jobId: string | null
  stage: FileStatus | null
  progress: number | null
  duplicateOf: { id: string; original_filename: string } | null
}

export interface UploadState {
  entries: UploadEntry[]
}

export interface CandidateFile {
  id: string
  file: File
  check: { ok: boolean; reason: string | null }
}

export interface ResultAssignment {
  id: string
  item: UploadItem | null
}

export type UploadAction =
  | { type: 'add'; candidates: CandidateFile[] }
  | { type: 'remove'; id: string }
  | { type: 'clear' }
  | { type: 'clearFinished' }
  | { type: 'uploadStarted'; ids: string[] }
  | { type: 'uploadResults'; results: ResultAssignment[] }
  | { type: 'uploadFailed'; ids: string[]; message: string }
  | { type: 'statusUpdate'; documents: DocumentOut[]; jobs?: JobOut[] }
  | { type: 'retryStarted'; id: string }
  | { type: 'retryFailed'; id: string; message: string }
  | { type: 'skipDuplicate'; id: string }

/** Stages shown in the stepper, in pipeline order. */
export const STAGES: FileStatus[] = [
  'queued',
  'validating',
  'extracting',
  'chunking',
  'embedding',
  'indexing',
  'indexed',
]

export const STAGE_LABELS: Record<FileStatus, string> = {
  queued: 'Queued',
  validating: 'Validating',
  extracting: 'Extracting text',
  chunking: 'Chunking',
  embedding: 'Embedding',
  indexing: 'Indexing',
  indexed: 'Indexed',
  failed: 'Failed',
  deleting: 'Deleting',
}
