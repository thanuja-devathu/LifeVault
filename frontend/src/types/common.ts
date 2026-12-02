export type FileStatus =
  | 'queued'
  | 'validating'
  | 'extracting'
  | 'chunking'
  | 'embedding'
  | 'indexing'
  | 'indexed'
  | 'failed'
  | 'deleting'

export type SearchMode = 'keyword' | 'semantic' | 'hybrid' | 'hybrid_rerank'

export interface SourceLocator {
  label: string
  page_number: number | null
  sheet_name: string | null
  row_start: number | null
  row_end: number | null
  heading: string | null
  paragraph_start: number | null
  paragraph_end: number | null
  line_start: number | null
  line_end: number | null
  ocr: boolean
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface ApiErrorBody {
  code: string
  message: string
  request_id: string | null
  details: unknown
}
