"""Typed application errors and the consistent JSON error envelope."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger
from app.core.request_context import request_id_var

log = get_logger("errors")


class AppError(Exception):
    """Base for expected failures; rendered as ``status_code`` with a JSON error envelope.

    ``code`` is the stable machine-readable identifier (overridable per instance) and ``details``
    optional structured context. Subclasses set the HTTP status and default code.
    """

    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(self, message: str, *, details: Any = None, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
        if code:
            self.code = code


class NotFoundError(AppError):
    """HTTP 404: the requested document, collection, job, dataset or run does not exist."""

    status_code = 404
    code = "NOT_FOUND"


class ConflictError(AppError):
    """HTTP 409: the change clashes with existing state, e.g. a duplicate collection name."""

    status_code = 409
    code = "CONFLICT"


class ValidationFailed(AppError):
    """HTTP 422: the input is well-formed but rejected by a business rule (not a schema error)."""

    status_code = 422
    code = "VALIDATION_ERROR"


class UnsupportedFileType(AppError):
    """HTTP 415: the extension is not allowed, the content contradicts it, or it can't be previewed."""

    status_code = 415
    code = "UNSUPPORTED_FILE_TYPE"


class FileTooLarge(AppError):
    """HTTP 413: an upload exceeds the configured maximum size."""

    status_code = 413
    code = "FILE_TOO_LARGE"


class SearchNotReady(AppError):
    """HTTP 503: semantic search or reranking is unavailable.

    Raised when the model isn't cached locally or the index was built with a different model.
    """

    status_code = 503
    code = "SEARCH_NOT_READY"


class LLMUnavailable(AppError):
    """HTTP 503: Ollama is disabled, unreachable, or returned an error or malformed reply."""

    status_code = 503
    code = "LLM_UNAVAILABLE"


class LLMModelMissing(AppError):
    """HTTP 503: Ollama is running but the configured model has not been pulled."""

    status_code = 503
    code = "LLM_MODEL_MISSING"


class LLMTimeout(AppError):
    """HTTP 504: Ollama did not answer within the configured timeout."""

    status_code = 504
    code = "LLM_TIMEOUT"


def _envelope(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "request_id": request_id_var.get(),
            "details": details,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content=_envelope(exc.code, exc.message, exc.details)
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {
                "loc": list(problem.get("loc", [])),
                "msg": problem.get("msg"),
                "type": problem.get("type"),
            }
            for problem in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=_envelope("VALIDATION_ERROR", "Request validation failed", details),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(status_code=exc.status_code, content=_envelope(code, str(exc.detail)))

    @app.exception_handler(OSError)
    async def _file_operation_failed(request: Request, exc: OSError) -> JSONResponse:
        log.error(
            "File operation failed while handling %s %s: %s",
            request.method,
            request.url.path,
            exc,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content=_envelope(
                "STORAGE_ERROR",
                "A file operation failed on the server. Check free disk space and file permissions.",
            ),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Process boundary: log with traceback and return a typed, non-leaky response.
        log.error(
            "Unhandled %s while handling %s %s",
            type(exc).__name__,
            request.method,
            request.url.path,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500, content=_envelope("INTERNAL_ERROR", "An unexpected error occurred")
        )
