"""Read which award-winning titles the user already watched."""

from __future__ import annotations

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaType, TrackingStatus
from izlek.repositories.local import MediaRepository
from izlek.services.awards import WatchedIndex


class AwardsLibrary:
    """Build a :class:`WatchedIndex` from the local library."""

    def __init__(self, session_factory: sessionmaker[Session] | None = None) -> None:
        self._factory = session_factory
        self._owned_engine: Engine | None = None

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    def watched(self) -> WatchedIndex:
        index = WatchedIndex()
        with self._sessions()() as session:
            repo = MediaRepository(session)
            for kind, media_name in ((MediaType.MOVIE, "movie"), (MediaType.TV, "tv")):
                for media, user in repo.list_local_media(kind):
                    if user.status != TrackingStatus.WATCHED:
                        continue
                    extra = media.metadata_json if isinstance(
                        media.metadata_json, dict
                    ) else {}
                    index.add(
                        media_name,
                        media.tmdb_id,
                        media.original_title,
                        str(extra.get("title") or extra.get("name") or ""),
                        str(extra.get("original_title") or ""),
                        str(extra.get("original_name") or ""),
                    )
        return index

    def close(self) -> None:
        if self._owned_engine is not None:
            self._owned_engine.dispose()
            self._owned_engine = None
