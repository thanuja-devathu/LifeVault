import type { SearchMode } from './common'

export interface EvalQuery {
  id: string
  query: string
  category: string | null
  notes: string | null
  filters: Record<string, unknown> | null
  relevant_document_ids: string[]
  relevant_filenames: string[]
  relevant_chunk_ids: string[]
}

export interface EvalDataset {
  id: string
  name: string
  description: string | null
  created_at: string
  query_count: number
  queries?: EvalQuery[] | null
}

export interface EvalDatasetInput {
  name: string
  description?: string | null
  queries: {
    query: string
    category?: string | null
    notes?: string | null
    filters?: Record<string, unknown> | null
    relevant_document_ids?: string[]
    relevant_filenames?: string[]
    relevant_chunk_ids?: string[]
  }[]
}

export interface EvalMethodResult {
  method: SearchMode
  precision_at_k: number
  recall_at_k: number
  mrr: number
  ndcg_at_k: number
  latency_mean_ms: number
  latency_median_ms: number
  latency_p95_ms: number
  queries_evaluated: number
  queries_without_labels: number
}

export interface EvalRun {
  id: string
  dataset_id: string | null
  dataset_name: string
  created_at: string
  k: number
  query_count: number
  duration_ms: number
  config: {
    rrf_k: number
    keyword_top_k: number
    semantic_top_k: number
    rerank_top_k: number
    embedding_model_id: string
    reranker_model_id: string | null
    chunk_target_tokens: number
    chunk_overlap_tokens: number
    index_version: string | null
    corpus_documents: number
    machine: string
  }
  methods: EvalMethodResult[]
  per_query?:
    | {
        query_id: string
        query: string
        method: SearchMode
        ranked_document_ids: string[]
        precision: number
        recall: number | null
        reciprocal_rank: number
        latency_ms: number
      }[]
    | null
}

export interface AnalyticsOverview {
  documents: number
  chunks: number
  storage_used_bytes: number
  file_type_counts: Record<string, number>
  index: {
    version: string | null
    embedding_model_id: string | null
    dimension: number | null
    vector_count: number
    index_type: string | null
  }
  dataset_count: number
  run_count: number
  latest_run: EvalRun | null
}
