"""SQLAlchemy ORM models; importing this package registers every table on ``Base.metadata``."""

from app.database.models.collection import Collection, document_collections
from app.database.models.document import Document, DocumentChunk, DocumentSection
from app.database.models.evaluation import (
    EvaluationDataset,
    EvaluationQuery,
    EvaluationRelevance,
    EvaluationResult,
    EvaluationRun,
)
from app.database.models.job import IngestionJob
from app.database.models.system import AppSetting, IndexMetadata, Metadata, SearchHistory

__all__ = [
    "AppSetting",
    "Collection",
    "Document",
    "DocumentChunk",
    "DocumentSection",
    "EvaluationDataset",
    "EvaluationQuery",
    "EvaluationRelevance",
    "EvaluationResult",
    "EvaluationRun",
    "IndexMetadata",
    "IngestionJob",
    "Metadata",
    "SearchHistory",
    "document_collections",
]
