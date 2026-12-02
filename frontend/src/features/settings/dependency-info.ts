import type { ComponentStatus } from '../../types/api'

export const COMPONENT_ORDER = [
  'database',
  'fts5',
  'faiss',
  'embedding_model',
  'reranker',
  'ocr',
  'ollama',
] as const

export const COMPONENT_LABELS: Record<string, string> = {
  database: 'Database (SQLite)',
  fts5: 'Full-text search (FTS5)',
  faiss: 'Vector index (FAISS)',
  embedding_model: 'Embedding model',
  reranker: 'Reranker',
  ocr: 'OCR',
  ollama: 'Ollama',
}

const asString = (value: unknown): string | null =>
  typeof value === 'string' && value ? value : null

export interface OllamaInfo {
  status: ComponentStatus['status']
  detail: string | null
  reachable: boolean
  baseUrl: string | null
  model: string | null
  modelInstalled: boolean
  installedModels: string[]
}

export function readOllama(component: ComponentStatus | undefined): OllamaInfo | null {
  if (!component) return null
  const extra = component.extra
  const installedModels = Array.isArray(extra.installed_models)
    ? extra.installed_models.filter(
        (installedModel): installedModel is string => typeof installedModel === 'string',
      )
    : []
  return {
    status: component.status,
    detail: component.detail,
    reachable: component.status === 'ok' || installedModels.length > 0,
    baseUrl: asString(extra.base_url),
    model: asString(extra.model),
    modelInstalled: extra.model_installed === true,
    installedModels,
  }
}

/** Setup steps are only useful when Ollama is not fully usable. */
export function needsOllamaSetup(ollamaInfo: OllamaInfo): boolean {
  return ollamaInfo.status !== 'disabled' && (!ollamaInfo.reachable || !ollamaInfo.modelInstalled)
}

/** Short extra facts worth showing next to a component's status. */
export function componentFacts(name: string, component: ComponentStatus): string[] {
  const extra = component.extra
  const facts: string[] = []
  if (name === 'embedding_model') {
    const id = asString(extra.model_id)
    if (id) facts.push(`Model: ${id}`)
    if (typeof extra.dimension === 'number') facts.push(`Dimension: ${extra.dimension}`)
    if (typeof extra.cached === 'boolean')
      facts.push(extra.cached ? 'Cached locally' : 'Not cached yet')
  }
  return facts
}
