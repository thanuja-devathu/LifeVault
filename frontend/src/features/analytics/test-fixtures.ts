import type { EvalMethodResult, EvalRun, SearchMode } from '../../types/api'

export function method(mode: SearchMode, over: Partial<EvalMethodResult> = {}): EvalMethodResult {
  return {
    method: mode,
    precision_at_k: 0.5,
    recall_at_k: 0.6,
    mrr: 0.7,
    ndcg_at_k: 0.65,
    latency_mean_ms: 10,
    latency_median_ms: 9,
    latency_p95_ms: 20,
    queries_evaluated: 25,
    queries_without_labels: 0,
    ...over,
  }
}

export function makeRun(methods: EvalMethodResult[], over: Partial<EvalRun> = {}): EvalRun {
  return {
    id: 'run-1',
    dataset_id: 'ds-1',
    dataset_name: 'My corpus v1',
    created_at: '2026-02-01T10:00:00Z',
    k: 5,
    query_count: 25,
    duration_ms: 4200,
    config: {
      rrf_k: 60,
      keyword_top_k: 50,
      semantic_top_k: 50,
      rerank_top_k: 20,
      embedding_model_id: 'BAAI/bge-small-en-v1.5',
      reranker_model_id: null,
      chunk_target_tokens: 400,
      chunk_overlap_tokens: 60,
      index_version: 'v7',
      corpus_documents: 42,
      machine: 'Linux x86_64',
    },
    methods,
    ...over,
  }
}
