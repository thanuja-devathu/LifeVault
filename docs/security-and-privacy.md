# Security and privacy

- **Local-first.** By default, inference, OCR, storage and analytics run locally. Embedding and
  reranker inference use cached Hugging Face models; `scripts/download_models.py` can contact
  Hugging Face to download them. The application defaults `HF_HUB_DISABLE_TELEMETRY` to `1`.
  Answer generation sends the question and retrieved evidence to `OLLAMA_BASE_URL`, which
  defaults to loopback but can be configured to another endpoint. Use a trusted local endpoint
  to keep this content on the machine. Image descriptions require a loopback Ollama endpoint
  and a locally reported vision model.
- **Model downloads.** Ollama answer and vision downloads are independently opt-in and may
  access the network. See [model operations](operations.md#models) for their settings.
- **Network exposure.** API and Vite bind to `127.0.0.1` by default; CORS is restricted to
  `CORS_ORIGINS`. There is no authentication; a warning is logged if `APP_HOST` is non-loopback.
- **Uploads.** Extension allow-list, magic-byte signature check (never the browser MIME), size cap
  (`MAX_UPLOAD_MB`, streamed), empty-file rejection, SHA-256 duplicate detection. Files are stored
  under generated UUID paths outside any public directory; display names are sanitised; path
  resolution refuses traversal. Files are never executed; DOCX/XLSX macros are not run.
- **Downloads.** `/documents/{id}/download` is an attachment; `/file` serves inline only PDF/PNG/JPEG
  with `X-Content-Type-Options: nosniff`. Absolute paths are never returned except the data/log
  directory shown on Settings → Storage.
- **Resource limits.** Max PDF pages, spreadsheet rows and extracted characters
  (`MAX_PDF_PAGES`, `MAX_SPREADSHEET_ROWS`, `MAX_EXTRACTED_CHARS`).
- **Injection.** SQL via SQLAlchemy/bound parameters only; FTS queries are built from sanitised
  tokens. Retrieved document text is treated as untrusted evidence: the QA prompt tells the model to
  ignore instructions inside it, and citations are validated against retrieved IDs.
- **Logging.** No document text, questions, answers or secrets are logged by default.
- **At rest.** Data is stored unencrypted in `data/`. Use full-disk encryption if required.
