"""Recent search queries (kept only when the user's "keep search history" setting is on)."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.database.models import SearchHistory
from app.schemas.search import HistoryItem
from app.services.settings_service import SettingsService

MAX_QUERY_LENGTH = 500
HISTORY_SCAN_LIMIT = 200


class SearchHistoryService:
    """Stores and lists recent search queries; remembering and listing are no-ops when disabled."""

    def __init__(self, session_factory: sessionmaker[Session], settings: SettingsService) -> None:
        self._sessions = session_factory
        self._settings = settings

    @property
    def enabled(self) -> bool:
        return bool(self._settings.get("general", "keep_search_history"))

    def remember(self, query: str) -> None:
        """Store a query unless history is disabled or it repeats the previous query."""
        if not self.enabled:
            return
        query = query.strip()[:MAX_QUERY_LENGTH]
        with self._sessions() as session:
            latest = session.scalar(
                select(SearchHistory).order_by(SearchHistory.id.desc()).limit(1)
            )
            if latest is None or latest.query != query:
                session.add(SearchHistory(query=query))
                session.commit()

    def recent(self, limit: int) -> list[HistoryItem]:
        """Most recent distinct queries, newest first."""
        if not self.enabled:
            return []
        with self._sessions() as session:
            rows = session.scalars(
                select(SearchHistory).order_by(SearchHistory.id.desc()).limit(HISTORY_SCAN_LIMIT)
            )
            distinct: dict[str, SearchHistory] = {}
            for row in rows:
                distinct.setdefault(row.query, row)
            items = [
                HistoryItem(id=entry.id, query=entry.query, created_at=entry.created_at)
                for entry in distinct.values()
            ]
        return items[:limit]

    def clear(self) -> None:
        with self._sessions() as session:
            session.execute(delete(SearchHistory))
            session.commit()
