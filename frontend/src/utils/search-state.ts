import type { SearchFilters, SearchMode } from '../types/api'

export type SortOrder = 'relevance' | 'newest' | 'oldest'
export type DateRange = 'any' | '7d' | '30d' | '6m'

export interface SearchState {
  q: string
  mode: SearchMode | null
  types: string[]
  collection: string | null
  range: DateRange
  sort: SortOrder
}

const MODES: SearchMode[] = ['keyword', 'semantic', 'hybrid', 'hybrid_rerank']

export function parseSearchParams(params: URLSearchParams): SearchState {
  const mode = params.get('mode')
  const range = params.get('range')
  const sort = params.get('sort')
  return {
    q: params.get('q') ?? '',
    mode: MODES.includes(mode as SearchMode) ? (mode as SearchMode) : null,
    types: (params.get('type') ?? '').split(',').filter(Boolean),
    collection: params.get('collection'),
    range: range === '7d' || range === '30d' || range === '6m' ? range : 'any',
    sort: sort === 'newest' || sort === 'oldest' ? sort : 'relevance',
  }
}

export function toSearchParams(state: Partial<SearchState>): URLSearchParams {
  const params = new URLSearchParams()
  if (state.q) params.set('q', state.q)
  if (state.mode) params.set('mode', state.mode)
  if (state.types?.length) params.set('type', state.types.join(','))
  if (state.collection) params.set('collection', state.collection)
  if (state.range && state.range !== 'any') params.set('range', state.range)
  if (state.sort && state.sort !== 'relevance') params.set('sort', state.sort)
  return params
}

const RANGE_DAYS: Record<Exclude<DateRange, 'any'>, number> = { '7d': 7, '30d': 30, '6m': 183 }

export function toApiFilters(state: SearchState, now: Date = new Date()): SearchFilters {
  const filters: SearchFilters = {}
  if (state.types.length) filters.file_types = state.types
  if (state.collection) filters.collection_id = state.collection
  if (state.range !== 'any') {
    filters.modified_after = new Date(
      now.getTime() - RANGE_DAYS[state.range] * 86_400_000,
    ).toISOString()
  }
  return filters
}

/** Builds a viewer URL that deep-links to the source location of a passage. */
export function viewerLink(
  documentId: string,
  locator: {
    page_number: number | null
    sheet_name: string | null
    row_start: number | null
    paragraph_start?: number | null
  },
  extra: { q?: string; chunk?: string } = {},
): string {
  const params = new URLSearchParams()
  if (locator.page_number != null) params.set('page', String(locator.page_number))
  if (locator.sheet_name) params.set('sheet', locator.sheet_name)
  if (locator.row_start != null) params.set('row', String(locator.row_start))
  if (locator.paragraph_start != null) params.set('para', String(locator.paragraph_start))
  if (extra.q) params.set('q', extra.q)
  if (extra.chunk) params.set('chunk', extra.chunk)
  const qs = params.toString()
  return `/documents/${documentId}${qs ? `?${qs}` : ''}`
}
