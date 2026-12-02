"""Check (and optionally repair) index consistency, or rebuild FAISS from SQLite embeddings.

Usage (stop the app first; this opens the same SQLite/FAISS files):
    python scripts/rebuild_index.py --check
    python scripts/rebuild_index.py --repair
    python scripts/rebuild_index.py --rebuild-faiss   # drop FAISS and re-create it from SQLite
"""

from __future__ import annotations

import json
import sys

from app.core.logging import configure_script
from app.database.migrate import run_migrations
from app.database.session import create_db_engine, create_session_factory
from app.services.index_service import IndexService
from app.storage.vector_store import VectorStore


def main(argv: list[str]) -> int:
    settings, log = configure_script("index")
    settings.ensure_directories()
    run_migrations(settings.database_url)
    sessions = create_session_factory(create_db_engine(settings.database_url))
    store = VectorStore(settings.faiss_dir, settings.faiss_index_type)
    index = IndexService(sessions, store)
    store.load()
    if "--rebuild-faiss" in argv:
        store.delete_files()
        log.info("Dropped the FAISS index; rebuilding it from the SQLite embeddings")
        report = index.check(repair=True)
    else:
        report = index.check(repair="--repair" in argv)
    sys.stdout.write(json.dumps(report.as_dict(), indent=2) + "\n")
    return 0 if report.consistent or report.repaired else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
