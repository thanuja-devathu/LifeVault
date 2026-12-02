import { describe, expect, it } from 'vitest'
import { needsOllamaSetup, readOllama } from './dependency-info'
import {
  diffIndexing,
  fromForm,
  needsReindex,
  toForm,
  validateIndexing,
  type IndexingSettings,
} from './indexing-validation'

const saved: IndexingSettings = {
  embedding_model_id: 'BAAI/bge-small-en-v1.5',
  chunk_target_tokens: 400,
  chunk_overlap_tokens: 60,
  ocr_enabled: true,
  ocr_languages: 'eng',
  embedding_batch_size: 32,
  ingestion_workers: 2,
  reranker_enabled: false,
  reranker_model_id: 'BAAI/bge-reranker-base',
  max_upload_mb: 50,
}

describe('indexing validation', () => {
  it('accepts the saved settings', () => {
    expect(validateIndexing(toForm(saved))).toEqual({})
    expect(fromForm(toForm(saved))).toEqual(saved)
  })

  it('flags overlap >= chunk size, ranges and conditional fields', () => {
    const form = {
      ...toForm(saved),
      embedding_model_id: ' ',
      chunk_overlap_tokens: '400',
      embedding_batch_size: '0',
      max_upload_mb: 'abc',
      ocr_languages: '',
      reranker_enabled: true,
      reranker_model_id: '',
    }
    const errors = validateIndexing(form)
    expect(Object.keys(errors).sort()).toEqual(
      [
        'chunk_overlap_tokens',
        'embedding_batch_size',
        'embedding_model_id',
        'max_upload_mb',
        'ocr_languages',
        'reranker_model_id',
      ].sort(),
    )
  })

  it('detects which changes require a re-index', () => {
    const changed = diffIndexing(saved, { ...saved, ingestion_workers: 4 })
    expect(changed).toEqual({ ingestion_workers: 4 })
    expect(needsReindex(changed)).toBe(false)
    for (const patch of [
      { embedding_model_id: 'x/y' },
      { chunk_target_tokens: 300 },
      { chunk_overlap_tokens: 10 },
    ]) {
      expect(needsReindex(diffIndexing(saved, { ...saved, ...patch }))).toBe(true)
    }
  })
})

describe('readOllama', () => {
  it('derives reachability and setup need', () => {
    const down = readOllama({
      status: 'error',
      detail: 'refused',
      extra: { base_url: 'http://x', model: 'm', model_installed: false, installed_models: [] },
    })
    expect(down?.reachable).toBe(false)
    expect(down && needsOllamaSetup(down)).toBe(true)
    const ok = readOllama({
      status: 'ok',
      detail: null,
      extra: { model: 'm', model_installed: true, installed_models: ['m'] },
    })
    expect(ok && needsOllamaSetup(ok)).toBe(false)
    expect(readOllama(undefined)).toBeNull()
  })
})
