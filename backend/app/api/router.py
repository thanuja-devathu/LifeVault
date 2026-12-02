"""Assembles the versioned API router."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    answers,
    collections,
    dashboard,
    documents,
    evaluations,
    health,
    jobs,
    search,
    settings,
)


def build_api_router(prefix: str) -> APIRouter:
    router = APIRouter(prefix=prefix)
    for module in (
        health,
        dashboard,
        documents,
        jobs,
        search,
        answers,
        collections,
        analytics,
        evaluations,
        settings,
    ):
        router.include_router(module.router)
    return router
