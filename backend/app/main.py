"""FastAPI application factory and lifespan (startup checks, recovery, shutdown)."""

from __future__ import annotations

import os
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import build_api_router
from app.core.config import Settings, get_settings
from app.core.dependencies import Container, build_container
from app.core.errors import AppError, register_exception_handlers
from app.core.logging import configure_logging_from_settings, get_logger
from app.core.middleware import RequestContextMiddleware
from app.database.migrate import prepare_database

log = get_logger("app")


def _warm_models(container: Container) -> None:
    """Load the embedding model in the background so the first search is fast."""
    try:
        container.embedders.preload(container.settings.embedding_model_id)
    except (AppError, OSError, RuntimeError):
        # Best effort: a search request reports a typed SEARCH_NOT_READY error if it matters.
        log.warning("Embedding model warm-up skipped", exc_info=True)


def _log_startup(env: Settings) -> None:
    log.info(
        "Starting %s %s pid=%d api=%s:%d env=%s",
        env.app_name,
        env.app_version,
        os.getpid(),
        env.app_host,
        env.app_port,
        env.app_env,
    )
    if not env.is_loopback:
        log.warning("Bound to a non-loopback address; the API is reachable from your network")


def _start_services(env: Settings, app: FastAPI) -> Container:
    """Prepare storage, database and indexes; every step that fails names itself in the log."""
    env.ensure_directories()
    prepare_database(env)
    container = build_container(env)
    app.state.container = container
    container.vectors.load()
    report = container.index.check(repair=True)
    log.info("Index consistency: %s", report.as_dict())
    container.orchestrator.recover()
    threading.Thread(target=_warm_models, args=(container,), daemon=True, name="warmup").start()
    return container


def _make_lifespan(env: Settings) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logging_from_settings(env)
        _log_startup(env)
        try:
            container = _start_services(env, app)
        except Exception:
            log.critical(
                "Startup failed; the API cannot serve requests (data_dir=%s)",
                env.data_dir,
                exc_info=True,
            )
            raise
        try:
            yield
        finally:
            log.info("Shutting down")
            container.shutdown()

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    env = settings or get_settings()
    app = FastAPI(
        title=env.app_name,
        version=env.app_version,
        description="Local-first document search and question answering.",
        lifespan=_make_lifespan(env),
        docs_url="/docs",
        openapi_url="/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=env.cors_origin_list,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "Content-Disposition"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(build_api_router(env.api_prefix))
    return app
