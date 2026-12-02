# LifeVault — Complete Product, Architecture & Implementation Specification

**Document purpose:** Single source of truth for implementing LifeVault from an empty repository with GitHub Copilot.  
**Product:** Local-first intelligent personal document search and question-answering system.  
**Primary engineering focus:** Information Retrieval and Search Systems, supported by NLP, database engineering, and systems engineering.  
**Status:** Implementation specification; build in phases and keep this document updated when a deliberate design decision changes.

For the implemented component boundaries and current operational details, see
[architecture.md](architecture.md) and [operations.md](operations.md). Later sections describing
the initial implementation phases and proposed repository layout are design guidance, not a
claim that every proposed file or historical check exists in the current checkout.

> **Copilot instruction:** Treat this document as the implementation specification. Implement a working system, not a static mock-up. Do not silently omit requirements, invent data, replace the chosen stack, or add cloud dependencies. Before coding, inspect the repository and explain the implementation plan. Then implement phase by phase, run checks, and fix failures before moving on.

---

## 1. Product definition

LifeVault turns a user's scattered local documents into a searchable personal knowledge repository. With a local Ollama endpoint, LifeVault extracts and indexes imported files locally. The user can then:

1. **Find files:** Search using natural-language descriptions, remembered phrases, topics, entities, or exact keywords and receive ranked original files with matching snippets.
2. **Ask questions:** Ask questions about indexed documents and receive answers grounded in retrieved passages, with citations to the source filename and page/section/sheet/row where available.

Both capabilities use one shared retrieval pipeline. File search returns files and snippets directly. Question answering passes the retrieved evidence to a locally hosted Ollama model.

### 1.1 Problem statement

Personal information is scattered across different file formats and folders, making it difficult to locate specific information or remember where particular details were saved. LifeVault addresses this through a local intelligent document indexing system that enables natural-language retrieval of original files and source-grounded answers about their contents, while keeping user data on their own machine.

### 1.2 Product principles

- **Local-first and private:** No document, extracted text, query, embedding, prompt, or answer may be sent to a cloud service.
- **Retrieval before generation:** Search must work without an LLM. Ollama is used for answer
  synthesis and optionally for image descriptions during ingestion.
- **Traceability:** Every retrieved passage and generated factual claim must link back to an original source location.
- **Honest UI:** Never fabricate counts, progress, scores, analytics, citations, or answers.
- **Reproducibility:** Retrieval methods and evaluation results must be repeatable and documented.
- **Modularity:** Extraction, chunking, embedding, indexing, retrieval, answer generation, persistence, and API layers must be independently understandable and testable.
- **Safe file handling:** Original files are preserved unchanged; internal storage names are generated safely.
- **Graceful degradation:** If Ollama is stopped, file search and retrieval still work. If an optional reranker is unavailable, hybrid search still works.

### 1.3 MVP scope

**Supported file formats:**

| Format | Extraction method | Required source context |
|---|---|---|
| PDF (text-based) | PyMuPDF | Page number, page text, metadata |
| PDF (scanned) | PyMuPDF text check, then Tesseract OCR per page | Page number, OCR status |
| DOCX | python-docx | Heading/section, paragraph/table position |
| TXT | Python text decoding with encoding fallback | Line/paragraph position where feasible |
| PNG, JPG/JPEG | Tesseract OCR | Image filename, OCR text, confidence where available |
| CSV | Python `csv` module | File, row number, column names |
| XLSX | openpyxl | Workbook, sheet name, row number, column names |

Do not silently flatten spreadsheets into an untraceable text blob. Represent rows with their column headers and preserve sheet/row coordinates. For large spreadsheets, process incrementally and enforce configurable limits.

**Out of scope for MVP:** cloud sync, multi-user authentication, online document ingestion, video/audio transcription, PPTX/HTML ingestion, browser extension, mobile app, custom model training, hosted vector database, multi-tenant SaaS, and payment features. Keep interfaces extensible, but do not implement these before core acceptance criteria pass.

---

## 2. UI and screen requirements

Preserve the overall composition and visual language: clean white content canvas, light lavender sidebar, purple/violet accent, dark headings, muted gray secondary text, subtle borders and shadows, generous whitespace, restrained card usage, and consistent spacing. Do not redesign the product into a dense admin dashboard.

### 2.1 Global shell

Persistent left sidebar navigation, in this order:

1. Home
2. Search
3. My Files
4. Collections
5. Analytics
6. Settings

At the bottom, show real local storage usage and a progress indicator. Brand is **LifeVault** with a small purple folder/layers mark. Use a consistent header, page title, content width, spacing, and responsive behavior across screens. Authentication is not required for the single-user local MVP.

**Settings sub-navigation:** General, Indexing, Storage, About.

**Important:** AI Answer is a panel/state within Search, not a separate top-level sidebar destination.

### 2.2 Screen inventory

#### Screen 1 — Home
- Heading: `Welcome to LifeVault`.
- Short description explaining local natural-language search across documents, images, and notes.
- Prominent search input and Search action.
- Four compact data-backed summary cards: Files Indexed, Text Chunks, Storage Used, Indexing Status/Last Indexed.
- Recent Files list with file type, filename, size, date, status, and actions.
- View All navigates to My Files.
- Empty state explains how to add the first files.
- Counts and statuses must come from API responses.

#### Screen 2 — Search
- Query input retaining the current query, Search and clear actions.
- Filters: file type, modified date, collection.
- Result count and measured search duration.
- Sort: Relevance, Newest, Oldest.
- Result cards show filename, type, size/date, matching snippet, and source location.
- Highlight matched terms when practical.
- Relevance score is displayed only if supplied by the retrieval service and must be labelled as a ranking score, not a probability.
- Loading, error, and no-results states.
- Clicking a result opens Document Viewer at the selected source location.
- Search supports exact keyword and semantically similar queries.

#### Screen 3 — Document Viewer
- Breadcrumb/back navigation.
- Filename, type, size, page count when known, modified date.
- Main preview area:
  - PDF: page navigation and zoom; open relevant page.
  - Images: image preview.
  - DOCX/TXT: readable extracted-text preview if native preview is not implemented.
  - CSV/XLSX: sheet/table preview with row/column context.
- Right panel with Details and Matches tabs.
- Details include metadata, indexing status, collection, and extracted topics/tags if present.
- Matches list snippets with page/section/sheet/row references.
- Open/download original action.
- Never claim that a preview or deep-link exists when unsupported.

#### Screen 4 — My Files
- Upload Files action.
- Filename search, file-type filter, sorting by newest/oldest/name.
- Table columns: selection, filename, type, uploaded date, size, collection/tags, indexing status, actions.
- Actions: open, move to collection, re-index, delete; rename display name is optional.
- Statuses: queued, validating, extracting, chunking, embedding, indexing, indexed, failed.
- Pagination for large libraries.
- Deletion confirmation. Deleting a file must remove the original, DB rows, FTS rows, vector references, and collection associations transactionally or through a recoverable deletion workflow.

