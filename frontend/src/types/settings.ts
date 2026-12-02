import type { SearchMode } from './common'

export interface AppSettings {
  general: {
    default_search_mode: SearchMode
    default_result_limit: number
    theme: 'light' | 'dark' | 'system'
    startup_page: 'home' | 'search' | 'files'
    auto_index: boolean
    show_preview: boolean
    keep_search_history: boolean
  }
  indexing: {
    embedding_model_id: string
    chunk_target_tokens: number
    chunk_overlap_tokens: number
    ocr_enabled: boolean
    ocr_languages: string
    embedding_batch_size: number
    ingestion_workers: number
    reranker_enabled: boolean
    reranker_model_id: string
    max_upload_mb: number
  }
  storage: { storage_budget_mb: number }
}

export type SettingsPatch = {
  [K in keyof AppSettings]?: Partial<AppSettings[K]>
}

export interface SettingsPatchResponse {
  settings: AppSettings
  reindex_required: boolean
  warnings: string[]
}

export interface StorageInfo {
  data_dir: string
  uploads_bytes: number
  database_bytes: number
  index_bytes: number
  models_bytes: number
  logs_bytes: number
  total_bytes: number
  storage_budget_bytes: number | null
  disk_free_bytes: number
  log_dir: string
  log_file: string
  log_level: string
  log_max_bytes: number
  log_backup_count: number
  backup_guidance: string
}

export interface AboutInfo {
  app_name: string
  version: string
  python_version: string
  platform: string
  sqlite_version: string
  embedding_model_id: string
  ollama_base_url: string
  ollama_model: string
  licenses: { name: string; license: string; url: string | null }[]
}
