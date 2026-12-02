"""Per-request correlation ID propagated to logs via a context variable."""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def new_request_id() -> str:
    """Return a short random identifier (12 hex characters) for correlating one request's logs."""
    return uuid.uuid4().hex[:12]


class RequestIdFilter(logging.Filter):
    """Tag every log record with the current request ID; outside a request the tag is empty."""

    def filter(self, record: logging.LogRecord) -> bool:
        request_id = request_id_var.get()
        record.request_id = request_id
        record.request_tag = "" if request_id == "-" else f" [{request_id}]"
        return True