#### Screen 5 — Upload & Index
- Drag-and-drop and Browse actions.
- Accepted formats listed clearly.
- Configurable max file size; default 50 MB per file.
- Selected-file list with filename, size, type, status/progress, remove action.
- Upload/Index action and per-file processing states.
- Multiple files supported. One failure must not stop other files.
- Duplicate detection via SHA-256. Explain duplicates and offer skip or explicit re-index/replace behavior.
- Progress must represent real stages/events, not fabricated percentage values.
- Retry failed indexing.

#### Screen 6 — Collections
- Create collection action.
- Cards with collection name, description, actual file count, and actions.
- Create, rename, delete, add/remove files.
- Deleting a collection does not delete its files; unassign them.
- Search and My Files can filter by collection.
- Example collection names may appear only as empty-state suggestions; never create sample records automatically.

#### Screen 7 — Analytics / Retrieval Evaluation
- Title: `Retrieval Evaluation`.
- Explain that metrics are computed from a labelled evaluation set.
- KPI cards: Precision@5, Recall@5, MRR, average retrieval latency.
- Compare Keyword-only, Semantic-only, Hybrid, and optionally Hybrid + Reranker.
- Show evaluation date, query count, dataset name, and configuration.
- Import/create a labelled dataset; each query maps to known relevant document/chunk IDs.
- Run the same query set against each method using identical filters and K.
- Persist evaluation runs for comparison.
- Empty state when no evaluation dataset exists. Never show hardcoded example metrics as actual values.

#### Screen 8 — Settings
Sub-navigation: General, Indexing, Storage, About.

**General:** theme preference if implemented, default search mode, default result count, startup behavior.  
**Indexing:** Hugging Face embedding model ID, chunk target size, overlap, OCR enablement, OCR language, batch size, worker count, optional reranker model. Model changes must trigger a clear re-index warning because embedding spaces are model-specific.  
**Storage:** data directory, original file storage usage, index/database sizes, log directory and current rotation configuration, backup/export guidance. Do not expose secrets.  
**About:** application version, Python/frontend versions, local service health, Ollama connectivity/model availability, licenses and third-party notices.

Settings must be persisted in the local database or config according to setting type. Secrets are not required for this single-user local application.

#### Screen 9 — AI Answer panel (inside Search)
- Activated by an Ask question action from Search.
- Displays answer, source citations, and supporting excerpts.
- Each citation links to the Document Viewer at the exact source location where possible.
- Clearly distinguish answer text from retrieved evidence.
- If evidence is insufficient, say so; do not fill gaps with model knowledge.
- If Ollama is unavailable, show a clear local-service message and leave file search available.
- Show which local Ollama model produced the answer and allow the user to inspect the sources.

### 2.3 UI quality rules
- Match the reference rather than inventing a new theme.
- Keep layouts uncluttered and whitespace generous.
- Reuse design tokens and shared components.
- All buttons, filters, menus, navigation, dialogs, pagination, and forms must work.
- Use accessible labels, keyboard navigation, focus indicators, and semantic HTML.
- Responsive behavior: desktop-first, but usable on tablet and narrow screens.
- Add skeleton/loading, empty, error, success, and confirmation states.
- No fake charts, dummy files, seeded counts, or placeholder AI answers in production mode.

---

## 3. Technology stack — all local

### 3.1 Frontend
- React
- TypeScript (`strict: true`)
- Vite
- React Router
- TanStack Query (server-state fetching/caching)
- A lightweight component styling approach such as CSS Modules or Tailwind CSS; choose one and use consistently.
- A charting library only for actual evaluation metrics.
- Vitest + React Testing Library for component and frontend logic tests.

### 3.2 Backend
- Python 3.11 or 3.12 (choose one supported version and pin it).
- FastAPI
- Pydantic v2 settings and request/response validation.
- SQLAlchemy 2.x for SQLite persistence and migrations.
- Alembic for schema migrations.
- Uvicorn as ASGI server.
- Structured Python logging with rotating file handler.
- PyMuPDF, python-docx, openpyxl, csv module, Pillow, pytesseract.
- sentence-transformers and Hugging Face Transformers ecosystem for local embedding/reranking models.
- FAISS CPU for vector similarity.
- SQLite FTS5 for keyword retrieval.
- Separate Ollama service for answer generation and optional image descriptions.

### 3.3 Local models and model provenance

**Embedding and reranking models must be obtained from Hugging Face model repositories.** Configure model IDs in `config.env`/settings; do not hardcode model downloads inside business logic.

Recommended starting defaults (verify compatibility and benchmark on the target laptop before finalizing):
- Embeddings: `sentence-transformers/all-MiniLM-L6-v2` as a lightweight baseline.
- Optional multilingual alternative for Telugu/English and other languages: `intfloat/multilingual-e5-small`. If selected, follow the model card's query/document prefix requirements exactly.
- Optional reranker: a compact Hugging Face cross-encoder such as `cross-encoder/ms-marco-MiniLM-L-6-v2` for English retrieval experiments. Make reranking optional and configurable.

The model ID is a configuration value. Store model name, revision, embedding dimension, normalization setting, and library version in index metadata. If the embedding model or its dimension changes, do not mix vectors from different models. Require a full re-index or build a new versioned index and swap after success.

**Ollama:**
- Use an Ollama instance on the same machine for local processing; the default URL is loopback.
- Configure `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`), `OLLAMA_MODEL`, and
  `OLLAMA_VISION_MODEL` in `config.env`. The answer endpoint is configurable, so a non-local
  endpoint may receive questions and retrieved evidence. Image descriptions require loopback
  and a locally reported vision model.
- Use the Ollama HTTP API for generation, optional image descriptions, and health checks.
- The selected answer model must be installed on the configured Ollama server. With the Ollama
  CLI and server available, `OLLAMA_AUTO_PULL=true` permits the launcher to pull a missing
  `OLLAMA_MODEL`; `OLLAMA_AUTO_PULL_VISION=true` separately permits pulling a nonempty
  `OLLAMA_VISION_MODEL` when the endpoint is loopback. Both default to false and downloads may
  be large. A remote answer endpoint may receive questions and retrieved evidence.
- Never send content to `api.openai.com`, hosted inference endpoints, telemetry services, or any external LLM/embedding API.
- Never assume a specific model fits every laptop. Make model name configurable and document RAM/VRAM considerations.
- Ollama being down must not prevent backend startup or file search; QA should return a typed service-unavailable response.

**Hugging Face offline behavior:**
- Download models from Hugging Face during first setup only when network access is available and the configured bootstrap option permits it.
- Cache model artifacts locally.
- Support `HF_HUB_OFFLINE=1` and `TRANSFORMERS_OFFLINE=1` after model setup.
- The application must not attempt silent downloads during a normal search request. If a model is missing, show a clear setup error and a documented model setup command.
- Do not set offline mode before the initial model download completes.

