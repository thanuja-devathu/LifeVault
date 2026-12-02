"""Dependency container: constructs and wires every service once per application."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.database.session import create_db_engine, create_session_factory
from app.evaluation.dataset import DatasetService
from app.evaluation.runner import EvaluationRunner
from app.file_search.service import FileSearchService
from app.ingestion.embeddings.hf_embedder import EmbedderProvider
from app.ingestion.orchestrator import IngestionOrchestrator
from app.question_answering.ollama_client import OllamaClient
from app.question_answering.service import QuestionAnsweringService
from app.retrieval.keyword.fts_retriever import KeywordRetriever
from app.retrieval.reranking.cross_encoder import RerankerProvider
from app.retrieval.resolver import ChunkResolver
from app.retrieval.semantic.faiss_retriever import SemanticRetriever
from app.retrieval.service import RetrievalService
from app.services.collection_service import CollectionService
from app.services.dashboard_service import DashboardService
from app.services.document_service import DocumentService
from app.services.health_service import HealthService
from app.services.index_service import IndexService
from app.services.job_service import JobService
from app.services.preview_service import PreviewService
from app.services.search_history_service import SearchHistoryService
from app.services.settings_service import SettingsService
from app.services.storage_usage import StorageUsage
from app.services.system_info_service import SystemInfoService
from app.services.upload_service import UploadService
from app.storage.file_store import FileStore
from app.storage.vector_store import VectorStore


@dataclass
class Container:
    """Everything the API layer needs. Route handlers only call these services."""

    env: Settings
    engine: Engine
    sessions: sessionmaker[Session]
    files: FileStore
    vectors: VectorStore
    index: IndexService
    settings: SettingsService
    embedders: EmbedderProvider
    rerankers: RerankerProvider
    orchestrator: IngestionOrchestrator
    documents: DocumentService
    uploads: UploadService
    jobs: JobService
    retrieval: RetrievalService
    file_search: FileSearchService
    search_history: SearchHistoryService
    ollama: OllamaClient
    qa: QuestionAnsweringService
    collections: CollectionService
    previews: PreviewService
    datasets: DatasetService
    evaluation: EvaluationRunner
    dashboard: DashboardService
    health: HealthService
    system_info: SystemInfoService

    def shutdown(self) -> None:
        self.orchestrator.shutdown()
        self.index.flush()
        self.engine.dispose()


def build_container(env: Settings) -> Container:
    engine = create_db_engine(env.database_url)
    sessions = create_session_factory(engine)
    files = FileStore(env.upload_dir, env.temp_dir)
    vectors = VectorStore(env.faiss_dir, env.faiss_index_type)
    index = IndexService(sessions, vectors)
    settings = SettingsService(env, sessions)
    embedders = EmbedderProvider(env.hf_embedding_revision, env.torch_num_threads)
    rerankers = RerankerProvider(env.torch_num_threads)
    orchestrator = IngestionOrchestrator(env, sessions, files, index, embedders, settings)
    documents = DocumentService(sessions, files, index, orchestrator, settings)
    retrieval = RetrievalService(
        env,
        KeywordRetriever(sessions),
        SemanticRetriever(sessions, index, embedders, settings, env.semantic_min_score),
        rerankers,
        ChunkResolver(sessions),
        index,
        settings,
    )
    file_search = FileSearchService(env, sessions, retrieval)
    ollama = OllamaClient(
        env.ollama_base_url,
        env.ollama_model,
        env.ollama_request_timeout_seconds,
        env.ollama_context_window,
        env.ollama_enabled,
    )
    datasets = DatasetService(sessions)
    usage = StorageUsage(env, files, settings)
    return Container(
        env=env,
        engine=engine,
        sessions=sessions,
        files=files,
        vectors=vectors,
        index=index,
        settings=settings,
        embedders=embedders,
        rerankers=rerankers,
        orchestrator=orchestrator,
        documents=documents,
        uploads=UploadService(env, sessions, files, orchestrator, documents, settings),
        jobs=JobService(sessions),
        retrieval=retrieval,
        file_search=file_search,
        search_history=SearchHistoryService(sessions, settings),
        ollama=ollama,
        qa=QuestionAnsweringService(env, retrieval, ollama),
        collections=CollectionService(sessions),
        previews=PreviewService(env, sessions, files),
        datasets=datasets,
        evaluation=EvaluationRunner(env, sessions, file_search, datasets, index, settings),
        dashboard=DashboardService(sessions, index, usage),
        health=HealthService(sessions, index, settings, ollama),
        system_info=SystemInfoService(env, settings, usage),
    )
