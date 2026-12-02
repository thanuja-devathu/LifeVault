# Operations

The [architecture diagram](architecture.md) shows the process and storage boundaries described
below. Vite and FastAPI run as separate processes; ingestion workers run inside the FastAPI
process. Ollama is a separate service and is not required for file search.

## Start / stop

`./start.sh` runs in the foreground and logs every step; `./stop.sh` (or Ctrl+C) stops it. PID files
live in `data/run/`; only processes started by the launcher are stopped. If a port is busy the
launcher reports it and exits (it never picks another port or kills other processes). All settings
come from `config.env`; `start.sh` validates it first and stops on the first bad value.
If the launcher is gone and a recorded service PID is still active, `stop.sh` does not signal an
unverified process. Inspect that PID before stopping it manually.
On systems without `/proc`, `stop.sh` verifies an absolute launcher path; if it cannot verify a
relative invocation, stop the foreground launcher with Ctrl+C instead.

For a readable LAN address, add `<server LAN IP> lifevault.test` to the hosts file on the
computer running your browser. The frontend accepts `lifevault.test`; open
`http://lifevault.test:<FRONTEND_PORT>/` using the configured frontend port.

## Reset the active vault

Stop LifeVault with `./stop.sh`, then run `./start.sh --reset` in a terminal and type
`RESET LIFEVAULT` to confirm. This permanently deletes the active database (including saved
settings, collections, history, datasets, and runs), uploads, search index, and temporary files.
It keeps backups and previous restore copies, downloaded models, logs, and `config.env`.
The command refuses nonstandard storage layouts and leaves LifeVault stopped. Run `./start.sh`
again to create a fresh database and start the app. Export a backup first if you may need the data.

The sidebar storage meter and the Home page's Storage Used card both link to Settings → Storage.

## Uninstall and start fresh

Stop LifeVault with `./stop.sh`, then run `bash ./uninstall.sh` and type
`UNINSTALL LIFEVAULT` to confirm. This permanently deletes the project-local database, uploads,
backups, logs, downloaded models, virtual environment, frontend dependencies, build output and
known Python caches. `config.env`, source code, documentation, Git history, backups outside the
project, and the separately installed Ollama and its models are kept. Save any files or backups
you need elsewhere first. The command refuses custom storage paths, active processes, occupied
ports, symlinks and mounted filesystems; it requires Linux. If `config.env` is missing, restore the
original before uninstalling so the command can check the configured paths and ports.

To start fresh, run `./start.sh`. It reuses `config.env`, installs missing dependencies and models,
and creates a new empty database. This needs the documented prerequisites and may need internet
access. If no configuration exists, startup creates one from `config.env.example`; review its
settings before relying on them.

## Logs

`LOG_DIR/LOG_FILE` (default `data/logs/lifevault.log`) and the terminal receive application lines:
`<ISO-8601 timestamp> <LEVEL> <component>: <message>` (levels DEBUG, INFO, WARN, ERROR, FATAL; API
lines add a request ID, also returned as the `X-Request-ID` header). The file rotates at
`LOG_MAX_FILE_SIZE` keeping `LOG_MAX_BACKUP_FILES` files (`lifevault.log.1`…). The launcher and
other shell scripts write to a separate `LOG_DIR/setup-LOG_FILE`, using the same settings and
`flock` to serialize writes and rotation. Separating the files prevents the launcher and API from
rotating the same file concurrently. Server and library messages and uncaught exceptions use the
application handlers. Logged: lifecycle, dependency state, ingestion stage timings, search/QA
latencies and errors, with the operation and identifiers involved. Not logged: document text,
queries, answers.

## Database & migrations

Alembic (`backend/alembic`). With `DATABASE_AUTO_MIGRATE=true` migrations run on every start, in
`start.sh` (`python -m app.database.migrate`) and again when the API boots; with `false` the schema
is only verified and an outdated one stops the start. SQLite needs FTS5, which is checked first.
SQLite uses WAL, foreign keys and a 30 s busy timeout. Run a single Uvicorn worker.

## Index consistency & recovery

- Automatic check/repair at startup.
- Manual: `.venv/bin/python scripts/rebuild_index.py --check | --repair | --rebuild-faiss`
  (stop the app first).
- Interrupted ingestion jobs are re-queued on startup.
- Changed embedding model: Settings → Indexing → "Save & re-index all" (or `POST /index/rebuild`).
- FAISS writes are debounced (≤ every 2 s and on clean shutdown); after a crash or a restore the
  startup repair re-adds any missing vectors from the embeddings stored in SQLite.

## Backup / restore

In **Settings → Storage**, click **Save backup ZIP**. Supported browsers open a save dialog;
others use their normal download settings; enable the browser's "Ask where to save" option
to choose a destination. The unencrypted ZIP contains a SQLite snapshot and
the original uploads. Models, logs, launcher configuration, and the derived FAISS files are not
included. Stop LifeVault, then run `./start.sh --restore` to enter the ZIP path and confirm,
or run `./start.sh --restore "/path/to/backup.zip"` to select it directly. The ZIP must be on
the machine running LifeVault; copy it there first if the browser saved it on another machine.
The launcher validates the ZIP, keeps the previous vault, and starts LifeVault with the restored
data. Paths displayed under Storage start at `Scalable_Systems/` when inside that folder;
this is a display change only.

`scripts/backup.sh [dest]` copies the database (SQLite backup API), `uploads/` and `index/` to a
new or empty directory; it refuses to overwrite an existing backup.
If a copy fails, the command exits nonzero and the partial backup must not be used.
`scripts/restore.sh <backup-dir>` (app stopped) moves current data aside before restoring, then run
`scripts/rebuild_index.py --repair`. Data is **not encrypted at rest**; use disk encryption.

## Models

By default, `start.sh` downloads configured Hugging Face models when they are not cached;
`BOOTSTRAP_DOWNLOAD_HF_MODELS=false` disables this step. `.venv/bin/python
scripts/download_models.py [model-id …]` downloads others into `HF_HOME` (needs internet).
If Hugging Face is unreachable and the embedding model is not cached, the download fails and
indexing cannot use that model; restore connectivity and retry startup. A failed indexing job
reports `SEARCH_NOT_READY` when its embedding model is unavailable or cannot load. Check the
model in Settings → Indexing, download that model, then retry indexing.
For Ollama, `OLLAMA_AUTO_PULL=true` opts into pulling the configured `OLLAMA_MODEL` when missing.
`OLLAMA_AUTO_PULL_VISION=true` separately opts into pulling `OLLAMA_VISION_MODEL`; it is skipped
when the model name is empty or the configured endpoint is not loopback. Both default to false,
and downloads can be large. The Ollama CLI must be installed and the configured server reachable;
the launcher targets `OLLAMA_BASE_URL` for checks and pulls. When `--setup-only` is used with a
stopped local Ollama server, it does not start the server or pull its models. An enabled pull
that fails stops the launcher; an unavailable Ollama server leaves file search available.
Reranker: set `HF_RERANKER_ENABLED=true` (or Settings → Indexing) and download its model.
Multilingual (Telugu/English): try `intfloat/multilingual-e5-small` (prefixes `query: `/`passage: `
are applied automatically) and benchmark it in Analytics before relying on it.

## Performance notes

Embedding runs on CPU (`TORCH_NUM_THREADS`, default 8). `INGESTION_WORKERS=1` keeps memory low.
FAISS `IndexFlatIP` is exact and comfortable to a few hundred thousand chunks; measure before
switching to approximate indexes.
