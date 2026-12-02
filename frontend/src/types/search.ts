import type { SearchMode, SourceLocator } from './common'
import type { CollectionRef } from './documents'

export interface SearchFilters {
  file_types?: string[]
  modified_after?: string | null
  modified_before?: string | null
  collection_id?: string | null
}

export interface SearchRequest {
  query: string
  mode?: SearchMode
  limit?: number
  offset?: number
  sort?: 'relevance' | 'newest' | 'oldest'
  filters?: SearchFilters
}

export interface SearchMatch {
  chunk_id: string
  snippet: string
  source: SourceLocator
  score: number | null
}

export interface SearchResult {
  document_id: string
  filename: string
  extension: string
  mime_type: string
  file_size_bytes: number
  created_at: string
  modified_at: string
  chunk_id: string
  snippet: string
  highlight_terms: string[]
  source: SourceLocator
  rank: number
  score: number | null
  score_label: string | null
  matches: SearchMatch[]
  collections: CollectionRef[]
}

export interface SearchResponse {
  query: string
  mode: SearchMode
  filters: Record<string, unknown>
  results: SearchResult[]
  total: number
  latency_ms: number
  index_version: string | null
  facets: { file_types: Record<string, number> }
  timings: Record<string, number>
  warnings: string[]
}

export interface HistoryItem {
  id: number
  query: string
  created_at: string
}

export interface AnswerRequest {
  question: string
  mode?: SearchMode
  filters?: SearchFilters
  limit?: number
}

export interface Citation {
  citation_id: string
  document_id: string
  filename: string
  source: SourceLocator
  chunk_id: string
  excerpt: string
  cited: boolean
}

export interface AnswerResponse {
  answer: string | null
  status: 'answered' | 'insufficient_evidence'
  citations: Citation[]
  model: string
  retrieval: {
    mode: SearchMode
    latency_ms: number
    candidate_count: number
    index_version: string | null
  }
  generation_latency_ms: number
  warnings: string[]
}
