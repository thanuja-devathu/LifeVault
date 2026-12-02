import type { FileStatus, SourceLocator } from './common'

export interface CollectionRef {
  id: string
  name: string
}

export interface DocumentOut {
  id: string
  original_filename: string
  extension: string
  mime_type: string
  file_size_bytes: number
  sha256: string
  created_at: string
  modified_at: string
  indexed_at: string | null
  status: FileStatus
  page_count: number | null
  language: string | null
  category: string | null
  summary: string | null
  summary_source: 'generated' | 'rule' | 'user' | null
  keywords: string[]
  error_code: string | null
  error_message: string | null
  chunk_count: number
  ocr_used: boolean
  warnings: string[]
  collections: CollectionRef[]
  job_id: string | null
  can_preview_native: boolean
}

export interface Collection {
  id: string
  name: string
  description: string | null
  file_count: number
  created_at: string
  updated_at: string
}

// ---- upload / jobs
export interface UploadItem {
  filename: string
  outcome: 'accepted' | 'duplicate' | 'rejected'
  document: DocumentOut | null
  job_id: string | null
  duplicate_of: { id: string; original_filename: string } | null
  error: { code: string; message: string } | null
}

export interface JobOut {
  id: string
  document_id: string | null
  filename: string | null
  status: 'queued' | 'running' | 'completed' | 'failed'
  current_stage: FileStatus | null
  progress_value: number | null
  started_at: string | null
  completed_at: string | null
  error_code: string | null
  error_message: string | null
  retry_count: number
  metrics: Record<string, number>
}

// ---- content / viewer
export interface ContentBlock {
  locator: SourceLocator
  text: string
  heading: string | null
}

export interface SheetRow {
  row_number: number
  cells: string[]
}

export interface SheetPreview {
  name: string
  columns: string[]
  rows: SheetRow[]
  total_rows: number
  offset: number
  truncated: boolean
}

export interface DocumentContent {
  document: DocumentOut
  preview: 'pdf' | 'image' | 'text' | 'table'
  file_url: string | null
  blocks: ContentBlock[]
  sheets: SheetPreview[]
}

export interface DocumentMatch {
  chunk_id: string
  snippet: string
  source: SourceLocator
  score: number | null
}
