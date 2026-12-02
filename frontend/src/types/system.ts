import type { DocumentOut } from './documents'

export interface HealthOut {
  status: 'ok' | 'starting'
  database: boolean
  version: string
  time: string
}

export interface ComponentStatus {
  status: 'ok' | 'error' | 'disabled'
  detail: string | null
  extra: Record<string, unknown>
}

export interface DependencyHealth {
  search_ready: boolean
  qa_ready: boolean
  components: Record<string, ComponentStatus>
}

export interface DashboardSummary {
  files_total: number
  files_indexed: number
  files_failed: number
  files_in_progress: number
  text_chunks: number
  storage_used_bytes: number
  storage_budget_bytes: number | null
  index_status: 'empty' | 'idle' | 'indexing' | 'error'
  last_indexed_at: string | null
  recent_files: DocumentOut[]
}