### 3.4 No cloud dependencies
No cloud database, hosted vector DB, remote embeddings, hosted OCR, hosted LLM, cloud file storage, cloud analytics, or external telemetry. The app should function on localhost without a user account.

---

## 4. Architecture overview

![System architecture: interface, ingestion, local storage, retrieval and cited answers](assets/lifevault-architecture.svg)

The browser reaches FastAPI through Vite. Uploads are processed in a bounded in-process worker
pool; file search and question answering share retrieval, and evaluation uses file search.
SQLite, its FTS5 keyword index, FAISS and original-file storage support these services. Ollama
is a separate service for answers and optional image descriptions. The diagram shows primary
flows rather than every internal call; see [architecture.md](architecture.md) for details.

### 4.1 Storage responsibilities

| Store | Stores | Does not store |
|---|---|---|
| Original file directory | Unmodified source files | Embedding vectors |
| SQLite relational DB | File metadata, collections, sections, chunks, embeddings, jobs, settings, evaluation records, vector-ID mapping | Original binary files |
| SQLite FTS5 | Tokenized searchable text and chunk references within SQLite | Original binary files |
| FAISS | Dense vectors and integer vector IDs | Original text, filenames, full metadata |
| Local model cache | Hugging Face model files | User documents |
| Ollama model store | Downloaded local LLM weights | Application metadata |
| Logs | Operational events and errors | Full document text or sensitive prompts by default |

**SQLite is the source of truth.** FAISS is a rebuildable derived index. FTS5 is a text-search index. Store a stable mapping from FAISS integer ID to chunk UUID in SQLite. Never rely on FAISS row position alone as a permanent identity.

### 4.2 Multi-level indexing

Build three related levels:

1. **Document level:** title, original filename, MIME type, size, SHA-256, category, summary, extracted entities/topics, dates, collection associations.
2. **Section level:** heading/section name, section summary if available, page or row range, parent document ID.
3. **Chunk level:** extracted text, chunk sequence, embedding, source page/section/sheet/row, token count, offsets where available.

Document and section summaries/tags are optional derived metadata. Label generated summaries as generated. Never treat them as verified source evidence. Use metadata as a soft ranking signal or filter with a fallback strategy; do not let imperfect auto-classification silently hide relevant files.

---

## 5. Three primary application flows

There are exactly three primary product flows. File Search and Question Answering share the same retrieval services.

### Flow A — Document ingestion and indexing

```mermaid
flowchart TD
    A[Select or Drop Files] --> B[Validate Type / MIME / Size]
    B --> C[Calculate SHA-256]
    C --> D{Duplicate?}
    D -- Yes --> E[Skip or Explicit Replace]
    D -- No --> F[Store Original Safely]
    F --> G[Extract Text + Structure]
    G --> I[Optional OCR and image vision]
    I --> J[Normalize Content]
    J --> K[Document + Section Metadata]
    K --> L[Structure-aware Chunking]
    L --> M[Generate Local HF Embeddings]
    M --> N[Commit metadata, chunks, embeddings and FTS5 in SQLite]
    N --> P[Update derived FAISS index]
    P --> Q[Mark Indexed + Record Metrics]
```

Detailed steps:

1. Receive upload and create an ingestion job.
2. Validate extension against allowlist, MIME signature where practical, size limit, and safe filename handling.
3. Compute SHA-256. Duplicate policy must be explicit: skip duplicate by default; offer replace/re-index only after confirmation.
4. Store the original file under a generated UUID-based path, not the user-supplied filename. Preserve original display name in metadata.
5. Extract by format:
   - PDF: page-by-page extraction using PyMuPDF. Detect pages with no/low extracted text and OCR those pages if OCR enabled.
   - DOCX: extract headings, paragraphs, tables, and their order.
   - TXT: decode safely with UTF-8 first and a controlled fallback; record decoding issues.
   - PNG/JPG: optionally extract text using Tesseract OCR and generate a searchable description
     using Ollama vision; preserve the original image.
   - CSV: parse row-wise; include column headers with each row representation.
   - XLSX: parse workbook/sheet/rows using openpyxl; include column headers and preserve sheet/row context.
6. Normalize whitespace and Unicode conservatively. Do not destroy table structure or meaningful punctuation.
7. Create document metadata and section records. Local deterministic rules may infer type/topics; local LLM enrichment is optional, never required for indexing.
8. Chunk by structure first (heading, paragraph, table row group); use token-based fallback. Initial defaults: target about 500 tokens, overlap about 75 tokens. These are tunable experimental parameters, not universal constants. Never split a table row arbitrarily if avoidable.
9. Generate embeddings in batches using the configured local Hugging Face model. Normalize vectors consistently with the similarity metric.
10. Persist document, sections, chunks, embeddings, chunk metadata and model/index metadata in SQLite.
11. Update FTS5 for each chunk in the same SQLite transaction.
12. After the SQLite commit, update FAISS using stable integer vector IDs; the vector ID ↔ chunk UUID mapping is in SQLite.
13. Mark job complete only after all required stores are consistent. If a step fails, mark job failed, record the error, and clean up partial writes or schedule a reconciliation task.
14. Emit structured logs and timing metrics for each stage.

**Idempotency and recovery:**
- Ingestion jobs have UUIDs and explicit states.
- Retrying a job must not duplicate chunks or vectors.
- Prepare extracted records and vectors, commit relational/FTS data, then update FAISS. Recover
  interrupted index updates through consistency checking and SQLite-stored embeddings.
- Since SQLite and FAISS do not share a transaction, implement an index consistency/reconciliation service. On startup, compare active chunk/vector mappings with the FAISS index and rebuild the FAISS index from SQLite embeddings or re-embed missing vectors as required.
- Persist enough information to rebuild all derived indexes. FAISS may always be regenerated from SQLite-stored embeddings or a documented re-embedding path.
- Prefer versioned FAISS index files and atomic file replacement after successful rebuild.

### Flow B — Intelligent file search

```mermaid
flowchart TD
    A[User Natural-language Query] --> B[Normalize / Analyze Query]
    B --> C[Apply Explicit Filters]
    C --> D1[Keyword Search: SQLite FTS5 / BM25]
    C --> D2[Semantic Search: HF Query Embedding + FAISS]
    D1 --> E[Rank Fusion: Reciprocal Rank Fusion]
    D2 --> E
    E --> F[Deduplicate + Optional Local Reranker]
    F --> G[Resolve Chunks to Documents + Source Locations]
    G --> H[Group / Rank Files and Build Snippets]
    H --> I[Return Ranked Files to UI]
```

Detailed steps:

