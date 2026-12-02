# LifeVault API contract (v1)

Base path: `/api/v1`. JSON everywhere except uploads (multipart) and file downloads.
Timestamps are ISO-8601 UTC strings (`2026-01-31T10:24:00Z`). IDs are UUID strings.
Interactive OpenAPI docs: `/docs`.

The [architecture diagram](architecture.md) shows how the API delegates to ingestion, shared
retrieval, file search, question answering and management services. Ingestion uses an in-process
worker pool; file search does not require Ollama. Question answering uses retrieved evidence
and Ollama, while optional image descriptions use an Ollama vision model during indexing.
Model selection and optional launcher downloads are configured as described in
[operations](operations.md#models); the API does not pull models on a request.

## Conventions

**Error envelope** (all non-2xx responses):

```json
{ "error": { "code": "LLM_UNAVAILABLE", "message": "human readable", "request_id": "abc123", "details": null } }
```

Typed codes: `VALIDATION_ERROR` (422), `NOT_FOUND` (404), `CONFLICT` (409), `UNSUPPORTED_FILE_TYPE` (415),
`FILE_TOO_LARGE` (413), `SEARCH_NOT_READY` (503, embedding model/index missing), `LLM_UNAVAILABLE` (503, Ollama down),
`LLM_MODEL_MISSING` (503), `LLM_TIMEOUT` (504), `INTERNAL_ERROR` (500).
Every response carries an `X-Request-ID` header.

### Shared types

```ts
type FileStatus = "queued"|"validating"|"extracting"|"chunking"|"embedding"|"indexing"|"indexed"|"failed"|"deleting";
type SearchMode = "keyword"|"semantic"|"hybrid"|"hybrid_rerank";

interface SourceLocator {            // where a passage came from; all fields nullable except label
  label: string;                     // "Page 4", "Sheet1 · rows 2–6", "Section: Admissions", "Image (OCR)", "Lines 10–24"
  page_number: number | null;        // 1-based
  sheet_name: string | null;
  row_start: number | null;          // 1-based row numbers as shown in the spreadsheet / CSV (header = row 1)
  row_end: number | null;
  heading: string | null;
  paragraph_start: number | null;
  paragraph_end: number | null;
  line_start: number | null;
  line_end: number | null;
  ocr: boolean;                      // text came from OCR
}

interface CollectionRef { id: string; name: string }

interface DocumentOut {
  id: string;
  original_filename: string;
  extension: string;                 // "pdf" (no dot, lowercase)
  mime_type: string;
  file_size_bytes: number;
  sha256: string;
  created_at: string;                // upload time
  modified_at: string;               // last modified (file mtime when provided, else upload time)
  indexed_at: string | null;
  status: FileStatus;
  page_count: number | null;
  language: string | null;
  category: string | null;           // rule-based, generated
  summary: string | null;
  summary_source: "generated"|"rule"|"user"|null;
  keywords: string[];                // rule-based tags (generated)
  error_code: string | null;
  error_message: string | null;
  chunk_count: number;
  ocr_used: boolean;
  warnings: string[];                // non-fatal indexing notes, e.g. "Indexed only the first 50000 rows"
  collections: CollectionRef[];
  job_id: string | null;             // latest ingestion job
  can_preview_native: boolean;       // true for pdf/png/jpg => GET /documents/{id}/file works
}

interface Page<T> { items: T[]; total: number; page: number; page_size: number }
```

## Health

| Method | Path | Response |
|---|---|---|
| GET | `/health` | `{status:"ok"\|"starting", database:boolean, version:string, time:string}` (never depends on Ollama) |
| GET | `/health/dependencies` | `{search_ready:boolean, qa_ready:boolean, components:{database,fts5,faiss,embedding_model,reranker,ocr,ollama: {status:"ok"\|"error"\|"disabled", detail:string\|null, extra:object}}}` |

`components.ollama.extra` = `{base_url, model, model_installed:boolean, installed_models:string[]}`.
`components.embedding_model.extra` = `{model_id, revision, dimension, cached:boolean}`.

## Dashboard

`GET /dashboard/summary` →
```ts
{ files_total:number; files_indexed:number; files_failed:number; files_in_progress:number;
  text_chunks:number; storage_used_bytes:number; storage_budget_bytes:number|null;
  index_status:"empty"|"idle"|"indexing"|"error"; last_indexed_at:string|null;
  recent_files: DocumentOut[] /* newest 5 */ }
```

## Documents

- `POST /documents` — multipart; field `files` (repeatable). Query: `duplicate_policy=skip|replace` (default `skip`), `collection_id` (optional).
  Returns `200 { items: UploadItem[] }` where
  ```ts
  UploadItem = { filename:string; outcome:"accepted"|"duplicate"|"rejected";
                 document:DocumentOut|null; job_id:string|null;
                 duplicate_of:{id:string; original_filename:string}|null;
                 error:{code:string;message:string}|null }
  ```
  One bad file never fails the batch. `duplicate` = identical SHA-256 already stored and policy was `skip`.
  Indexing runs in an in-process background worker: poll `GET /documents?ids=...` or
  `GET /jobs?ids=...`. Image indexing can use Tesseract OCR and optional Ollama vision.
- `GET /documents` — query: `q` (filename contains), `types` (comma list, e.g. `pdf,png`), `collection_id`, `status`,
  `ids` (comma list), `sort=newest|oldest|name|size`, `page=1`, `page_size=20` (max 100). → `Page<DocumentOut>`
- `GET /documents/{id}` → `DocumentOut`
- `GET /documents/{id}/content?sheet=<name>&offset=0&limit=200&row=<n>` (`row`: optional 1-based sheet row; the backend then picks `offset` so that row is inside the window) →
  ```ts
  { document: DocumentOut;
    preview: "pdf"|"image"|"text"|"table";
    file_url: string|null;                 // inline URL (pdf/image) e.g. "/api/v1/documents/{id}/file"
    blocks: { locator: SourceLocator; text: string; heading: string|null }[];   // preview==="text" (also OCR text for images)
    sheets: { name:string; columns:string[]; rows:{row_number:number; cells:string[]}[];
              total_rows:number; offset:number; truncated:boolean }[] }            // preview==="table" (selected sheet only has rows; others rows=[])
  ```
- `GET /documents/{id}/matches?q=<query>` → `{ items: { chunk_id:string; snippet:string; source:SourceLocator; score:number|null }[] }` (best chunks of this document for the query; used by the viewer's Matches tab).
- `GET /documents/{id}/file` — inline original (pdf/png/jpg only; 415 otherwise). Supports `#page=N` on the client side.
- `GET /documents/{id}/download` — original as attachment (safe `Content-Disposition`).
- `DELETE /documents/{id}` → `204`. Removes original file, SQLite rows, FTS rows and FAISS vectors.
- `POST /documents/{id}/reindex` → `DocumentOut` (status back to `queued`). Also used for retrying failed files.
- `PATCH /documents/{id}` body `{ display_name: string }` (1–255 chars, no path separators, must keep the same extension) → `DocumentOut`. Changes only the display name (also updates the keyword index); the stored original and embeddings are untouched. `422 VALIDATION_ERROR` otherwise.
- `POST /documents/bulk-delete` body `{ids:string[]}` → `{deleted:number}`.
- `POST /index/rebuild` → `{queued:number}` re-queues every document (used after changing the embedding model).

## Jobs

- `GET /jobs?ids=a,b&limit=20` → `{ items: JobOut[] }`
- `GET /jobs/{id}` → `JobOut`
```ts
JobOut = { id:string; document_id:string|null; filename:string|null;
           status:"queued"|"running"|"completed"|"failed"; current_stage:FileStatus|null;
           progress_value:number|null /* only when measured, 0..1 */;
           started_at:string|null; completed_at:string|null;
           error_code:string|null; error_message:string|null; retry_count:number;
           metrics:Record<string, number> /* e.g. {extract_ms, chunk_ms, embed_ms, index_ms, chunks} */ }
```

## Search

`POST /search`
```ts
request  { query:string (1..500); mode?:SearchMode (default from settings); limit?:number (1..50);
           offset?:number; sort?:"relevance"|"newest"|"oldest";
           filters?:{ file_types?:string[]; modified_after?:string|null; modified_before?:string|null; collection_id?:string|null } }
response { query:string; mode:SearchMode; filters:object;
           results: { document_id:string; filename:string; extension:string; mime_type:string;
                      file_size_bytes:number; created_at:string; modified_at:string;
                      chunk_id:string; snippet:string; highlight_terms:string[]; source:SourceLocator;
                      rank:number; score:number|null; score_label:string|null /* e.g. "RRF ranking score" */;
                      matches:{chunk_id:string; snippet:string; source:SourceLocator; score:number|null}[] /* other strong chunks in same doc */;
                      collections:CollectionRef[] }[];
           total:number; latency_ms:number; index_version:string|null;
           facets:{ file_types:Record<string,number> };   // counts over the unfiltered-by-type candidate set
           timings:Record<string,number>;
           warnings:string[] }       // e.g. semantic arm unavailable => keyword-only fallback; `mode` is the mode actually used
```
Scores are ranking scores, never probabilities. File search uses shared retrieval and works with
Ollama stopped.
- `GET /search/history?limit=10` → `{ items:{id:string; query:string; created_at:string}[] }` (empty when `keep_search_history` is off)
- `DELETE /search/history` → `204`

## Question answering

`POST /answers` body `{ question:string; mode?:SearchMode; filters?:<same as search>; limit?:number }` →
```ts
{ answer:string|null;                      // contains inline markers like [S1]
  status:"answered"|"insufficient_evidence";
  citations: { citation_id:string /* "S1" */; document_id:string; filename:string; source:SourceLocator;
               chunk_id:string; excerpt:string; cited:boolean /* referenced in the answer */ }[];
  model:string;
  retrieval:{ mode:SearchMode; latency_ms:number; candidate_count:number; index_version:string|null };
  generation_latency_ms:number;
  warnings:string[] }                      // e.g. unknown citation IDs removed
```
Errors: `503 LLM_UNAVAILABLE`, `503 LLM_MODEL_MISSING`, `504 LLM_TIMEOUT` (UI must keep search usable and link to Settings → About).
The answer service uses shared retrieval and validates citations. When no evidence is found,
it returns an insufficient-evidence response without calling Ollama.

## Collections

- `GET /collections` → `{ items: { id; name; description:string|null; file_count:number; created_at; updated_at }[] }`
- `POST /collections` `{name, description?}` → Collection (409 `CONFLICT` if name exists, case-insensitive)
- `PATCH /collections/{id}` `{name?, description?}` → Collection
- `DELETE /collections/{id}` → `204` (files are unassigned, never deleted)
- `POST /collections/{id}/documents` `{document_ids:string[]}` → Collection
- `DELETE /collections/{id}/documents/{doc_id}` → `204`

## Analytics / evaluation

Evaluation runs labelled queries through the same file-search service and stores results in
SQLite; it does not generate answers with Ollama.

- `GET /analytics/overview` →
  `{ documents:number; chunks:number; storage_used_bytes:number; file_type_counts:Record<string,number>;
     index:{version:string|null; embedding_model_id:string|null; dimension:number|null; vector_count:number; index_type:string|null};
     dataset_count:number; run_count:number; latest_run:EvaluationRunOut|null }`
- `POST /evaluations/datasets` `{ name; description?; queries:{ query:string; category?:string; notes?:string; filters?:object;
   relevant_document_ids?:string[]; relevant_filenames?:string[]; relevant_chunk_ids?:string[] }[] }` → `EvaluationDatasetOut`
  (`relevant_filenames` are resolved to document IDs server-side; unknown names → 422)
- `GET /evaluations/datasets` → `{items: EvaluationDatasetOut[]}`; `GET /evaluations/datasets/{id}` (includes `queries`); `DELETE /evaluations/datasets/{id}` → 204
- `PUT /evaluations/datasets/{id}` accepts the same payload as create and replaces the dataset contents without changing past runs.
  `EvaluationDatasetOut = {id,name,description,created_at,query_count,queries?:[{id,query,category,notes,filters,relevant_document_ids,relevant_chunk_ids}]}`
- `POST /evaluations/runs` `{dataset_id; k?:number (default 5); methods?:SearchMode[] (default keyword,semantic,hybrid; hybrid_rerank only if reranker enabled)}` → `EvaluationRunOut` (synchronous)
- `GET /evaluations/runs?limit=20` → `{items:EvaluationRunOut[]}`; `GET /evaluations/runs/{id}` → `EvaluationRunOut` with `per_query`
```ts
EvaluationRunOut = { id; dataset_id; dataset_name; created_at; k:number; query_count:number; duration_ms:number;
  config:{ rrf_k; keyword_top_k; semantic_top_k; rerank_top_k; embedding_model_id; reranker_model_id:string|null;
           chunk_target_tokens; chunk_overlap_tokens; index_version:string|null; corpus_documents:number; machine:string };
  methods: { method:SearchMode; precision_at_k:number; recall_at_k:number; mrr:number; ndcg_at_k:number;
             latency_mean_ms:number; latency_median_ms:number; latency_p95_ms:number;
             queries_evaluated:number; queries_without_labels:number }[];
  per_query?: { query_id; query; method:SearchMode; ranked_document_ids:string[]; precision:number; recall:number|null; reciprocal_rank:number; latency_ms:number }[] }
```
Queries without any labelled relevant items are excluded from Recall/MRR/Precision averages and counted in `queries_without_labels`.

## Settings

- `GET /settings` →
  ```ts
  { general:{ default_search_mode:SearchMode; default_result_limit:number; theme:"light"|"dark"|"system";
              startup_page:"home"|"search"|"files"; auto_index:boolean; show_preview:boolean; keep_search_history:boolean };
    indexing:{ embedding_model_id:string; chunk_target_tokens:number; chunk_overlap_tokens:number; ocr_enabled:boolean;
               ocr_languages:string; embedding_batch_size:number; ingestion_workers:number;
               reranker_enabled:boolean; reranker_model_id:string; max_upload_mb:number };
    storage:{ storage_budget_mb:number } }
  ```
- `PATCH /settings` — partial nested object → `{ settings: <same as GET>; reindex_required:boolean; warnings:string[] }`.
  Changing `embedding_model_id`, `chunk_target_tokens` or `chunk_overlap_tokens` sets `reindex_required:true` (UI must warn *before* saving and offer `POST /index/rebuild`).
  `auto_index=false` means uploads are stored with status `queued` until `POST /documents/{id}/reindex`.
- `GET /settings/storage` → `{ data_dir; uploads_bytes; database_bytes; index_bytes; models_bytes; logs_bytes; total_bytes; storage_budget_bytes:number|null; disk_free_bytes;
     log_dir; log_file; log_level; log_max_bytes; log_backup_count; backup_guidance:string }`
- `GET /settings/backup` → downloadable `application/zip` with the SQLite snapshot and original uploads.
- `GET /settings/about` → `{ app_name; version; python_version; platform; sqlite_version; embedding_model_id; ollama_base_url; ollama_model;
     licenses:{name:string; license:string; url:string|null}[] }`
  (live service status comes from `/health/dependencies`)
