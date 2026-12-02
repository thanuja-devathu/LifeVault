# Verification and benchmark results

All figures below were measured on one machine and are **not** general claims.
The [architecture diagram](architecture.md) describes the current component boundaries; the
measurements and checks below are historical and do not certify later changes.

**Machine:** Linux x86_64, 128 logical CPUs, 503 GB RAM, no usable GPU, Python 3.12.3, CPU-only PyTorch.
**Embedding model:** `sentence-transformers/all-MiniLM-L6-v2` (384-d), exact `IndexFlatIP`.

## Performance (`scripts/benchmark.py --docs 200 --queries 100`)

Synthetic corpus (fixed seed, topic-vocabulary text, 200 TXT files × ~600 words → 400 chunks).
It exercises the system; it says nothing about retrieval *quality*.

| Metric | Result |
|---|---|
| Upload accepted (200 files, API) | 1.9 s |
| Upload → all indexed (extract, chunk, embed, SQLite+FTS5+FAISS) | 16.2 s (12.4 docs/s, 24.7 chunks/s), 0 failures |
| Retrieval latency, keyword (mean / p95) | 9.8 ms / 11.2 ms |
| Retrieval latency, semantic (mean / p95) | 30.0 ms / 33.1 ms |
| Retrieval latency, hybrid (mean / p95) | 38.0 ms / 39.2 ms |
| Process RSS after start / after workload | 176 MB / 779 MB (includes the embedding model and torch) |
| FAISS rebuild from SQLite-stored embeddings (400 vectors) | 0.03 s, consistent afterwards |

Latency is measured by calling the search service directly (retrieval, document grouping and snippets;
no HTTP/JSON). Hybrid is not faster than semantic here: query embedding dominates, and the keyword arm
does not overlap with it much under the Python GIL. With the cross-encoder reranker enabled, a query on a
7-file corpus took ≈ 60–95 ms (reranking ≈ 94 ms for the top 10 chunks).

Re-run on your own machine: `.venv/bin/python scripts/benchmark.py --docs 500 --queries 200`.

## Feature checks performed

| Check | How | Result |
|---|---|---|
| Backend tests: unit, integration, contract, stability, e2e | `pytest` (104 tests, ~90 s) | pass |
| Frontend tests, lint, typecheck, build | `npm test / lint / typecheck / build` (154 tests) | pass |
| Static quality | `ruff check`, `ruff format --check`, `mypy` (120 files); no `type: ignore`/`noqa` in `backend/app` or `scripts`; every public class and module documented | pass |
| All 7 formats upload and index; OCR on a scanned PDF and a PNG | integration test + browser e2e | pass |
| Keyword / semantic / hybrid / hybrid + reranker selectable and comparable | integration test, Analytics UI, `run_ablation.py` | pass |
| Q&A uses only retrieved evidence, validates citations, handles insufficient evidence | mocked + real Ollama (`llama3.1:8b`; see the realistic-corpus check below) | pass |
| Search works with Ollama stopped; `/answers` returns `LLM_UNAVAILABLE`; UI shows a clear message | integration + browser e2e | pass |
| Delete removes DB rows, FTS rows, FAISS vectors and the original; re-index never duplicates | integration | pass |
| **Concurrency:** 36 documents uploaded in parallel with searches and polling (2 ingestion workers), then concurrent delete / re-index / rename racing with searches: no 5xx, no failed documents, SQLite = FTS5 = FAISS afterwards | stress test against a real uvicorn server, repeated 4× | pass |
| Deleting 16 documents while they are still being indexed leaves no orphans | stress test | pass |
| 6 simultaneous uploads of the same file store it once (a real race found and fixed) | stress test | pass |
| A restart re-queues documents left in the queue; a corrupt file fails alone and can be retried | integration | pass |
| FAISS writes are debounced; losing them is repaired from SQLite embeddings | integration | pass |
| Backup → destroy → restore round trip | integration using `scripts/backup.sh` / `restore.sh` | pass |
| Offline: Hugging Face offline flags plus a dead network proxy; search and cited Q&A still work | live run | pass |
| **Clean checkout:** copy without `.venv`, `node_modules`, `data`, `.tools` → `./start.sh --setup-only` creates the venv, installs dependencies, creates the database and runs all migrations, exits 0 (about 1 min); a second run takes about 1 s; a busy port is reported with its owner and no stale lock is left | live run | pass |
| API contract: every endpoint in spec §8 exists; every endpoint the frontend calls exists in the backend OpenAPI; error envelope shape for 404/409/413/415/422/503 | contract tests | pass |
| **Real-browser journey (Chrome via Playwright):** empty home and sidebar order; upload with Browse and drag-and-drop; client-side rejection; duplicate Skip/Replace; filter, rename (extension rule), re-index, download, delete with confirmation; search with highlight and ranking-score label; open PDF at page with working page/zoom controls; AI-down message; collections create / add files / filter / delete keeps files; analytics dataset import → run → chart; settings persistence, dark theme, re-index warning dialog with 3 buttons; focus indicators; no horizontal overflow on every page at 390 px and 820 px | `backend/tests/e2e` (12 tests) | pass |

## Realistic-corpus check (English, Linux)

