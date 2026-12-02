"""HTTP middleware: request IDs, request logging and security headers."""

from __future__ import annotations

import time

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.core.logging import get_logger
from app.core.request_context import new_request_id, request_id_var

log = get_logger("http")

MAX_REQUEST_ID_LENGTH = 64


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Assigns an ``X-Request-ID`` and logs one line per request.

    Only the method, path and status are logged: query strings and bodies can contain user text.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("X-Request-ID") or new_request_id()
        token = request_id_var.set(request_id[:MAX_REQUEST_ID_LENGTH])
        started = time.perf_counter()
        status: int | str = "ERR"
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            elapsed_ms = (time.perf_counter() - started) * 1000
            log.info("%s %s -> %s %.0fms", request.method, request.url.path, status, elapsed_ms)
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
