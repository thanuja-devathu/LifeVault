# Implementation plan and status

Historical environment (Phase 0): Linux x86_64, 128 logical CPUs, ~500 GB RAM, no usable GPU, Python 3.12,
Node 20, Tesseract 5.3 (eng), Ollama 0.32 with several local models. CPU embedding with
`all-MiniLM-L6-v2` is comfortable; Ollama model is chosen in `config.env`.

Assumptions / interpretations:
- Embedding/reranker models are cached Hugging Face models. Ollama is used for answer generation
  and, when enabled, visual descriptions of images.
- Document statuses on `documents.status` are the fine-grained pipeline stages shown in the UI.
- Storage "budget" in the sidebar is a configurable soft budget (`STORAGE_BUDGET_MB`), not a quota.
- Windows is supported through WSL2 only.

| Phase | Scope | Status |
|---|---|---|
| 1 | Foundation: config, logging + rotation test, start/stop scripts, FastAPI factory, React shell | done |
| 2 | SQLAlchemy models, Alembic, FTS5, file store, FAISS adapter + manifest + consistency checker, health | done |
| 3 | Validators, 7 extractors, OCR fallback, chunking, HF embeddings, job runner/recovery, Upload & My Files UI | done |
| 4 | FTS5 BM25, semantic, RRF, optional reranker, snippets; Search + Home | done |
| 5 | Document viewer, collections, delete / re-index | done |
| 6 | Ollama client, evidence builder, prompts, citation validation, AI Answer panel | done |
| 7 | Evaluation datasets, metrics, runs, Analytics UI | done |
| 8 | Security review, offline mode, backup/restore, benchmarks, e2e tests, docs | done — see [benchmarks.md](benchmarks.md) |

Quality pass (after Phase 8): routes made thin (logic lives in services), large modules split,
zero lint/type suppressions, docstrings on every public class, chunk offsets and section summaries,
a bounded metadata ranking signal, document rename, debounced FAISS writes, an atomic duplicate
check, API contract tests, concurrency/stability tests and a real-browser end-to-end suite.

See the [current architecture](architecture.md) for component boundaries and
[benchmarks](benchmarks.md#not-verified) for historical verification limitations.
