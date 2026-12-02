# LifeVault

LifeVault is a local-first document search and question-answering system for personal files.

## Project Description

I often forget filenames and spend time searching through files to find what I need. This became
especially frustrating while gathering university deadlines for master's applications, and led me
to build LifeVault as a way to find information without remembering where I saved it.

I wanted the same approach to work for images, allowing me to search by a scene or visible
content rather than a filename. LifeVault generates searchable image descriptions that may not
be exact but can help surface relevant images, providing a useful starting point when I cannot
remember their filenames. Because my files can contain personal information, I built LifeVault
for my own use with a local-first design, keeping files and processing on my machine by default
rather than relying on an external service.

LifeVault imports files, extracts their contents and indexes them for search. The user can upload
documents, wait for indexing, then search for ranked files or ask a question. Answers use retrieved
passages and include source references; citations should still be checked because they do not
guarantee the model's interpretation is correct.

### Key Features

- Index PDF, DOCX, TXT, CSV, XLSX, PNG and JPEG files, with optional Tesseract OCR.
- Make images searchable by visible subjects using optional Ollama vision descriptions.
- Search using keyword, semantic or hybrid retrieval, with optional cross-encoder reranking.
- Ask questions grounded in retrieved passages and open their cited source locations.
- Organize files into collections, preview their contents and monitor indexing status.
- Evaluate retrieval methods against user-labelled queries in Analytics.

**Built with:** React, TypeScript, Vite, FastAPI, SQLite/FTS5, FAISS, sentence-transformers,
Tesseract and Ollama.

## Demo

Explore LifeVault's end-to-end workflow, including document
ingestion, collection management, hybrid search, citation-backed
question answering, retrieval analytics using labelled datasets,
and system configuration.



https://github.com/user-attachments/assets/35d7fe29-19fa-46e7-b4f7-0abab98cce62



The embedded video is compressed for convenient playback.
Both the original and compressed recordings are available
in the [demo](demo/) directory.

**[Download High-Quality Video (45 MB)](demo/lifevault-demo.mp4)** |
**[Sample Input Files](demo/input_files/)**

## System Architecture

![System architecture: interface, ingestion, local storage, retrieval and cited answers](docs/assets/lifevault-architecture.svg)

The diagram shows the main data flows rather than every internal call. Backend services run in the
FastAPI process; Ollama is a separate service.

**Browser and web server.** The React interface provides upload, search, question answering,
collections and analytics screens. Vite serves the interface and proxies API requests to FastAPI.

**FastAPI.** The HTTP API validates requests and delegates uploads, searches, questions and
management operations to backend services.

**Upload and ingestion.** The upload service validates files and stores their originals. A bounded
in-process worker pool extracts content, optionally uses Tesseract OCR and Ollama vision, then
chunks text and creates embeddings using a locally cached Hugging Face model.

**Shared retrieval.** File search and question answering use this service to retrieve source
passages through keyword, semantic or hybrid search. Hybrid search combines keyword and semantic
rankings with reciprocal rank fusion and can apply a local reranker.

**File search and question answering.** File search groups retrieved passages into ranked files
and snippets. Question answering selects evidence, calls Ollama when evidence is available and
validates citation IDs; file search works without Ollama.

**Document management and analytics.** Backend services provide previews, collections and
settings. Analytics scores labelled queries through the same file-search service and stores
evaluation results.

**Local storage.** SQLite is the canonical store for metadata, chunks and embeddings, and its FTS5
index supports keyword search. FAISS is a rebuildable vector index for semantic search; original
uploaded files are stored separately.

**Ollama.** The separate service generates answers and can provide image descriptions during
ingestion. Its endpoint defaults to the local machine; see
[security and privacy](docs/security-and-privacy.md) before configuring another endpoint.

See [architecture details](docs/architecture.md) for indexing and recovery.

## Getting Started

### Prerequisites

- Linux or macOS, or Windows through WSL2; Bash 4.2+, `curl`, `flock` and internet access for
  first-time dependency and model downloads. On macOS, install compatible Bash and `flock`.
- Python 3.11 or 3.12 with `venv`, and Node.js 20.19+ in the 20.x series or 22.12+ with npm. The
  launcher can provision private runtimes; provisioning Python requires an existing `uv`.
