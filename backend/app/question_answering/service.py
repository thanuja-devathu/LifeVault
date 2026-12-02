"""Question answering: shared retrieval -> evidence pack -> local Ollama -> validated citations."""

from __future__ import annotations

import time

from app.core.config import Settings
from app.core.logging import get_logger
from app.question_answering.answer_parser import INSUFFICIENT_TEXT, ParsedAnswer, parse_model_output
from app.question_answering.context_builder import EvidenceItem, format_evidence, select_evidence
from app.question_answering.ollama_client import OllamaClient
from app.question_answering.prompts import CITATION_REMINDER, SYSTEM_PROMPT, build_user_prompt
from app.retrieval.filters import SearchFilters
from app.retrieval.results import RetrievalResult
from app.retrieval.service import RetrievalService
from app.retrieval.types import SearchMode
from app.schemas.common import locator_model
from app.schemas.search import AnswerResponse, AnswerRetrieval, CitationOut

log = get_logger("qa")

EXCERPT_CHARS = 700
CANDIDATE_POOL_MULTIPLIER = 3


class QuestionAnsweringService:
    """Answers questions from retrieved evidence using the local LLM.

    The model is skipped when no evidence is found. Citations in the reply are validated, so an
    answer can only reference passages that were actually retrieved.
    """

    def __init__(self, env: Settings, retrieval: RetrievalService, ollama: OllamaClient) -> None:
        self._env = env
        self._retrieval = retrieval
        self._ollama = ollama

    def answer(
        self, question: str, mode: SearchMode, filters: SearchFilters, limit: int | None
    ) -> AnswerResponse:
        top_k = limit or self._env.qa_top_k
        started = time.perf_counter()
        result = self._retrieval.retrieve(
            question, mode, filters, pool_size=top_k * CANDIDATE_POOL_MULTIPLIER
        )
        retrieval = self._retrieval_summary(result, (time.perf_counter() - started) * 1000)

        evidence = select_evidence(result.chunks, top_k, self._env.qa_max_context_tokens)
        if not evidence:
            # Nothing to ground an answer in, so the model is not called at all.
            return AnswerResponse(
                answer=INSUFFICIENT_TEXT,
                status="insufficient_evidence",
                citations=[],
                model=self._ollama.model,
                retrieval=retrieval,
                generation_latency_ms=0.0,
                warnings=[*result.warnings, "No matching passages were found in your files."],
            )

        generation_started = time.perf_counter()
        parsed = self._generate(question, evidence)
        generation_ms = (time.perf_counter() - generation_started) * 1000

        log.info(
            "QA done: status=%s evidence=%d cited=%d retrieval_ms=%.0f generation_ms=%.0f model=%s",
            parsed.status,
            len(evidence),
            len(parsed.cited_ids),
            retrieval.latency_ms,
            generation_ms,
            self._ollama.model,
        )
        return AnswerResponse(
            answer=parsed.answer,
            status=parsed.status,
            citations=[
                self._citation(evidence_item, evidence_item.citation_id in parsed.cited_ids)
                for evidence_item in evidence
            ],
            model=self._ollama.model,
            retrieval=retrieval,
            generation_latency_ms=round(generation_ms, 2),
            warnings=[*result.warnings, *parsed.warnings],
        )

    def _generate(self, question: str, evidence: list[EvidenceItem]) -> ParsedAnswer:
        """Ask the model; retry once if it forgot citations, and never return an uncited answer."""
        prompt = build_user_prompt(question, format_evidence(evidence))
        valid_ids = {evidence_item.citation_id for evidence_item in evidence}
        parsed = parse_model_output(self._ollama.chat(SYSTEM_PROMPT, prompt), valid_ids)
        if parsed.status == "answered" and not parsed.cited_ids:
            parsed = parse_model_output(
                self._ollama.chat(SYSTEM_PROMPT, prompt + CITATION_REMINDER), valid_ids
            )
        if parsed.status == "answered" and not parsed.cited_ids:
            return ParsedAnswer(
                INSUFFICIENT_TEXT,
                "insufficient_evidence",
                warnings=["The model's reply cited no source, so it was not used."],
            )
        return parsed

    @staticmethod
    def _retrieval_summary(result: RetrievalResult, latency_ms: float) -> AnswerRetrieval:
        return AnswerRetrieval(
            mode=result.mode_used,
            latency_ms=round(latency_ms, 2),
            candidate_count=result.candidate_count,
            index_version=result.index_version,
        )

    @staticmethod
    def _citation(evidence_item: EvidenceItem, cited: bool) -> CitationOut:
        chunk = evidence_item.chunk
        excerpt = (
            chunk.text if len(chunk.text) <= EXCERPT_CHARS else chunk.text[:EXCERPT_CHARS] + "…"
        )
        return CitationOut(
            citation_id=evidence_item.citation_id,
            document_id=chunk.document_id,
            filename=chunk.filename,
            source=locator_model(chunk.locator),
            chunk_id=chunk.chunk_id,
            excerpt=excerpt,
            cited=cited,
        )