1. Validate query length and filters.
2. Normalize query without removing meaningful terms, numbers, identifiers, or quoted phrases.
3. Apply explicit user-selected filters (file type, date, collection). Generated metadata should not be a strict filter unless the user explicitly asks.
4. Run keyword and semantic retrieval concurrently:
   - Keyword: SQLite FTS5 BM25 ranking.
   - Semantic: embed query locally with the same Hugging Face embedding model and search FAISS.
5. Retrieve top-N candidates from each arm.
6. Fuse ranks with Reciprocal Rank Fusion (RRF), configurable `k` (initial default 60):
   \[
   RRF(d) = \sum_{r \in R} \frac{1}{k + rank_r(d)}
   \]
7. Deduplicate chunk/document candidates and optionally rerank the top candidates with a local Hugging Face cross-encoder.
8. Resolve chunk IDs to document records and source metadata.
9. Produce result snippets with filename and page/section/sheet/row context.
10. Group chunks by document and compute a document-level ranking using a documented aggregation rule (e.g. best chunk score plus a bounded contribution from additional strong chunks). Avoid letting one document dominate merely because it has many chunks.
11. Return results, measured latency, retrieval method and optional score explanation.
12. UI opens the original file or extracted preview at the most relevant location.

**Search modes exposed for evaluation:** Keyword, Semantic, Hybrid, Hybrid + Reranker. The default product mode is Hybrid.

### Flow C — Question answering with local Ollama

```mermaid
flowchart TD
    A[User Question] --> B[Same Query Processing + Filters]
    B --> C[Shared Retrieval: keyword / semantic / hybrid]
    C --> D[Optional Reranking]
    D --> E[Context Selection + Token Budget]
    E --> F[Build Evidence Pack with Source IDs]
    F --> G[Ollama Chat API]
    G --> H[Validate / Map Citations]
    H --> I[Answer + Evidence + Citations]
    I --> J[Search UI AI Answer Panel]
```

Detailed steps:

1. Accept question and optional collection/file filters.
2. Run the shared retrieval pipeline in the requested search mode.
3. Optionally rerank the top candidates.
4. Select diverse, high-relevance chunks while respecting configured context token budget. Avoid duplicate chunks and excessive passages from one file.
5. Build an evidence pack containing chunk IDs, filename, page/section/sheet/row and text.
6. If evidence is available, send the selected evidence and question to the configured Ollama
   server; otherwise return insufficient evidence without calling the model.
7. Use a strict system prompt:
   - Answer only from the supplied evidence.
   - Do not use prior/general model knowledge to fill missing facts.
   - Cite each factual claim using the supplied source IDs.
   - If evidence is insufficient or conflicting, explicitly state that.
   - Do not invent filenames, pages, quotes, or references.
8. Parse the response and map citations to actual retrieved chunk IDs. Reject or flag unknown citation IDs.
9. Return answer, citations, supporting snippets, model name, generation latency and retrieval details.
10. UI presents answer separately from evidence and allows opening each source.

**Fallback:** If Ollama is unavailable, return a clear `LLM_UNAVAILABLE` response while leaving search usable. Provide a button/link to Settings → About or a local setup instruction. Do not make backend health depend on Ollama.

---

## 6. Retrieval methods and evaluation

The technical contribution is the implementation and fair evaluation of multiple retrieval approaches, not claiming a new algorithm.

### 6.1 Keyword retrieval
- Use SQLite FTS5 with BM25 ranking.
- Index chunk text and useful searchable metadata separately or with weighted fields.
- Preserve exact phrases and identifiers.
- Escape/parse user query safely; do not concatenate untrusted FTS syntax directly.
- Document tokenizer configuration and limitations, especially for multilingual content.

### 6.2 Semantic retrieval
- Generate document chunk vectors using a Hugging Face Sentence Transformers model.
- Generate query vectors using the same model and any model-specific query prefix.
- Use cosine similarity or inner product with L2-normalized vectors; choose one consistently.
- Use FAISS CPU. Start with `IndexFlatIP` for exact search and a manageable local corpus. Consider approximate indexes only after measuring corpus size and latency.
- Record model ID, revision, vector dimension and index type.

### 6.3 Hybrid retrieval
- Combine keyword and semantic ranked lists using RRF.
- Keep raw retrieval rankings and fused scores available for diagnostics.
- Use stable deterministic tie-breaking.
- Make candidate counts and RRF constant configurable.

### 6.4 Optional reranking
- Use a local Hugging Face cross-encoder on a bounded candidate set.
- Reranker is optional because it increases CPU/RAM and latency.
- Record whether it was enabled in each evaluation run.
- Never compare reranked and non-reranked metrics without labelling the configuration.

### 6.5 Evaluation dataset and metrics
Create an evaluation dataset with:
- query ID,
- query text,
- optional expected filters,
- relevant document IDs and/or relevant chunk IDs,
- notes or query category.

Metrics:
- **Precision@K:** relevant results in top K / K.
- **Recall@K:** relevant results in top K / total known relevant results.
- **MRR:** mean reciprocal rank of the first relevant result per query.
- **Latency:** wall-clock retrieval time measured consistently; report mean and preferably median/p95.
- Optionally NDCG@K if graded relevance labels are added.

Define treatment of queries with zero known relevant results. Report them separately or exclude them from Recall/MRR with explicit disclosure; do not silently inflate scores. Evaluate each method against the same query set, corpus snapshot, K, filters and machine. Store run configuration and timestamp. Do not hardcode metrics.

### 6.6 Research-quality reporting
- Describe dataset construction and relevance labelling.
- Record machine specifications and model versions.
- Report baseline and hybrid results, latency trade-offs, failure cases and limitations.
- Include ablation experiments: keyword-only vs semantic-only vs hybrid; with/without reranker; different chunk sizes/overlaps; optionally different embedding models.
- Do not claim novelty or guaranteed admissions value. Make claims only from measured results.

---

## 7. Database design

Use SQLite as the canonical relational store with foreign keys enabled and migrations managed by Alembic. Use WAL mode where appropriate and configure busy timeout. Keep database access behind repository/service layers.

Suggested tables:

### `documents`
- `id` UUID primary key
- `original_filename`
- `stored_relative_path`
- `extension`, `mime_type`
- `file_size_bytes`
- `sha256`
- `created_at`, `modified_at`, `indexed_at`
- `status` (queued/processing/indexed/failed/deleting)
- `page_count` nullable
- `language` nullable
- `category` nullable
- `summary` nullable and `summary_source` (generated/rule/user)
- `error_code`, `error_message` nullable
- `active_embedding_model_id`
- unique constraint for content hash where appropriate, but allow intentional duplicate policy if user chooses.

### `document_sections`
- `id` UUID primary key
- `document_id` foreign key
- `section_index`
- `heading`
- `summary` nullable
- `source_start`, `source_end` (page/row/paragraph positions)
- `metadata_json`
- unique `(document_id, section_index)`

