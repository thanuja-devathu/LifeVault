# Architecture

![System architecture: interface, ingestion, local storage, retrieval and cited answers](assets/lifevault-architecture.svg)

The arrows show the main data flow, not every internal method call. File search and question
answering both call the shared retrieval service. The ingestion worker can also call Ollama's
vision model when image descriptions are enabled. All backend services run in the API process;
Ollama is a separate service.
Its answer and vision model downloads are separately opt-in; see
[model operations](operations.md#models) for configuration and endpoint requirements.

## Component flows

1. **Browser and API:** The React interface sends requests through the Vite proxy to FastAPI.
   API routes validate requests and delegate to services in the backend process.
2. **Upload and ingestion:** The upload service validates files and stores originals. A bounded
   worker pool extracts content, using Tesseract OCR and optionally Ollama vision for images,
   then chunks the text and generates local Hugging Face embeddings.
3. **Storage:** SQLite holds metadata, document sections, chunks, embeddings, jobs, settings
   and evaluation records. SQLite FTS5 holds the keyword index; FAISS holds a derived vector
   index. Original files are stored separately on disk.
4. **Shared retrieval:** File search and question answering request passages using keyword,
   semantic or hybrid search. Hybrid retrieval uses reciprocal rank fusion and can apply a
   local reranker. The resulting passages retain their source locations.
5. **Results and answers:** File search returns ranked files and snippets. Question answering
   sends selected evidence to Ollama and validates the returned citations; it skips the model
   when no evidence is available.
6. **Management and analytics:** Document, collection, preview and settings services operate on
   the local stores. Evaluation runs labelled queries through the same file-search service and
   saves results in SQLite.

## Principles implemented

- **SQLite is canonical.** Chunk text, locators and float32 embeddings live in `document_chunks`.
  FTS5 (`chunk_fts`) and FAISS are derived. FAISS IDs are monotonically allocated integers
  (`index_metadata.next_vector_id`) mapped to chunk UUIDs through `document_chunks.vector_id`.
- **Consistency.** SQLite/FTS commit in one transaction; FAISS is updated afterwards and persisted
  atomically (`os.replace`). On startup `IndexService.check(repair=True)` compares chunks, FTS rows,
  vector IDs and FAISS contents and repairs from stored embeddings (`scripts/rebuild_index.py`).
- **Model safety.** The index records the embedding model; semantic search refuses to run if the
  configured model differs. "Re-index all" starts a new index version (`begin_rebuild`).
- **Retrieval independent of generation.** `RetrievalService` is shared by file search, QA, the
  document Matches tab and evaluation. Search works with Ollama stopped.
- **Traceability.** Extractors emit `Locator`s (page / section / sheet+row / lines / OCR flag) that
  are preserved through chunking, retrieval and citations.

## Code layout

| Package | Responsibility |
|---|---|
| `api/v1` | Thin FastAPI routers: validate input, call one service, shape the response |
| `services/` | Application services (documents, uploads, jobs, dashboard, health, settings, index) |
| `ingestion/` | Extractors, chunker, embeddings, orchestrator (job state machine), `persistence` (store writes) |
| `retrieval/` | Query parser, keyword/semantic retrievers, RRF, reranker, chunk resolver, consistency checker |
| `file_search/` | Document-level ranking and result building on top of retrieval |
| `question_answering/` | Evidence selection, prompts, Ollama client, citation validation, answer parsing |
| `evaluation/` | Datasets, metrics, runner, report mapping |
| `database/`, `storage/` | SQLAlchemy models/repositories/migrations; original-file store; FAISS adapter |
| `core/` | Config, logging, errors, middleware, dependency container |

Route handlers contain no business logic; services receive their collaborators through
`core/dependencies.py` (constructor injection).

## Concurrency and durability

- One Uvicorn worker; ingestion runs in a bounded in-process worker pool (`INGESTION_WORKERS`).
- Duplicate detection and registration of an upload are one atomic step (a lock), so identical
  simultaneous uploads store the file once; staging/hashing runs in parallel outside the lock.
- Deleting a document marks it `deleting` first, so an in-flight indexing job stops instead of
  re-adding rows; originals are removed from disk, FTS and FAISS.
- FAISS file writes are debounced (at most every 2 s, plus a flush on shutdown). Embeddings live in
  SQLite, so anything not yet written is restored by the startup consistency repair.

## Retrieval details

- Keyword: FTS5 BM25 with a filename column (weight 0.6). User text is tokenised and every term is
  emitted as a quoted FTS string joined with `OR`; user FTS syntax never reaches the engine.
- Semantic: L2-normalised embeddings, inner product (= cosine) over `IndexFlatIP`.
- Hybrid: Reciprocal Rank Fusion, `score = Σ 1/(k + rank)`, `k = RRF_K` (60); ties broken by best
  rank then chunk ID. Keyword and semantic arms run concurrently.
- Optional reranker: Hugging Face cross-encoder over the top `RERANK_TOP_K` fused chunks.
- Document ranking (`file_search/ranking.py`): `w(best) + 0.005 · (w(2nd) + w(3rd))` with
  `w(rank) = 1/(60 + rank)`: the best chunk decides, extra chunks add at most 1%, i.e. only break near-ties (a larger share
  let documents with many weak chunks outrank the document with the single best match). Generated metadata
  (rule-based keywords and category) is a *soft* signal only: it can add at most 5% of the best
  chunk's weight (≈ three rank positions, because the weights are flat) and never filters or drops
  a document.
- Semantic matches below `SEMANTIC_MIN_SCORE` (cosine, default 0.15) are dropped. File search
  always uses a fixed pool of the best 200 passages, so `total` does not change with page size.
- A file stays searchable while it is being re-indexed (old chunks are swapped atomically).
- Graceful degradation: if the semantic arm is unavailable, hybrid falls back to keyword with a
  warning in the response.

## Chunking

Chunks never cross a section (PDF page, DOCX heading, spreadsheet sheet). Blocks (paragraphs, table
rows) are packed to `CHUNK_TARGET_TOKENS`; table rows are atomic unless one row alone exceeds the
target; overlap re-uses trailing paragraph blocks up to `CHUNK_OVERLAP_TOKENS`. Token counts are an
approximation (word/punctuation units).

## Question answering

Evidence selection (≤ 3 chunks per document, de-duplicated, within `QA_MAX_CONTEXT_TOKENS`) →
strict prompt (answer only from evidence, cite `[S#]`, ignore instructions inside documents, reply
`INSUFFICIENT_EVIDENCE` when unanswerable) → Ollama `/api/chat` → citation validation (unknown IDs
are removed and flagged, ranges such as `[S1-S3]` are expanded). No evidence → the LLM is not
called. The model runs at temperature 0 with a fixed seed so answers are repeatable.

Reply handling (`answer_parser.py`): the `INSUFFICIENT_EVIDENCE` marker, or a reply made only of
"no information / not mentioned / cannot determine" sentences, becomes an `insufficient_evidence`
response with no citations. Such sentences are dropped from an otherwise useful answer. A reply
with no valid citation is retried once with a reminder and, if still uncited, is not returned.
When the same cited date is repeated as an adjacent alternative within a sentence, the parser
shows it once and keeps the supporting citations together. It does not merge separate claims.
