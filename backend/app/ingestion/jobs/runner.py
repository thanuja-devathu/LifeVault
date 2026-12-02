"""Bounded in-process worker pool for ingestion jobs.

Jobs are persisted in SQLite; if the process exits, queued/running jobs are re-queued on startup
(see ``IngestionOrchestrator.recover``). Jobs stop when the app stops.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor

from app.core.logging import get_logger

log = get_logger("jobs")


class JobRunner:
    """Runs ``handler(job_id)`` on a fixed pool of worker threads.

    A job ID already pending is ignored, so enqueueing is idempotent. Handler exceptions are logged
    and never stop the pool; after ``shutdown`` nothing new is accepted.
    """

    def __init__(self, workers: int, handler: Callable[[str], None]) -> None:
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ingest")
        self._handler = handler
        self._lock = threading.Lock()
        self._pending: set[str] = set()
        self._stopped = False

    def enqueue(self, job_id: str) -> None:
        with self._lock:
            if self._stopped or job_id in self._pending:
                return
            self._pending.add(job_id)
        future = self._pool.submit(self._run, job_id)
        future.add_done_callback(self._log_failure)

    def _run(self, job_id: str) -> None:
        try:
            self._handler(job_id)
        finally:
            with self._lock:
                self._pending.discard(job_id)

    @staticmethod
    def _log_failure(future: Future[None]) -> None:
        exc = future.exception()
        if exc is not None:
            log.error("Job handler crashed: %s", type(exc).__name__, exc_info=exc)

    def shutdown(self) -> None:
        with self._lock:
            self._stopped = True
        self._pool.shutdown(wait=False, cancel_futures=True)