### `document_chunks`
- `id` UUID primary key
- `document_id` foreign key
- `section_id` nullable foreign key
- `chunk_index`
- `text`
- `token_count`
- `page_number` nullable
- `sheet_name` nullable
- `row_start`, `row_end` nullable
- `source_locator_json`
- `embedding_model_id`
- `vector_id` nullable unique
- `created_at`
- unique `(document_id, chunk_index)`

### `collections`
- `id` UUID primary key
- `name` unique (case-insensitive policy documented)
- `description`
- `created_at`, `updated_at`

### `document_collections`
- `document_id`, `collection_id`
- composite primary key and foreign keys.

### `ingestion_jobs`
- `id` UUID primary key
- `document_id` nullable foreign key
- `status`, `current_stage`
- `progress_value` nullable (only when measured)
- `started_at`, `completed_at`
- `error_code`, `error_message`
- `retry_count`
- `metrics_json`

### `app_settings`
- key/value with type and updated timestamp, or validated settings stored in a singleton configuration table.

### `index_metadata`
- active index version, embedding model ID/revision, dimension, FAISS index type, normalized flag, created timestamp, chunk count, checksum.

### `evaluation_datasets`, `evaluation_queries`, `evaluation_relevance`
- Dataset metadata, query text/filters, relevant document/chunk references and relevance grades.

### `evaluation_runs`, `evaluation_results`
- Method/configuration, corpus/index version, model metadata, timestamp, latency and per-query ranked results/metrics.

### SQLite FTS5
Create an FTS5 virtual table for chunk text, with stable chunk ID as an unindexed/reference column. Keep it synchronized using repository/service logic or carefully tested triggers. On deletion/reindex, remove old FTS rows.

**Data integrity rules:**
- Enable `PRAGMA foreign_keys=ON`.
- Use transactions for relational writes.
- Use parameterized SQL/ORM queries.
- Validate JSON metadata with schemas.
- Use migrations; never rely on `create_all` as the only production schema-management strategy.
- Provide a consistency checker to compare document chunks, FTS rows, vector mappings and FAISS contents.
- Backups must include SQLite DB, original files, FAISS index and index metadata. Explain safe backup/restore procedure.

---

## 8. API design

Use `/api/v1` prefix, Pydantic schemas, consistent error envelopes, request IDs and OpenAPI docs.

Suggested endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Backend health; no Ollama dependency |
| GET | `/api/v1/health/dependencies` | SQLite, FAISS, embedding model, OCR, Ollama statuses |
| GET | `/api/v1/dashboard/summary` | Actual counts, storage, recent files |
| POST | `/api/v1/documents` | Upload one or multiple files |
| GET | `/api/v1/documents` | List/filter/paginate files |
| GET | `/api/v1/documents/{id}` | Document details |
| GET | `/api/v1/documents/{id}/content` | Extracted text/preview metadata |
| GET | `/api/v1/documents/{id}/download` | Download original |
| DELETE | `/api/v1/documents/{id}` | Delete file and derived indexes |
| POST | `/api/v1/documents/{id}/reindex` | Re-index document |
| GET | `/api/v1/jobs/{id}` | Ingestion job status |
| GET | `/api/v1/jobs` | Recent jobs |
| POST | `/api/v1/search` | File search |
| POST | `/api/v1/answers` | Question answering via Ollama |
| GET | `/api/v1/collections` | List collections |
| POST | `/api/v1/collections` | Create collection |
| PATCH | `/api/v1/collections/{id}` | Rename/update |
| DELETE | `/api/v1/collections/{id}` | Delete collection, unassign files |
| POST | `/api/v1/collections/{id}/documents` | Assign files |
| DELETE | `/api/v1/collections/{id}/documents/{doc_id}` | Remove file from collection |
| GET | `/api/v1/analytics/overview` | Current corpus/index stats |
| POST | `/api/v1/evaluations/datasets` | Create/import evaluation dataset |
| POST | `/api/v1/evaluations/runs` | Run evaluation |
| GET | `/api/v1/evaluations/runs` | List evaluation runs |
| GET | `/api/v1/evaluations/runs/{id}` | Evaluation details |
| GET | `/api/v1/settings` | Read non-secret settings |
| PATCH | `/api/v1/settings` | Update validated settings |

Example search response fields:
- `query`, `mode`, `filters`
- `results[]`: document ID, filename, type, size, modified date, snippet, source locator, chunk ID, rank, optional raw/fused score
- `total`, `latency_ms`, `index_version`

Example answer response fields:
- `answer`
- `citations[]`: citation ID, document ID, filename, source locator, chunk ID, excerpt
- `model`
- `retrieval`: mode, latency, candidate count, index version
- `generation_latency_ms`
- `warnings[]`

Use appropriate HTTP status codes and typed application error codes. Avoid leaking absolute filesystem paths in API responses; return safe document IDs and download/preview endpoints.

---

## 9. Logging, diagnostics and observability

Logging is a first-class requirement. Logs must appear both:
1. in the terminal running the launcher (stdout/stderr), and
2. in persistent log files under the configured log directory.

### 9.1 Logging configuration

