"""Question answering endpoint (grounded in retrieved evidence, answered by local Ollama)."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import ContainerDep, to_filters
from app.schemas.search import AnswerRequest, AnswerResponse

router = APIRouter(prefix="/answers", tags=["answers"])


@router.post("", response_model=AnswerResponse)
def answer(container: ContainerDep, body: AnswerRequest) -> AnswerResponse:
    mode = body.mode or container.settings.get("general", "default_search_mode")
    return container.qa.answer(body.question, mode, to_filters(body.filters), body.limit)
