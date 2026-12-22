"""Fetch names and posters for titles that arrived from another device.

Synchronised records carry only personal data, so a new title starts as
"Film #603" until TMDb describes it.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import (
    Episode,
    EpisodeProgress,
    FollowedPerson,
    MediaItem,
    MediaType,
    Season,
    TrackingStatus,
    UserMedia,
    utc_now,
)
from izlek.repositories.local import MediaRepository, SeasonRepository
from izlek.services.metadata_freshness import METADATA_MAX_AGE
from izlek.services.metadata_retention import placeholder_title
from izlek.services.tv_detail import _date, store_season_detail
from izlek.tmdb.client import (
    AuthenticationError,
    NetworkError,
    RateLimitError,
    TmdbClient,
    TMDbError,
)

_PARALLEL = 4
_BATCH = 20
_STOPS = (NetworkError, AuthenticationError, RateLimitError)


def person_placeholder(tmdb_id: int) -> str:
    return f"Kişi #{tmdb_id}"


class MetadataFillService:
    """Complete placeholders from a background worker."""

    def __init__(self, session_factory: sessionmaker[Session] | None = None) -> None:
        self._factory = session_factory
        self._owned_engine: Engine | None = None
        # Titles TMDb no longer knows; asked once per run of the application.
        self._unknown: set[tuple[str, int]] = set()

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    def due(self) -> list[tuple[str, int]]:
        with self._sessions()() as session:
            items = [
                (str(MediaType(kind).value).lower(), tmdb_id)
                for kind, tmdb_id, title in session.execute(
                    select(
                        MediaItem.media_type,
                        MediaItem.tmdb_id,
                        MediaItem.original_title,
                    )
                )
                if title == placeholder_title(kind, tmdb_id)
            ]
            items += [
                ("person", tmdb_id)
                for tmdb_id, name in session.execute(
                    select(FollowedPerson.tmdb_id, FollowedPerson.name)
                )
                if name == person_placeholder(tmdb_id)
            ]
        return [item for item in items if item not in self._unknown]

    def run(
        self,
        client: TmdbClient,
        *,
        should_stop: Callable[[], bool] = lambda: False,
        progress: Callable[[int, int], None] = lambda done, total: None,
    ) -> int:
        """Return how many were completed; a network problem ends the run early."""
        items = self.due()
        done = 0
        with ThreadPoolExecutor(max_workers=_PARALLEL) as pool:
            for start in range(0, len(items), _BATCH):
                if should_stop():
                    break
                part = items[start : start + _BATCH]
                futures = [pool.submit(self._fetch, client, *item) for item in part]
                stopped: TMDbError | None = None
                ready = []
                for item, future in zip(part, futures, strict=True):
                    try:
                        ready.append((item, future.result()))
                    except _STOPS as exc:
                        stopped = exc
                    except TMDbError:
                        self._unknown.add(item)
                with self._sessions().begin() as session:
                    for item, found in ready:
                        self._store(session, *item, found)
                done += len(ready)
                progress(done, len(items))
                if stopped is not None:
                    break
        return done

    def _seasons(self, tmdb_id: int) -> tuple[set[int], bool]:
        """Seasons with marked episodes, and whether the show is being watched."""
        with self._sessions()() as session:
            marked = session.scalars(
                select(Season.season_number)
                .join(Episode, Episode.season_id == Season.id)
                .join(EpisodeProgress, EpisodeProgress.episode_id == Episode.id)
                .join(MediaItem, MediaItem.id == Season.media_id)
                .where(
                    MediaItem.media_type == MediaType.TV, MediaItem.tmdb_id == tmdb_id
                )
            )
            status = session.scalar(
                select(UserMedia.status)
                .join(MediaItem, MediaItem.id == UserMedia.media_id)
                .where(
                    MediaItem.media_type == MediaType.TV, MediaItem.tmdb_id == tmdb_id
                )
            )
            return set(marked), status == TrackingStatus.WATCHING

    def _fetch(self, client: TmdbClient, kind: str, tmdb_id: int):
        if kind == "person":
            return client.person(tmdb_id)
        if kind == "movie":
            return client.movie(tmdb_id)
        detail = client.tv(tmdb_id)
        wanted, watching = self._seasons(tmdb_id)
        if watching:
            # Continue Watching needs the episode after the last watched one.
            wanted.add(max(wanted, default=0) + 1)
        language = detail.original_language or "en"
        seasons = {
            number: client.tv_season(tmdb_id, number, language=language)
            for number in sorted(
                wanted & {season.season_number for season in detail.seasons}
            )
        }
        return detail, seasons

    @staticmethod
    def _store(session: Session, kind: str, tmdb_id: int, found) -> None:
        if kind == "person":
            person = session.get(FollowedPerson, tmdb_id)
            if person is not None:
                person.name = found.name
                person.profile_path = found.profile_path
            return
        # Known, but old enough that opening the page still loads cast and more.
        synced_at = utc_now() - METADATA_MAX_AGE - timedelta(hours=1)
        detail, seasons = found if kind == "tv" else (found, {})
        fields = {
            "original_language": detail.original_language,
            "overview": detail.overview,
            "poster_path": detail.poster_path,
            "backdrop_path": detail.backdrop_path,
            "metadata_json": {"detail": detail.model_dump(mode="json")},
            "last_synced_at": synced_at,
        }
        repo = MediaRepository(session)
        if kind == "movie":
            repo.upsert(
                tmdb_id,
                MediaType.MOVIE,
                detail.original_title,
                release_date=_date(detail.release_date),
                runtime=detail.runtime,
                **fields,
            )
            return
        media = repo.upsert(
            tmdb_id,
            MediaType.TV,
            detail.original_name,
            first_air_date=_date(detail.first_air_date),
            **fields,
        )
        for season in detail.seasons:
            SeasonRepository(session).upsert(
                media.id,
                season.season_number,
                tmdb_season_id=season.id,
                name=season.name,
                poster_path=season.poster_path,
                air_date=_date(season.air_date),
            )
        for number, season_detail in seasons.items():
            store_season_detail(session, media.id, number, season_detail)

    def close(self) -> None:
        if self._owned_engine is not None:
            self._owned_engine.dispose()
