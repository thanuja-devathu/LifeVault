"""Database provisioning: SQLite capability check and idempotent Alembic migrations.

``python -m app.database.migrate`` is what start.sh runs; the API calls ``prepare_database`` on
every start. Running either repeatedly never changes or removes existing data.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from alembic import command
from app.core.config import Settings
from app.core.logging import configure_script, get_logger
from app.database.session import create_db_engine, ensure_fts

log = get_logger("database")
BACKEND_DIR = Path(__file__).resolve().parents[2]


class DatabaseNotReady(RuntimeError):
    """The database cannot be used: missing SQLite capability or an outdated schema."""


def _alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def check_sqlite_capabilities() -> None:
    """Fail clearly when this Python's SQLite lacks FTS5, which keyword search requires."""
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE VIRTUAL TABLE capability_check USING fts5(content)")
    except sqlite3.OperationalError as error:
        raise DatabaseNotReady(
            f"SQLite {sqlite3.sqlite_version} was built without FTS5 ({error}). "
            "Install a Python build whose SQLite includes FTS5."
        ) from error
    finally:
        connection.close()


def schema_is_current(database_url: str) -> bool:
    """True when the database is already at the newest Alembic revision."""
    newest = ScriptDirectory.from_config(_alembic_config(database_url)).get_current_head()
    engine = create_db_engine(database_url)
    try:
        with engine.connect() as connection:
            return MigrationContext.configure(connection).get_current_revision() == newest
    finally:
        engine.dispose()


def run_migrations(database_url: str) -> None:
    """Create the database file and tables if missing and apply any pending migrations."""
    command.upgrade(_alembic_config(database_url), "head")
    engine = create_db_engine(database_url)
    try:
        ensure_fts(engine)
    finally:
        engine.dispose()


def prepare_database(settings: Settings) -> None:
    """Migrate automatically, or only verify the schema when DATABASE_AUTO_MIGRATE is false."""
    check_sqlite_capabilities()
    if settings.database_auto_migrate:
        log.info("Applying database migrations")
        run_migrations(settings.database_url)
        return
    if not schema_is_current(settings.database_url):
        raise DatabaseNotReady(
            "The database schema is out of date and DATABASE_AUTO_MIGRATE=false. "
            "Set it to true in config.env, or run: python -m app.database.migrate"
        )


def main() -> int:
    settings, _ = configure_script("database")
    try:
        prepare_database(settings)
    except Exception:
        log.critical("Database setup failed", exc_info=True)
        return 1
    log.info("Database is ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