23 files in 6 formats (8 PDFs including a scanned receipt, 4 DOCX, 5 TXT, 2 CSV, 2 XLSX, 2 PNG
screenshots) with 31 search queries (23 keyword-style, 8 paraphrases) and 40 questions (32
answerable, 8 not answerable from the files). Real server, real Ollama, `all-MiniLM-L6-v2`.

| Check | Result |
|---|---|
| Search, right file ranked first (hit@1) | keyword 25/31, semantic 30/31, hybrid 30/31, hybrid + reranker 30/31 |
| Search, right file in the top 3 (hit@3) | keyword 27/31, semantic 31/31, hybrid 31/31 |
| Questions answered correctly with a citation | `llama3.1:8b` 32/32; `llama3.2:3b` 31/32; `phi4` 32/32; `mistral:7b` 30/32; `gemma3` 32/32 |
| Unanswerable questions refused | `llama3.1:8b` 8/8; `llama3.2:3b` 8/8; `phi4` 8/8; `mistral:7b` 8/8; `gemma3` 4/8 (answers from unrelated text) |
| Mean answer time (retrieval + generation) | about 1 s per question for every model above (CPU only) |

Keyword mode misses paraphrases by design ("how much do I pay each month for my flat").

Robustness probes run against the live server, with every defect they found fixed (regression
tests added where practical):

- Hostile uploads: empty, whitespace-only, binary renamed `.txt`, corrupt PDF/DOCX/XLSX, fake PNG,
  `.exe`, no extension, `../` and absolute paths in the filename, NUL bytes, 400-character names,
  Unicode names, 60 MB file, 30 files in one request, UTF-16 and Latin-1 text. All rejected or
  failed cleanly; error messages no longer include server paths or library internals.
- 40 awkward search strings (quotes, `*`, `NEAR(`, SQL, emoji, NUL, 500+ characters) in keyword and
  hybrid mode: no 5xx.
- 60 s mixed stress (3 uploaders, 4 searchers, 2 question askers, deleter, dashboard polling): about
  680 uploads, 175 searches, 50 answers, 72 deletes, zero 5xx, no errors in the log, SQLite = FTS5 =
  FAISS afterwards.
- `kill -9` of the API while indexing: restart reports "Recovered 10 interrupted ingestion jobs",
  the index is consistent and every file ends up indexed.
- Large inputs: 300-page PDF (10 s), 50,000-row XLSX (51 s), 200,000-row CSV (22 s), 5 MB single
  line, 2,000-row DOCX table; a fact on page 217 and in the last spreadsheet rows is found.

Defects found and fixed in this round: ranking let a file with several weak chunks outrank the file
with the best match; refusals phrased as "There is no mention of…" were reported as answers with
citations; replies with no citation were returned; `[S1-S3]` citation ranges were not understood;
unrelated queries listed unrelated files; `total` changed with the page size; files vanished from
search while being re-indexed; blank queries and collection names were accepted; partly indexed
files (spreadsheet row limit) gave no notice; raw library errors and server paths appeared in file
errors; React Router console warnings.

The browser tests found and fixed two real responsive bugs (My Files and Analytics overflowing narrow screens).

## Operations check (single config file, logging, one-script start-up)

Run from clean copies of the repository (no `.venv`, `node_modules`, `data`, `.tools`):

| Check | Result |
|---|---|
| `./start.sh --setup-only` from scratch; database created with all 3 migrations; second run is idempotent and skips finished steps | pass (about 57 s, then 1.2 s) |
| Full launch from the clean copy; upload, search, cited answer and off-topic refusal work | pass |
| Terminal and log file receive identical lines (286 of 286 in the setup run); format `<ISO-8601> <LEVEL> <component>: <message>` | pass |
| Log rotation driven by `LOG_MAX_FILE_SIZE` / `LOG_MAX_BACKUP_FILES` (20KB and 2 in the historical live check; script and API then wrote the same file) | pass |
| Bad values stop immediately with a named error and a FATAL line in terminal and file: `LOG_LEVEL=LOUD` (29 ms), `CHUNK_OVERLAP_TOKENS=900` (caught by the application's own validation), a malformed line, a missing `config.env` | pass |
| Second `./start.sh` while running is refused; `kill -9` of the API makes the launcher name the dead service, stop the rest and exit non-zero; `./stop.sh` frees both ports | pass |
| Historical runtime bootstrap check: private Python 3.12 and checksum-verified Node 20 installed under `.tools/`. Python provisioning now requires an already installed uv. | pass |

These are historical results, not a fresh-install certification of the current launcher.
Tesseract is now a manual prerequisite when OCR is enabled. Windows and macOS were not exercised.

## Not verified

- Windows/macOS (Linux only; Windows is supported through WSL2 by design). Non-English text.
- Multilingual (Telugu) retrieval with `intfloat/multilingual-e5-small`: the prefix handling exists but was not benchmarked, and only English OCR data is installed.
- Corpora beyond a few hundred documents, and real-world retrieval quality on your own files (use Analytics and `scripts/run_ablation.py` with a labelled set).
- Firefox/Safari (the browser tests use Chrome).
- Authentication/encryption (intentionally out of scope: single-user local app).