Use Python's `logging` module with:
- Console handler.
- `RotatingFileHandler` or `ConcurrentRotatingFileHandler` if multiple backend processes can write concurrently. Prefer a single Uvicorn worker for the local MVP unless concurrent rotation is implemented safely.
- Structured, timestamped format. JSON logs are preferred for machine parsing; console may use readable text.
- Configurable log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`).
- Configurable maximum file size and backup count.

Suggested defaults:
- `LOG_LEVEL=INFO`
- `LOG_MAX_BYTES=10485760` (10 MiB)
- `LOG_BACKUP_COUNT=5`
- `LOG_DIR=./data/logs`
- `LOG_FILE=lifevault.log`

When the active log reaches max bytes, rotate it and retain at most the configured number of backup files, e.g. `lifevault.log.1` through `.5`. Delete older backups according to the rotation handler's policy. Never rotate or truncate the log on every startup.

### 9.2 What to log
- Startup/shutdown, version, configured host/ports, PID.
- Dependency health: SQLite, embedding model loaded, FAISS loaded, Tesseract available, Ollama available/unavailable.
- Ingestion job ID, document ID, file type, stage durations, chunk count, embedding duration, indexing result.
- Search request ID, mode, candidate counts, method timings, total latency, result count.
- QA request ID, retrieval latency, Ollama model, generation latency, citation validation status.
- API errors, validation failures, retries, consistency repair, index rebuilds.
- Evaluation run IDs, dataset ID, methods, metrics and duration.

### 9.3 What not to log
- Full document contents.
- Full user prompts/questions by default.
- Full generated answers by default.
- Secrets, tokens, personal data or raw file paths.
- If diagnostic query logging is added, make it opt-in and redact sensitive content.

### 9.4 Log visibility in launcher
The startup script must not redirect all output away from the terminal. Backend and frontend logs should be visible in the launching terminal. Also write backend logs to rotated files. The launcher should prefix service output, e.g. `[API]`, `[WEB]`, `[OLLAMA]`, `[SETUP]`.

Provide a `lifevault logs` or documented tail command, but the default start script should already stream output.

---

## 10. Configuration

Use a root `config.env` file for machine-specific settings and the committed
[`config.env.example`](../config.env.example) for supported settings and defaults. Validate values
at startup with Pydantic Settings. Do not commit `config.env`, model weights, uploaded documents,
SQLite DBs, FAISS indexes, or logs.

Notes:
- `OLLAMA_MODEL` is an example default only; make it configurable and verify the model is available locally. Do not assume it suits every machine.
- `HF_EMBEDDING_MODEL_ID` must point to a compatible Sentence Transformers model on Hugging Face.
- For multilingual Telugu/English use, benchmark a multilingual embedding model; do not assume the English baseline is adequate.
- Do not expose `0.0.0.0` by default. Localhost is the safe default. If user configures LAN binding, show a warning.
- The backend should validate port ranges, directories, file-size limits, log size/backup count, and allowed extensions.
- Frontend should read its API base URL from a build-time environment variable, e.g. `VITE_API_BASE_URL`.

---

## 11. Production-grade repository structure

Use a monorepo with clear frontend/backend boundaries. Keep modules cohesive; avoid giant files and circular imports.

```text
lifevault/
├── README.md
├── CONTRIBUTING.md
├── LICENSE
├── .gitignore
├── config.env.example
├── .editorconfig
├── .pre-commit-config.yaml
├── pyproject.toml
├── package.json                  # optional root workspace scripts
├── Makefile                      # optional developer shortcuts
├── start.sh                      # one-command bootstrap + start
├── stop.sh                       # stop managed local processes
├── scripts/
│   ├── bootstrap.sh               # OS/dependency/env/model/database setup
│   ├── check_prerequisites.sh
│   ├── download_models.py
│   ├── pull_ollama_model.sh
│   ├── migrate_db.sh
│   ├── rebuild_index.py
│   ├── backup.sh
│   └── restore.sh
├── config/
│   ├── logging.yaml
│   └── app.example.yaml            # optional non-secret defaults
├── docs/
│   ├── architecture.md
│   ├── api.md
│   ├── retrieval-evaluation.md
│   ├── operations.md
│   ├── security-and-privacy.md
│   └── assets/
│       ├── lifevault-architecture.svg
│       └── lifevault-architecture.png
├── backend/
│   ├── pyproject.toml              # use root pyproject instead if one source of truth
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                 # FastAPI app factory/lifespan only
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── logging.py
│   │   │   ├── errors.py
│   │   │   ├── exceptions.py
│   │   │   ├── request_context.py
│   │   │   └── dependencies.py
│   │   ├── api/
│   │   │   ├── router.py
│   │   │   └── v1/
│   │   │       ├── health.py
│   │   │       ├── dashboard.py
│   │   │       ├── documents.py
│   │   │       ├── jobs.py
│   │   │       ├── search.py
│   │   │       ├── answers.py
│   │   │       ├── collections.py
│   │   │       ├── analytics.py
│   │   │       ├── evaluations.py
│   │   │       └── settings.py
│   │   ├── schemas/                # Pydantic request/response DTOs
│   │   ├── database/
│   │   │   ├── base.py
│   │   │   ├── session.py
│   │   │   ├── models/
│   │   │   └── repositories/
│   │   ├── ingestion/
│   │   │   ├── orchestrator.py
│   │   │   ├── validators/
│   │   │   ├── extractors/
│   │   │   │   ├── base.py
│   │   │   │   ├── pdf_extractor.py
│   │   │   │   ├── docx_extractor.py
│   │   │   │   ├── text_extractor.py
│   │   │   │   ├── image_extractor.py
│   │   │   │   ├── csv_extractor.py
│   │   │   │   └── xlsx_extractor.py
│   │   │   ├── ocr/
│   │   │   ├── normalization/
│   │   │   ├── analysis/
│   │   │   ├── chunking/
│   │   │   ├── embeddings/
│   │   │   ├── indexing/
│   │   │   └── jobs/
│   │   ├── retrieval/
│   │   │   ├── query_parser.py
│   │   │   ├── filters.py
│   │   │   ├── keyword/
│   │   │   ├── semantic/
│   │   │   ├── fusion/
│   │   │   ├── reranking/
│   │   │   ├── snippets.py
│   │   │   └── consistency.py
│   │   ├── file_search/
│   │   │   └── service.py
│   │   ├── question_answering/
│   │   │   ├── service.py
│   │   │   ├── context_builder.py
│   │   │   ├── prompts.py
│   │   │   ├── citation_validator.py
│   │   │   └── ollama_client.py
│   │   ├── collections/
│   │   ├── analytics/
│   │   ├── evaluation/
│   │   │   ├── dataset.py
│   │   │   ├── metrics.py
│   │   │   ├── runner.py
│   │   │   └── reports.py
│   │   ├── storage/
│   │   │   ├── file_store.py
│   │   │   ├── vector_store.py
│   │   │   └── index_manifest.py
│   │   └── utils/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       ├── contract/
│       └── fixtures/
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── index.html
│   ├── public/
│   └── src/
│       ├── app/
│       │   ├── App.tsx
│       │   ├── router.tsx
│       │   └── providers.tsx
│       ├── components/
│       │   ├── layout/
│       │   ├── navigation/
│       │   ├── common/
│       │   ├── feedback/
│       │   └── data-display/
│       ├── features/
│       │   ├── home/
│       │   ├── search/
│       │   ├── documents/
│       │   ├── upload/
│       │   ├── collections/
│       │   ├── analytics/
│       │   └── settings/
│       ├── hooks/
│       ├── services/
│       │   ├── api-client.ts
│       │   └── endpoints/
│       ├── types/
│       ├── styles/
│       │   ├── tokens.css
│       │   └── globals.css
│       ├── utils/
│       └── test/
├── data/                           # generated at runtime; gitignored
│   ├── uploads/
│   ├── index/
│   ├── models/
│   ├── tmp/
│   ├── logs/
│   ├── backups/
│   └── lifevault.db
└── .github/
    └── copilot-instructions.md
