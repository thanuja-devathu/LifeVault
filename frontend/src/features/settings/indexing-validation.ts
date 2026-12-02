import type { AppSettings } from '../../types/api'

export type IndexingSettings = AppSettings['indexing']

export interface IndexingForm {
  embedding_model_id: string
  chunk_target_tokens: string
  chunk_overlap_tokens: string
  ocr_enabled: boolean
  ocr_languages: string
  embedding_batch_size: string
  ingestion_workers: string
  reranker_enabled: boolean
  reranker_model_id: string
  max_upload_mb: string
}

export type IndexingErrors = Partial<Record<keyof IndexingForm, string>>

export const LIMITS = {
  chunk_target_tokens: { min: 32, max: 2048 },
  embedding_batch_size: { min: 1, max: 256 },
  ingestion_workers: { min: 1, max: 16 },
  max_upload_mb: { min: 1, max: 2048 },
} as const

const REINDEX_FIELDS = [
  'embedding_model_id',
  'chunk_target_tokens',
  'chunk_overlap_tokens',
] as const satisfies readonly (keyof IndexingSettings)[]

export function toForm(settings: IndexingSettings): IndexingForm {
  return {
    ...settings,
    chunk_target_tokens: String(settings.chunk_target_tokens),
    chunk_overlap_tokens: String(settings.chunk_overlap_tokens),
    embedding_batch_size: String(settings.embedding_batch_size),
    ingestion_workers: String(settings.ingestion_workers),
    max_upload_mb: String(settings.max_upload_mb),
  }
}

function parseInteger(text: string): number | null {
  const trimmed = text.trim()
  return /^\d+$/.test(trimmed) ? Number(trimmed) : null
}

function checkRange(
  form: IndexingForm,
  key: keyof typeof LIMITS,
  label: string,
  errors: IndexingErrors,
) {
  const { min, max } = LIMITS[key]
  const value = parseInteger(form[key])
  if (value === null || value < min || value > max) {
    errors[key] = `${label} must be a whole number between ${min} and ${max}.`
  }
}

export function validateIndexing(form: IndexingForm): IndexingErrors {
  const errors: IndexingErrors = {}
  if (!form.embedding_model_id.trim()) errors.embedding_model_id = 'Enter an embedding model ID.'
  checkRange(form, 'chunk_target_tokens', 'Chunk size', errors)
  checkRange(form, 'embedding_batch_size', 'Batch size', errors)
  checkRange(form, 'ingestion_workers', 'Worker count', errors)
  checkRange(form, 'max_upload_mb', 'Max upload size', errors)

  const overlap = parseInteger(form.chunk_overlap_tokens)
  const chunk = parseInteger(form.chunk_target_tokens)
  if (overlap === null) {
    errors.chunk_overlap_tokens = 'Overlap must be a whole number of tokens (0 or more).'
  } else if (chunk !== null && !errors.chunk_target_tokens && overlap >= chunk) {
    errors.chunk_overlap_tokens = 'Overlap must be smaller than the chunk size.'
  }
  if (form.ocr_enabled && !form.ocr_languages.trim()) {
    errors.ocr_languages = 'Enter at least one OCR language code, e.g. eng.'
  }
  if (form.reranker_enabled && !form.reranker_model_id.trim()) {
    errors.reranker_model_id = 'Enter a reranker model ID or turn the reranker off.'
  }
  return errors
}

/** Parses a validated form into typed settings. Call only when validateIndexing returned no errors. */
export function fromForm(form: IndexingForm): IndexingSettings {
  return {
    embedding_model_id: form.embedding_model_id.trim(),
    chunk_target_tokens: Number(form.chunk_target_tokens),
    chunk_overlap_tokens: Number(form.chunk_overlap_tokens),
    ocr_enabled: form.ocr_enabled,
    ocr_languages: form.ocr_languages.trim(),
    embedding_batch_size: Number(form.embedding_batch_size),
    ingestion_workers: Number(form.ingestion_workers),
    reranker_enabled: form.reranker_enabled,
    reranker_model_id: form.reranker_model_id.trim(),
    max_upload_mb: Number(form.max_upload_mb),
  }
}

/** Only the keys whose value differs from the saved settings. */
export function diffIndexing(
  current: IndexingSettings,
  next: IndexingSettings,
): Partial<IndexingSettings> {
  const changed: Partial<IndexingSettings> = {}
  for (const key of Object.keys(next) as (keyof IndexingSettings)[]) {
    if (current[key] !== next[key]) Object.assign(changed, { [key]: next[key] })
  }
  return changed
}

export function needsReindex(changed: Partial<IndexingSettings>): boolean {
  return REINDEX_FIELDS.some((key) => key in changed)
}