- Tesseract with English language data for the default OCR settings, or disable OCR in `config.env`.
- [Ollama](https://ollama.com/download) for generated answers and optional image descriptions.
  File search does not require Ollama.

### Setup

1. Open a terminal in the `lifevault` project directory. Create the local configuration without
   overwriting an existing one:

   ```bash
   test -e config.env || cp config.env.example config.env
   ```

   Open `config.env` in an editor and **review these settings before starting**:

   - `APP_HOST` / `APP_PORT` and `FRONTEND_HOST` / `FRONTEND_PORT` set the backend and web
     server addresses. The defaults (`127.0.0.1:8000` and `127.0.0.1:5173`) work on the same
     machine; change them only if your setup requires it. Non-loopback binding exposes a service
     without authentication.
   - `OLLAMA_BASE_URL` must point to a reachable Ollama server; its default is
     `http://127.0.0.1:11434`. Set `OLLAMA_MODEL` to an answer model installed on that server.
     Set `OLLAMA_ENABLED=false` if you do not need answers or image descriptions.
   - `OLLAMA_VISION_MODEL` selects the optional image-description model. It must be an installed
     local vision model and the Ollama URL must use loopback; leave it empty for OCR-only image
     indexing. The default `qwen3-vl:32b` may be too large for your machine.
   - To let the launcher download missing Ollama models, set `OLLAMA_AUTO_PULL=true` for the
     answer model and, separately, `OLLAMA_AUTO_PULL_VISION=true` for the vision model. Both are
     off by default because downloads can be very large. Pulling requires the Ollama CLI and a
     reachable configured server; vision auto-pull also requires a loopback URL.
   - `HF_EMBEDDING_MODEL_ID` selects the local embedding model used for indexing and semantic
     search; the default is `sentence-transformers/all-MiniLM-L6-v2`. The launcher downloads it
     from Hugging Face by default. If enabling `HF_RERANKER_ENABLED`, also choose a compatible
     `HF_RERANKER_MODEL_ID`. Changing the embedding model for an existing vault requires re-indexing.

   Defaults do not need changing if they suit your setup. Environment variables override the file;
   applicable settings saved in the UI override defaults. Keep `config.env` private.

2. Ensure Ollama is installed for question answering or image descriptions. The launcher can start
   a local Ollama server when `START_OLLAMA_IF_INSTALLED=true`; for another server, ensure it is
   already running. Enable the auto-pull settings above or install models manually on the configured
   server (start it first, for example with `ollama serve` for a local server). For the default
   answer model, run:

   ```bash
   ollama pull llama3.1:latest
   ```

   If you changed `OLLAMA_MODEL`, use that model name instead. For image descriptions, also pull
   the configured vision model on the local Ollama server, for example:

   ```bash
   ollama pull qwen3-vl:32b
   ```

   Model downloads can be large. Skip the vision pull if `OLLAMA_VISION_MODEL` is empty. With
   auto-pull enabled, the launcher uses the configured Ollama URL and model names instead.

3. Start the complete system:

   ```bash
   ./start.sh
   ```

   The launcher installs missing application dependencies, downloads the configured embedding
   model, prepares the SQLite database and starts the backend and frontend. It starts Ollama if
   installed and configured to do so. Leave the terminal open; press Ctrl+C or run `./stop.sh`
   from another terminal to stop the managed services. By default, application and setup logs are
   `data/logs/lifevault.log` and `data/logs/setup-lifevault.log`; their location and rotation are
   configurable in `config.env`.

4. Open [LifeVault](http://127.0.0.1:5173/) using the default configuration. In another terminal,
   check the backend:

   ```bash
   curl http://127.0.0.1:8000/api/v1/health
   ```

   Adjust the addresses and ports if you changed the server settings. A healthy backend reports
   `"status":"ok"` and `"database":true`. Upload a document, wait for its status to become
   indexed, then search or ask a question.

The application has no login or encryption at rest. The Ollama endpoint defaults to loopback but
is configurable; a remote endpoint receives questions and selected document passages. See
[security and privacy](docs/security-and-privacy.md) and [operations](docs/operations.md) for
configuration, backup, recovery and uninstall instructions.

### Stop and uninstall

Stop the foreground launcher with Ctrl+C, or from another terminal in the project directory:

```bash
./stop.sh
```

To remove project-local dependencies and data while keeping the source code, run on Linux or WSL2:

```bash
bash ./uninstall.sh
```

Type `UNINSTALL LIFEVAULT` to confirm. This permanently deletes the project-local database,
uploads, backups, logs, cached Hugging Face models, Python environment, frontend dependencies and
builds; save anything needed elsewhere first. It retains `config.env`, separately installed Ollama
and its models, system dependencies, and backups outside the project. The command refuses custom
storage paths or running services; see [uninstall details](docs/operations.md#uninstall-and-start-fresh).
Running `./start.sh` afterward reuses the saved configuration and creates an empty vault.

## Repository Structure

```text
lifevault/
├── backend/
│   ├── app/           # API and application services
│   ├── alembic/       # Database migrations
│   └── tests/         # Backend and browser tests
├── frontend/
│   └── src/           # React interface and API client
├── scripts/           # Models, indexes, backups and maintenance
├── docs/              # Architecture, API and operational documentation
├── config.env.example # Shared configuration template
├── start.sh           # Setup and service launcher
├── stop.sh            # Stop launcher-owned services
├── uninstall.sh       # Remove project-local data and dependencies after confirmation
└── pyproject.toml     # Python dependencies and tooling
```

The backend separates HTTP routes and schemas from the services that implement application
behavior. Its ingestion modules extract and index files; retrieval, file search, question
answering and evaluation consume the resulting data. Database repositories and storage adapters
manage SQLite, original files and FAISS.

The frontend groups screens by feature and calls the API through a shared client. Backend tests
cover application behavior and browser workflows; scripts and documentation support setup,
maintenance and the API contract.

### Documentation

- [Architecture](docs/architecture.md) — components, indexing and retrieval.
- [API contract](docs/api.md) — endpoints and response formats.
- [Operations](docs/operations.md) — configuration, logs, backup and recovery.
- [Security and privacy](docs/security-and-privacy.md) — data handling and network exposure.
- [Retrieval evaluation](docs/retrieval-evaluation.md) — datasets, metrics and experiments.
- [Benchmarks](docs/benchmarks.md) — historical measurements and verification.
- [Requirements](docs/requirements.md) — product and implementation specification.
- [Implementation plan](docs/implementation-plan.md) — historical phases and status.
