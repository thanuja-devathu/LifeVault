# LifeVault — Copilot instructions

Full specification: `docs/requirements.md` (authoritative). Current architecture:
`docs/architecture.md`. API contract: `docs/api.md`.

1. Local-first: never call external LLM, embedding, OCR, storage, analytics or telemetry APIs.
2. Embeddings/reranker = Hugging Face models (local cache); Ollama handles answers and optional
   image descriptions.
   Ollama answer and vision model auto-pulls are independently opt-in in `config.env`.
3. Keep retrieval independent of generation; file search and QA share `RetrievalService`.
4. SQLite is canonical (chunks + embeddings); FTS5 = keyword index; FAISS = rebuildable vector index.
5. Preserve source locators through extraction → chunking → retrieval → citations.
6. Never invent data or metrics in the UI or API; no seeded/sample records in production mode.
7. Add tests for behaviour changes; run ruff, mypy, pytest and the frontend lint/typecheck/test/build.
8. Never log document text, queries or answers. Keep host/ports/models/paths/logging configurable.
9. Startup must be idempotent and must never delete user data. Never use `sudo` in scripts.
10. Small cohesive modules; no business logic in route handlers or React components.
