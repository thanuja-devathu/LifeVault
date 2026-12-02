"""Unified logging: one ISO-8601 line format, streamed to the console and a size-rotated file.

Every line reads ``<ISO-8601 timestamp> <LEVEL> <component>[ [request id]]: <message>`` with the
levels DEBUG, INFO, WARN, ERROR and FATAL. Handlers sit on the root logger so application, server
and library messages (and uncaught exceptions) all land in the same two places. Shell scripts
use a separate setup log in the same format.
"""

from __future__ import annotations

import logging
import sys
import threading
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

from app.core.config import ConfigurationError, Settings, get_settings
from app.core.request_context import RequestIdFilter

APPLICATION_LOGGER_NAME = "lifevault"
LOG_FORMAT = "%(asctime)s %(levelname)-5s %(name)s%(request_tag)s: %(message)s"
NOISY_LIBRARIES = ("sqlalchemy.engine", "httpx", "httpcore", "urllib3", "PIL", "filelock", "faiss")
SERVER_LOGGERS = ("uvicorn", "uvicorn.error", "uvicorn.access")

logging.addLevelName(logging.WARNING, "WARN")
logging.addLevelName(logging.CRITICAL, "FATAL")


class IsoFormatter(logging.Formatter):
    """Timestamps in local-time ISO-8601 with milliseconds and the UTC offset."""

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        return (
            datetime.fromtimestamp(record.created).astimezone().isoformat(timespec="milliseconds")
        )


class SizeRotatingFileHandler(RotatingFileHandler):
    """Keep the active log bounded even when no backups are retained."""

    def doRollover(self) -> None:
        if self.backupCount:
            super().doRollover()
            return
        if self.stream:
            self.stream.close()
            self.stream = None
        with open(self.baseFilename, "w", encoding=self.encoding, errors=self.errors):
            pass
        if not self.delay:
            self.stream = self._open()


def _log_uncaught_exception(
    error_type: type[BaseException], error: BaseException, traceback: TracebackType | None
) -> None:
    if issubclass(error_type, KeyboardInterrupt):
        return
    get_logger("process").critical(
        "Uncaught exception; the process cannot continue", exc_info=(error_type, error, traceback)
    )


def _log_uncaught_thread_exception(arguments: threading.ExceptHookArgs) -> None:
    if arguments.exc_type is SystemExit or arguments.exc_value is None:
        return
    thread_name = arguments.thread.name if arguments.thread else "unknown"
    get_logger("process").error(
        "Uncaught exception in thread '%s'",
        thread_name,
        exc_info=(arguments.exc_type, arguments.exc_value, arguments.exc_traceback),
    )


def configure_logging(
    *, level: str, log_path: Path, max_bytes: int, backup_files: int
) -> logging.Logger:
    """Send all logging to stderr and a rotated file. Safe to call repeatedly."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    root.setLevel(level)

    formatter = IsoFormatter(LOG_FORMAT)
    request_filter = RequestIdFilter()
    console = logging.StreamHandler(sys.stderr)
    # Rotation happens only when the active file reaches max_bytes; it is never truncated on start.
    file_handler = SizeRotatingFileHandler(
        log_path, maxBytes=max_bytes, backupCount=backup_files, encoding="utf-8"
    )
    for handler in (console, file_handler):
        handler.setFormatter(formatter)
        handler.addFilter(request_filter)
        root.addHandler(handler)

    for name in NOISY_LIBRARIES:
        logging.getLogger(name).setLevel(logging.WARNING)
    for name in SERVER_LOGGERS:
        server_logger = logging.getLogger(name)
        server_logger.handlers.clear()
        server_logger.propagate = True
    logging.captureWarnings(True)
    sys.excepthook = _log_uncaught_exception
    threading.excepthook = _log_uncaught_thread_exception
    return get_logger("logging")


def configure_logging_from_settings(settings: Settings) -> logging.Logger:
    """Configure logging exactly as the configuration file specifies."""
    return configure_logging(
        level=settings.log_level,
        log_path=settings.log_path,
        max_bytes=settings.log_max_bytes,
        backup_files=settings.log_max_backup_files,
    )


def configure_script(name: str) -> tuple[Settings, logging.Logger]:
    """For command-line scripts: load config.env, configure logging, return (settings, logger)."""
    try:
        settings = get_settings()
    except ConfigurationError as error:
        sys.stderr.write(f"{error}\n")
        raise SystemExit(1) from error
    configure_logging_from_settings(settings)
    return settings, get_logger(name)


def get_logger(name: str) -> logging.Logger:
    """Return the application logger for a component, e.g. ``lifevault.ingestion``."""
    return logging.getLogger(f"{APPLICATION_LOGGER_NAME}.{name}")