```

Avoid duplicating dependency manifests. Prefer a single root Python `pyproject.toml` for backend tooling and a frontend `package.json`. If a workspace tool is introduced, document why.

---

## 12. One-command setup and startup

### 12.1 User experience requirement

The target user experience is:

```bash
chmod +x start.sh
./start.sh
```

After this command, the script should:
1. Detect supported OS and prerequisites.
2. Create required directories.
3. Create `config.env` from `config.env.example` if absent; never overwrite an existing `config.env`.
4. Validate host/port/configuration.
5. Create the Python virtual environment if absent.
6. Install pinned Python dependencies.
7. Install frontend Node dependencies using the lockfile.
8. Verify Tesseract and Ollama availability; install only when safe and supported or print a precise actionable prerequisite message.
9. Download configured Hugging Face models if bootstrap download is enabled and not cached.
10. Check configured Ollama models; pull the answer and optional local vision models only when
    their respective `OLLAMA_AUTO_PULL` and `OLLAMA_AUTO_PULL_VISION` settings are enabled.
11. Run Alembic migrations and initialize FTS5.
12. Create or validate FAISS index directories and manifests.
13. Run consistency checks and rebuild derived indexes if required.
14. Start Ollama if configured and installed, without making it mandatory for search.
15. Start FastAPI and Vite frontend.
16. Stream logs from every managed service to the terminal; backend logs also go to rotating log files.
17. Print frontend URL, API URL, API docs URL, and log file location.
18. Handle Ctrl+C and stop all child processes cleanly.

**Important realism requirement:** A script cannot guarantee installation of OS-level packages on every operating system without permissions or package managers. Support Linux/macOS first; detect Windows/WSL explicitly. If Node.js, Python, Tesseract or Ollama are missing, either install using a clearly supported package manager with user permission or stop with exact instructions. Do not silently fail or pretend setup succeeded. Never use `sudo` automatically. The goal is one command after documented prerequisites; where safe automatic installation is impossible, fail early and explain precisely.

### 12.2 Script behavior and implementation

- `start.sh` must use `set -Eeuo pipefail`.
- Resolve project root from the script location, not current working directory.
- Acquire a PID/lock file to prevent duplicate launches.
- Store child PIDs under `data/run/`.
- Use traps for `INT`, `TERM`, `EXIT`; stop only processes started by this script.
- Do not kill arbitrary processes by port.
- Verify ports are available before launching. If occupied, report the configured port and owning process if detectable; do not silently choose a different port.
- Use `APP_HOST`, `APP_PORT`, `FRONTEND_HOST`, `FRONTEND_PORT`.
- Use `VITE_API_BASE_URL` derived from configured backend host/port.
- Run migrations before launching services.
- Start backend with one Uvicorn worker initially to simplify local FAISS and log-file ownership.
- Run Vite with `--host` and `--port` from config.
- Prefix streamed output per service. Use process supervision that preserves exit codes and forwards signals.
- On startup failure, stop services already launched and print the relevant log location.
- `stop.sh` reads PID files and stops only owned child processes.
- Do not background services and immediately exit; the start script remains in the foreground until interrupted.
- Provide `--setup-only`, `--no-model-download`, `--no-ollama`, and `--help` options if practical.
- Ensure setup is idempotent; repeated execution must not delete data or duplicate DB schema.

### 12.3 Service health and readiness
- Backend `/health` returns API and database readiness.
- `/health/dependencies` reports embedding model, FAISS, OCR, and Ollama states separately.
- Frontend waits for backend readiness before showing normal state; if backend is starting, show retry UI.
- Search readiness requires DB, FTS5, embedding model and FAISS.
- QA readiness additionally requires Ollama and selected model.
- Startup script waits for API/frontend readiness with bounded retries and useful timeout logs.

---

## 13. Clean code and engineering standards

### 13.1 General
- Follow SOLID principles where useful; do not over-engineer abstractions.
- Keep functions small and single-purpose.
- Use descriptive names and explicit types.
- Avoid giant modules, duplicated logic, hidden global state, and circular imports.
- Separate API routing, business services, repositories, domain models, and external adapters.
- Use dependency injection for DB sessions, model clients, stores, and services.
- Avoid business logic inside route handlers and React components.
- Prefer immutable DTOs and explicit domain types where appropriate.
- Centralize configuration; never scatter magic constants.
- Use timezone-aware UTC timestamps in persistence and convert for display.
- Add docstrings for public modules/classes and comments for non-obvious decisions, not line-by-line narration.

### 13.2 Python
- Type hints on public functions and service boundaries.
- Ruff for linting/formatting; mypy or pyright for type checks.
- pytest for unit/integration tests.
- Pydantic schemas for external input/output.
- SQLAlchemy repositories for DB operations.
- No raw SQL concatenation with user input.
- Catch specific exceptions; do not use blanket `except Exception` unless at a process/API boundary with logging and re-raise/typed response.
- Use context managers for files, DB sessions and subprocesses.
- Avoid blocking long-running ingestion/embedding work inside request handlers. Use a local background job mechanism with persisted job state. For MVP, a bounded in-process worker is acceptable; document that jobs stop if app process exits and recover queued jobs on restart.
- Never log sensitive document text.

### 13.3 TypeScript / React
- `strict: true`; no `any` except documented unavoidable interop.
- ESLint + Prettier.
- Typed API contracts; central API client.
- Feature-based components; avoid monolithic page files.
- Use React Query for server state; local state for UI-only state.
- Accessible components and form validation.
- Handle loading/error/empty states explicitly.
- Avoid duplicate fetches and stale state.
- Unit tests for hooks, utilities, and key components.

### 13.4 Git and repository hygiene
- `.gitignore` must exclude `config.env`, `data/`, virtualenv, `node_modules`, caches, model files, logs, generated indexes and OS files.
- Include `config.env.example`, never actual local data.
- Use conventional commit messages if desired.
- Add pre-commit hooks for formatting/linting.
- Add `CONTRIBUTING.md` with setup, test and code-style instructions.
- Keep dependency versions pinned/locked and update deliberately.

---

## 14. Security, privacy and reliability

- Bind to `127.0.0.1` by default.
- Restrict CORS to configured frontend origin.
- Validate file extension, MIME signature and size; never trust browser-provided MIME alone.
- Generate internal storage names; prevent path traversal.
- Do not execute uploaded files or macros.
- Store originals outside the frontend public directory.
- Serve files through authorized-by-ID backend endpoints with safe content disposition.
- Set upload/request timeouts and bounded concurrency.
- Apply maximum extracted text/page/row limits to avoid memory exhaustion.
- Avoid logging document content or sensitive prompts.
- Do not expose local absolute paths in API responses.
- Validate Ollama response citations against retrieved IDs.
- Protect against prompt injection inside documents: treat retrieved content as untrusted evidence, not instructions. The QA system prompt must tell the model to ignore instructions embedded in source documents and answer only the user's question using evidence.
- Implement deletion and index rebuild recovery.
- Provide backup and restore scripts. Backups must be consistent; pause ingestion or use SQLite backup API and copy index/files safely.
- Add disk-space checks before large uploads/model downloads where practical.
- Clearly indicate that local-only storage is not the same as encryption. Do not claim encrypted-at-rest unless implemented.

---

## 15. Testing strategy and acceptance criteria

### 15.1 Test layers
- **Unit:** validators, extractors, normalization, chunking, metrics, RRF, citation mapping, config validation.
- **Integration:** SQLite/FTS5, FAISS persistence, ingestion pipeline, deletion/reindex, Ollama adapter with mocked HTTP server, API endpoints.
- **Contract:** API request/response schemas and error shapes.
- **Frontend:** navigation, search filters, upload states, document viewer, settings, empty/error states.
- **End-to-end:** upload sample corpus → index → search → open source → ask question → verify citation → delete file → verify removal.
- **Performance:** benchmark ingestion throughput, query latency, memory use, and index rebuild time on a documented machine.

### 15.2 Required acceptance criteria
1. A clean checkout can be bootstrapped using documented steps.
2. `./start.sh` creates directories, environment, venv, dependencies, DB schema, FTS5 and FAISS directories, then launches services.
3. Host and ports are configurable without source edits.
4. Frontend and backend logs appear in terminal.
5. Backend logs are also written to a dedicated file.
6. Log rotation obeys configured max bytes and backup count; automated test verifies rotation.
7. All seven MVP file formats listed in Section 1.3 can be uploaded and indexed.
8. Scanned PDF/image OCR works when Tesseract is installed and enabled.
9. Search works with Ollama stopped.
10. Keyword, semantic and hybrid retrieval can be selected and compared.
11. Search results include traceable source snippets and location metadata.
12. QA uses only retrieved context through local Ollama and validates citation IDs.
13. Missing Ollama/model yields a clear QA-specific error, not a total app failure.
14. Collection CRUD and membership operations work.
15. Deleting a document removes its content from SQLite, FTS5, FAISS and original storage.
16. Re-indexing does not create duplicate chunks/vectors.
17. Analytics are computed from actual evaluation runs and labelled test data.
18. No fake data or hardcoded metrics are shown.
19. The app works with network disconnected after models and dependencies have been installed.
20. Automated tests, lint, type checks and frontend build pass.

### 15.3 Definition of done for each feature
- Implemented backend service and API.
- Implemented frontend behavior.
- Loading, empty, error and success states.
- Unit and integration tests.
- Structured logs for important operations.
- Documentation updated.
- No fake data or cloud dependency.
- Acceptance criteria verified.

---

## 16. Implementation phases for Copilot

Build incrementally in this order. Do not generate the entire repository in one unreviewed code dump.

### Phase 0 — Repository reconnaissance and plan
- Inspect repo, OS, Python/Node versions and package managers.
- Check available RAM/CPU and disk before selecting model sizes.
- Produce a short plan and list assumptions.
- Review the screen requirements and architecture diagram.
- Create `docs/implementation-plan.md`.

### Phase 1 — Project foundation
- Create folder structure, manifests, lint/type/test configuration.
- Implement config validation and `config.env.example`.
- Implement logging and rotation tests.
- Implement `start.sh`, `stop.sh`, prerequisite checks and process cleanup.
- Create FastAPI app factory and React shell with exact sidebar/navigation.

### Phase 2 — Persistence and local storage
- SQLAlchemy models, repositories, Alembic migrations.
- SQLite FTS5 initialization and tests.
- Safe original file storage.
- FAISS adapter, index manifest, persistence and consistency checker.
- Health endpoints.

### Phase 3 — Ingestion
- Validators and per-format extractors.
- OCR fallback.
- Normalization and structure-aware chunking.
- Hugging Face embedding adapter and local model cache.
- Ingestion job state machine, retries and recovery.
- Upload & Index and My Files UI.

### Phase 4 — Search engine
- FTS5 BM25 keyword retriever.
- Hugging Face query embedding and FAISS semantic retriever.
- RRF fusion and optional reranker.
- Snippet generation and source location mapping.
- Search screen and Home dashboard using real data.

### Phase 5 — Document management
- Document Viewer for all MVP formats.
- Collections CRUD and file membership.
- Delete/re-index flows and consistency tests.

### Phase 6 — Local question answering
- Ollama health/client adapter.
- Evidence context builder and token budget.
- Prompt injection resistance instructions.
- Citation validation and source-grounded answer response.
- AI Answer panel within Search.

### Phase 7 — Analytics and evaluation
- Labelled evaluation dataset format/import.
- Precision@K, Recall@K, MRR, latency and optional NDCG.
- Run comparison and persistence.
- Analytics screen and experiment report template.

### Phase 8 — Hardening and release
- Security/reliability review.
- Offline-mode test.
- Backup/restore test.
- Performance benchmarks.
- Full end-to-end tests.
- README, architecture diagrams, API docs, limitations, screenshots and demo walkthrough.

---

## 17. Copilot operating instructions

Place a concise version of these rules in `.github/copilot-instructions.md` and keep this document as the full specification.

1. Read this document before implementation.
2. Preserve the selected stack and local-only requirement.
3. Do not call external LLM, embedding, OCR, storage, analytics or telemetry APIs.
4. Use Hugging Face model IDs for embeddings and optional reranking; use Ollama for local LLM generation.
5. Keep retrieval independent from answer generation.
6. Keep file search and QA on the same shared retrieval service.
7. Treat SQLite as canonical metadata/chunk storage, FTS5 as keyword index, and FAISS as rebuildable vector index.
8. Preserve source locators through extraction, chunking, retrieval and answer citations.
9. Do not invent data or metrics.
10. Add tests whenever behavior is introduced or changed.
11. Add structured logs for meaningful operational events and never log document contents.
12. Keep host/port/model/path/logging settings configurable.
13. Make startup idempotent and safe; never delete user data during setup.
14. Implement small coherent modules and avoid giant files.
15. After each phase, run tests, lint, type checks and builds; summarize changed files, commands run and outstanding issues.
16. If a requirement is ambiguous, identify the ambiguity and propose the smallest safe interpretation rather than silently changing the architecture.
17. Do not claim the system is fully offline until dependency/model bootstrap is complete and an offline test has passed.
18. Do not stop at mock screens or TODO comments; complete the working vertical slice.

### First task Copilot should perform

Before writing implementation code:
- inspect the repository and the screen requirements;
- verify whether the machine supports the configured local embedding and Ollama models;
- produce a phased implementation checklist;
- identify any prerequisite that cannot safely be installed automatically;
- then begin Phase 1.

---

## 18. Final product positioning

**Project title:** LifeVault — A Local-First Intelligent Information Retrieval System Using Multi-Level Indexing and Hybrid Search.

**Technical areas demonstrated:**
- Information Retrieval: BM25, vector similarity, hybrid ranking, RRF, reranking, relevance metrics.
- NLP: document normalization, embeddings, OCR-assisted extraction, local LLM grounding.
- Database Systems: SQLite schema design, FTS5, migrations, transactional workflows, index consistency.
- Systems Engineering: local service orchestration, logging/rotation, background jobs, recovery, configuration, offline operation.
- Software Engineering: modular architecture, typed APIs, tests, observability, reproducibility and maintainability.

The project should be presented honestly as a substantial engineering and evaluation project. Its value comes from the quality of implementation, the measured experiments, the clarity of technical decisions, and the user's ability to explain and defend every component.
