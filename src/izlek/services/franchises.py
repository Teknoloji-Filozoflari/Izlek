"""Series (TMDb collections) and universes (bundled or custom watch orders).

Everything shown on the page is read from the local database. TMDb is only
asked in :meth:`FranchiseService.sync`, which fills the ``tmdb_cache`` table:

* ``movie-collection:<id>``: which collection a library movie belongs to, for
  movies whose detail page was never opened.
* ``collection:<lang>:<id>``: a collection with its parts, refreshed weekly.
* ``lookup:<lang>:<universe>:<key>``: a bundled universe title resolved to a
  TMDb id by searching its English title and year.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import (
    CustomList,
    CustomListItem,
    MediaItem,
    MediaType,
    TmdbCacheEntry,
    TrackingStatus,
    UserMedia,
    utc_now,
)
from izlek.i18n import tmdb_language
from izlek.repositories.local import MediaRepository, UserMediaRepository
from izlek.tmdb.client import NetworkError, TmdbClient, TMDbError

BUNDLED_PATH = (
    Path(__file__).resolve().parent.parent / "resources/universes/universes.json"
)

COLLECTION_TTL = timedelta(days=7)
MEMBERSHIP_TTL = timedelta(days=30)
LOOKUP_TTL = timedelta(days=30)
MISS_TTL = timedelta(days=7)
MAX_REQUESTS = 80

ORDER_RELEASE = "release"
ORDER_STORY = "story"
ORDER_CUSTOM = "custom"

STATE_ACTIVE = "active"
STATE_NEW = "new"
STATE_DONE = "done"


# Bundled data ---------------------------------------------------------------


@dataclass(frozen=True)
class BundledEntry:
    key: str
    kind: str
    title: str
    year: int
    release: date | None


@dataclass(frozen=True)
class BundledUniverse:
    id: str
    entries: tuple[BundledEntry, ...]
    story_order: tuple[str, ...]
    approximate: bool


def load_universes(path: Path = BUNDLED_PATH) -> tuple[BundledUniverse, ...]:
    """Read and check the bundled universes; a broken file raises ValueError."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    universes = []
    for item in raw.get("universes", []):
        entries = []
        for entry in item["entries"]:
            kind = str(entry["type"])
            if kind not in {"movie", "tv"}:
                raise ValueError(f"Bilinmeyen tür: {kind}")
            release = entry.get("date")
            entries.append(
                BundledEntry(
                    key=str(entry["key"]),
                    kind=kind,
                    title=str(entry["title"]),
                    year=int(entry["year"]),
                    release=date.fromisoformat(release) if release else None,
                )
            )
        keys = [entry.key for entry in entries]
        story = tuple(str(key) for key in item.get("story_order") or keys)
        if len(set(keys)) != len(keys) or sorted(story) != sorted(keys):
            raise ValueError(f"Evren sırası bozuk: {item.get('id')}")
        universes.append(
            BundledUniverse(
                id=str(item["id"]),
                entries=tuple(entries),
                story_order=story,
                approximate=bool(item.get("story_order_approximate")),
            )
        )
    return tuple(universes)


# Presentation data ----------------------------------------------------------


@dataclass(frozen=True)
class Part:
    kind: str
    tmdb_id: int
    title: str
    year: int | None
    release: date | None
    poster_path: str | None
    watched: bool
    upcoming: bool

    @property
    def resolved(self) -> bool:
        return self.tmdb_id > 0


@dataclass(frozen=True)
class Franchise:
    key: str
    group: str
    name: str
    parts: tuple[Part, ...]
    story: tuple[Part, ...] | None = None
    approximate: bool = False
    universe_id: str = ""

    @property
    def released(self) -> tuple[Part, ...]:
        return tuple(part for part in self.parts if not part.upcoming)

    @property
    def watched_count(self) -> int:
        return sum(1 for part in self.released if part.watched)

    @property
    def total(self) -> int:
        return len(self.released)

    @property
    def upcoming(self) -> tuple[Part, ...]:
        return tuple(part for part in self.parts if part.upcoming)

    @property
    def state(self) -> str:
        watched = self.watched_count
        if watched == 0:
            return STATE_NEW
        if watched >= self.total:
            return STATE_DONE
        return STATE_ACTIVE

    def ordered(self, order: str) -> tuple[Part, ...]:
        if order == ORDER_STORY and self.story is not None:
            return self.story
        return self.parts

    def next_part(self, order: str = ORDER_RELEASE) -> Part | None:
        """First released part not watched yet, else the soonest upcoming one."""
        parts = self.ordered(order)
        for part in parts:
            if not part.upcoming and not part.watched:
                return part
        upcoming = [part for part in parts if part.upcoming]
        if not upcoming:
            return None
        return min(upcoming, key=lambda part: part.release or date.max)


@dataclass(frozen=True)
class Overview:
    series: tuple[Franchise, ...]
    universes: tuple[Franchise, ...]
    pending_movies: int = 0
    checked_at: datetime | None = None


@dataclass
class SyncReport:
    requests: int = 0
    failures: int = 0
    stopped: bool = False
    errors: list[str] = field(default_factory=list)


# Helpers --------------------------------------------------------------------


def normalize_title(value: str) -> str:
    text = unicodedata.normalize("NFKD", value or "")
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def _parse_date(raw: Any) -> date | None:
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _is_upcoming(release: date | None, year: int | None, today: date) -> bool:
    if release is not None:
        return release > today
    if year is not None:
        return year > today.year
    return True


def _year(release: date | None, fallback: int | None = None) -> int | None:
    return release.year if release is not None else fallback


def _stale(entry: TmdbCacheEntry | None, now: datetime, ttl: timedelta) -> bool:
    return entry is None or entry.fetched_at < now - ttl


def pick_search_result(
    results: Iterable[Any], title: str, year: int, *, kind: str
) -> Any | None:
    """Prefer an exact title match from the same year, then any same-year hit."""
    wanted = normalize_title(title)
    candidates = list(results)

    def result_year(result: Any) -> int | None:
        raw = result.release_date if kind == "movie" else result.first_air_date
        parsed = _parse_date(raw)
        return parsed.year if parsed else None

    def names(result: Any) -> set[str]:
        if kind == "movie":
            values = (result.title, result.original_title)
        else:
            values = (result.name, result.original_name)
        return {normalize_title(value) for value in values if value}

    near = [
        result for result in candidates
        if result_year(result) is not None and abs(result_year(result) - year) <= 1
    ]
    for pool in (
        [result for result in near if result_year(result) == year],
        near,
    ):
        for result in pool:
            if wanted in names(result):
                return result
    same_year = [result for result in near if result_year(result) == year]
    return same_year[0] if same_year else None


# Service --------------------------------------------------------------------


class FranchiseService:
    """Build series and universe progress from local data and cached TMDb data."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        *,
        universes: tuple[BundledUniverse, ...] | None = None,
        language: Callable[[], str] | None = None,
    ) -> None:
        self._factory = session_factory
        self._owned_engine: Engine | None = None
        self._universes = universes
        self._language = language or tmdb_language

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    @property
    def universes(self) -> tuple[BundledUniverse, ...]:
        if self._universes is None:
            self._universes = load_universes()
        return self._universes

    # Reading --------------------------------------------------------------

    def overview(self, *, today: date | None = None) -> Overview:
        today = today or date.today()
        language = self._language()
        with self._sessions()() as session:
            context = _Context(session, language)
            series = context.series(today)
            universes = [
                context.bundled(universe, today) for universe in self.universes
            ]
            universes.extend(context.custom_universes(today))
            pending = len(context.unknown_movies())
            checked = context.checked_at()
        return Overview(
            series=tuple(sorted(series, key=_series_rank)),
            universes=tuple(universes),
            pending_movies=pending,
            checked_at=checked,
        )

    def franchise(self, key: str, *, today: date | None = None) -> Franchise | None:
        overview = self.overview(today=today)
        for item in (*overview.series, *overview.universes):
            if item.key == key:
                return item
        return None

    def movie_series(
        self, tmdb_id: int, *, today: date | None = None
    ) -> Franchise | None:
        """The series a movie belongs to, from cached data only."""
        with self._sessions()() as session:
            collection_id = 0
            media = MediaRepository(session).get_by_tmdb(tmdb_id, MediaType.MOVIE)
            if media is not None:
                detail = (media.metadata_json or {}).get("detail") or {}
                membership = detail.get("belongs_to_collection")
                if isinstance(membership, dict):
                    collection_id = int(membership.get("id") or 0)
            if not collection_id:
                cached = session.get(TmdbCacheEntry, f"movie-collection:{tmdb_id}")
                if cached is not None and isinstance(cached.payload, dict):
                    collection_id = int(cached.payload.get("id") or 0)
        if not collection_id:
            return None
        return self.collection_series(collection_id, today=today)

    def collection_series(
        self, collection_id: int, *, today: date | None = None
    ) -> Franchise | None:
        """One series from cache: one read, plus one for watched parts."""
        today = today or date.today()
        key = f"collection:{self._language()}:{collection_id}"
        with self._sessions()() as session:
            entry = session.get(TmdbCacheEntry, key)
            if entry is None or not isinstance(entry.payload, dict):
                return None
            part_ids = [
                int(part.get("id") or 0) for part in entry.payload.get("parts") or []
            ]
            watched = set(
                session.scalars(
                    select(MediaItem.tmdb_id)
                    .join(UserMedia, UserMedia.media_id == MediaItem.id)
                    .where(
                        MediaItem.media_type == MediaType.MOVIE,
                        MediaItem.tmdb_id.in_(part_ids),
                        UserMedia.status == TrackingStatus.WATCHED,
                    )
                )
            )
            return _series_from_payload(collection_id, entry.payload, watched, today)

    def collection_is_fresh(
        self, collection_id: int, *, now: datetime | None = None
    ) -> bool:
        now = now or utc_now()
        key = f"collection:{self._language()}:{collection_id}"
        with self._sessions()() as session:
            return not _stale(session.get(TmdbCacheEntry, key), now, COLLECTION_TTL)

    def store_collection(
        self, collection: Any, *, now: datetime | None = None
    ) -> None:
        """Save a collection fetched elsewhere, such as by the detail page."""
        key = f"collection:{self._language()}:{collection.id}"
        with self._sessions().begin() as session:
            _put(session, key, collection.model_dump(mode="json"), now or utc_now())

    def custom_lists(self) -> list[dict]:
        """Custom lists with their universe flag, for the setup dialog."""
        with self._sessions()() as session:
            rows = session.scalars(
                select(CustomList).order_by(CustomList.sort_order, CustomList.id)
            )
            return [
                {"id": row.id, "name": row.name, "isUniverse": row.is_universe}
                for row in rows
            ]

    # Writing --------------------------------------------------------------

    def set_universe(self, list_id: int, flag: bool) -> None:
        with self._sessions().begin() as session:
            custom_list = session.get(CustomList, list_id)
            if custom_list is None:
                raise LookupError(f"Liste bulunamadı: {list_id}")
            custom_list.is_universe = flag

    def set_watched(
        self, kind: str, tmdb_id: int, watched: bool, fallback: dict | None = None
    ) -> None:
        """Mark a movie watched, or back to planned like the detail page does.

        A movie that is not saved yet is saved first from the row's data.
        """
        if kind != "movie":
            raise ValueError("Diziler kendi sayfasından işaretlenir")
        with self._sessions().begin() as session:
            repo = MediaRepository(session)
            media = repo.get_by_tmdb(tmdb_id, MediaType.MOVIE)
            if media is None:
                if not watched:
                    return
                data = fallback or {}
                title = str(data.get("title") or "").strip()
                if not title:
                    raise LookupError("Film yerel veritabanında yok")
                media = repo.upsert(
                    tmdb_id,
                    MediaType.MOVIE,
                    title,
                    poster_path=data.get("poster_path") or None,
                    release_date=_parse_date(data.get("release_date")),
                )
            users = UserMediaRepository(session)
            current = users.get(media.id)
            if watched:
                if current is None or current.status != TrackingStatus.WATCHED:
                    users.set_status(media.id, TrackingStatus.WATCHED)
            elif current is not None and current.status == TrackingStatus.WATCHED:
                users.set_status(media.id, TrackingStatus.PLANNED)

    def remember_collection(
        self, movie_id: int, collection_id: int, name: str, *, now=None
    ) -> None:
        """Record a movie's collection seen elsewhere, such as its detail page."""
        with self._sessions().begin() as session:
            _put(
                session,
                f"movie-collection:{movie_id}",
                {"id": int(collection_id or 0), "name": name},
                now or utc_now(),
            )

    # Syncing --------------------------------------------------------------

    def needs_sync(self, *, now: datetime | None = None) -> bool:
        now = now or utc_now()
        with self._sessions()() as session:
            plan = _Context(session, self._language()).plan(self.universes, now)
        return bool(plan.movies or plan.collections or plan.lookups)

    def sync(
        self,
        client: TmdbClient,
        *,
        now: datetime | None = None,
        force: bool = False,
        should_stop: Callable[[], bool] = lambda: False,
        max_requests: int = MAX_REQUESTS,
    ) -> SyncReport:
        """Fill the cache from TMDb; one failed title never stops the rest.

        A network error stops the run and is raised, so the page can say so.
        """
        now = now or utc_now()
        language = self._language()
        report = SyncReport()
        with self._sessions()() as session:
            plan = _Context(session, language).plan(
                self.universes, now, force=force
            )

        def budget() -> bool:
            if should_stop():
                report.stopped = True
                return False
            return report.requests < max_requests

        for movie_id in plan.movies:
            if not budget():
                return report
            report.requests += 1
            try:
                detail = client.movie(movie_id)
            except NetworkError:
                raise
            except TMDbError as exc:
                report.failures += 1
                report.errors.append(str(exc))
                payload = {"id": 0, "name": "", "failed": True}
            else:
                membership = detail.belongs_to_collection
                payload = {
                    "id": membership.id if membership else 0,
                    "name": membership.name if membership else "",
                }
                if membership and membership.id not in plan.collections:
                    plan.collections.append(membership.id)
            with self._sessions().begin() as session:
                _put(session, f"movie-collection:{movie_id}", payload, now)

        for collection_id in plan.collections:
            if not budget():
                return report
            report.requests += 1
            try:
                remote = client.collection(collection_id, language=language)
            except NetworkError:
                raise
            except TMDbError as exc:
                report.failures += 1
                report.errors.append(str(exc))
                continue
            payload = remote.model_dump(mode="json")
            with self._sessions().begin() as session:
                _put(session, f"collection:{language}:{collection_id}", payload, now)

        for universe_id, entry in plan.lookups:
            if not budget():
                return report
            report.requests += 1
            try:
                if entry.kind == "movie":
                    results = client.search_movie(
                        entry.title, language=language
                    ).results
                else:
                    results = client.search_tv(entry.title, language=language).results
            except NetworkError:
                raise
            except TMDbError as exc:
                report.failures += 1
                report.errors.append(str(exc))
                continue
            hit = pick_search_result(results, entry.title, entry.year, kind=entry.kind)
            if hit is None:
                payload: dict[str, Any] = {"tmdb_id": 0}
            elif entry.kind == "movie":
                payload = {
                    "tmdb_id": hit.id,
                    "title": hit.title,
                    "original_title": hit.original_title,
                    "poster_path": hit.poster_path,
                    "date": hit.release_date or "",
                }
            else:
                payload = {
                    "tmdb_id": hit.id,
                    "title": hit.name,
                    "original_title": hit.original_name,
                    "poster_path": hit.poster_path,
                    "date": hit.first_air_date or "",
                }
            with self._sessions().begin() as session:
                _put(
                    session,
                    f"lookup:{language}:{universe_id}:{entry.key}",
                    payload,
                    now,
                )
        return report

    def close(self) -> None:
        if self._owned_engine is not None:
            self._owned_engine.dispose()
            self._owned_engine = None
            self._factory = None


def _series_rank(item: Franchise) -> tuple[int, str]:
    rank = {STATE_ACTIVE: 0, STATE_NEW: 1, STATE_DONE: 2}[item.state]
    return (rank, item.name.casefold())


def _series_from_payload(
    collection_id: int, payload: dict, watched: set[int], today: date
) -> Franchise | None:
    if not payload.get("parts"):
        return None
    parts = []
    for raw in payload["parts"]:
        tmdb_id = int(raw.get("id") or 0)
        release = _parse_date(raw.get("release_date"))
        parts.append(
            Part(
                kind="movie",
                tmdb_id=tmdb_id,
                title=str(raw.get("title") or raw.get("original_title") or ""),
                year=_year(release),
                release=release,
                poster_path=raw.get("poster_path"),
                watched=tmdb_id in watched,
                upcoming=_is_upcoming(release, None, today),
            )
        )
    parts.sort(key=lambda part: (part.release is None, part.release or date.max))
    return Franchise(
        key=f"collection:{collection_id}",
        group="series",
        name=str(payload.get("name") or ""),
        parts=tuple(parts),
    )


def _put(session: Session, key: str, payload: Any, now: datetime) -> None:
    entry = session.get(TmdbCacheEntry, key)
    if entry is None:
        session.add(TmdbCacheEntry(key=key, payload=payload, fetched_at=now))
    else:
        entry.payload = payload
        entry.fetched_at = now


@dataclass
class _Plan:
    movies: list[int]
    collections: list[int]
    lookups: list[tuple[str, BundledEntry]]


class _Context:
    """One read of everything the page needs, shared by its builders."""

    def __init__(self, session: Session, language: str) -> None:
        self.session = session
        self.language = language
        self.cache = {
            entry.key: entry for entry in session.scalars(select(TmdbCacheEntry))
        }
        rows = session.execute(
            select(MediaItem, UserMedia).outerjoin(
                UserMedia, UserMedia.media_id == MediaItem.id
            )
        ).all()
        self.media = {
            (media.media_type, media.tmdb_id): (media, user) for media, user in rows
        }

    # Lookups ---------------------------------------------------------------

    def _payload(self, key: str) -> Any:
        entry = self.cache.get(key)
        return entry.payload if entry is not None else None

    def watched(self, kind: MediaType, tmdb_id: int) -> bool:
        found = self.media.get((kind, tmdb_id))
        if found is None or found[1] is None:
            return False
        return found[1].status == TrackingStatus.WATCHED

    def library_movies(self) -> list[MediaItem]:
        return [
            media
            for (kind, _), (media, user) in self.media.items()
            if kind == MediaType.MOVIE
            and user is not None
            and not user.dismissed
            and (user.status is not None or user.favorite)
        ]

    def collection_of(self, tmdb_id: int) -> int:
        found = self.media.get((MediaType.MOVIE, tmdb_id))
        if found is not None:
            detail = (found[0].metadata_json or {}).get("detail") or {}
            membership = detail.get("belongs_to_collection")
            if isinstance(membership, dict) and membership.get("id"):
                return int(membership["id"])
        cached = self._payload(f"movie-collection:{tmdb_id}")
        if isinstance(cached, dict):
            return int(cached.get("id") or 0)
        return 0

    def membership_known(self, media: MediaItem) -> bool:
        detail = (media.metadata_json or {}).get("detail")
        if isinstance(detail, dict) and "belongs_to_collection" in detail:
            return True
        return f"movie-collection:{media.tmdb_id}" in self.cache

    def unknown_movies(self) -> list[MediaItem]:
        return [
            media for media in self.library_movies()
            if not self.membership_known(media)
        ]

    def checked_at(self) -> datetime | None:
        times = [
            entry.fetched_at for key, entry in self.cache.items()
            if key.startswith(("collection:", "lookup:", "movie-collection:"))
        ]
        return max(times) if times else None

    # Plan --------------------------------------------------------------------

    def plan(
        self, universes: tuple[BundledUniverse, ...], now: datetime, *,
        force: bool = False,
    ) -> _Plan:
        movies: list[int] = []
        for media in self.library_movies():
            if not self.membership_known(media):
                movies.append(media.tmdb_id)
                continue
            detail = (media.metadata_json or {}).get("detail")
            if isinstance(detail, dict) and "belongs_to_collection" in detail:
                continue
            cached = self.cache.get(f"movie-collection:{media.tmdb_id}")
            if _stale(cached, now, MEMBERSHIP_TTL):
                movies.append(media.tmdb_id)
        collection_ttl = timedelta(0) if force else COLLECTION_TTL
        miss_ttl = timedelta(0) if force else MISS_TTL
        collections: list[int] = []
        for media in self.library_movies():
            collection_id = self.collection_of(media.tmdb_id)
            if not collection_id or collection_id in collections:
                continue
            entry = self.cache.get(f"collection:{self.language}:{collection_id}")
            if _stale(entry, now, collection_ttl):
                collections.append(collection_id)
        lookups: list[tuple[str, BundledEntry]] = []
        for universe in universes:
            for bundled in universe.entries:
                entry = self.cache.get(
                    f"lookup:{self.language}:{universe.id}:{bundled.key}"
                )
                if entry is None:
                    lookups.append((universe.id, bundled))
                    continue
                hit = isinstance(entry.payload, dict) and entry.payload.get("tmdb_id")
                if _stale(entry, now, LOOKUP_TTL if hit else miss_ttl):
                    lookups.append((universe.id, bundled))
        return _Plan(movies, collections, lookups)

    # Builders ----------------------------------------------------------------

    def series(self, today: date) -> list[Franchise]:
        seen: set[int] = set()
        result = []
        for media in self.library_movies():
            collection_id = self.collection_of(media.tmdb_id)
            if not collection_id or collection_id in seen:
                continue
            seen.add(collection_id)
            item = self.series_for(collection_id, today)
            if item is not None:
                result.append(item)
        return result

    def series_for(self, collection_id: int, today: date) -> Franchise | None:
        payload = self._payload(f"collection:{self.language}:{collection_id}")
        if not isinstance(payload, dict):
            return None
        watched = {
            tmdb_id
            for (kind, tmdb_id) in self.media
            if kind == MediaType.MOVIE and self.watched(kind, tmdb_id)
        }
        return _series_from_payload(collection_id, payload, watched, today)

    def bundled(self, universe: BundledUniverse, today: date) -> Franchise:
        by_key: dict[str, Part] = {}
        for bundled in universe.entries:
            payload = self._payload(
                f"lookup:{self.language}:{universe.id}:{bundled.key}"
            )
            kind = MediaType.MOVIE if bundled.kind == "movie" else MediaType.TV
            tmdb_id = 0
            title = bundled.title
            poster = None
            release = bundled.release
            if isinstance(payload, dict) and payload.get("tmdb_id"):
                tmdb_id = int(payload["tmdb_id"])
                title = str(payload.get("title") or bundled.title)
                poster = payload.get("poster_path")
                release = _parse_date(payload.get("date")) or release
            if tmdb_id and poster is None:
                found = self.media.get((kind, tmdb_id))
                poster = found[0].poster_path if found else None
            by_key[bundled.key] = Part(
                kind=bundled.kind,
                tmdb_id=tmdb_id,
                title=title,
                year=_year(release, bundled.year),
                release=release,
                poster_path=poster,
                watched=bool(tmdb_id) and self.watched(kind, tmdb_id),
                upcoming=_is_upcoming(release, bundled.year, today),
            )
        parts = tuple(by_key[entry.key] for entry in universe.entries)
        story = tuple(by_key[key] for key in universe.story_order)
        return Franchise(
            key=f"universe:{universe.id}",
            group="universe",
            name="",
            parts=parts,
            story=story,
            approximate=universe.approximate,
            universe_id=universe.id,
        )

    def custom_universes(self, today: date) -> list[Franchise]:
        lists = self.session.scalars(
            select(CustomList)
            .where(CustomList.is_universe.is_(True))
            .order_by(CustomList.sort_order, CustomList.id)
        )
        by_id = {
            media.id: (media, user) for media, user in self.media.values()
        }
        result = []
        for custom_list in lists:
            members = self.session.scalars(
                select(CustomListItem)
                .where(CustomListItem.list_id == custom_list.id)
                .order_by(CustomListItem.sort_order, CustomListItem.media_id)
            )
            parts = []
            for member in members:
                found = by_id.get(member.media_id)
                if found is None:
                    continue
                media, user = found
                release = (
                    media.release_date
                    if media.media_type == MediaType.MOVIE
                    else media.first_air_date
                )
                parts.append(
                    Part(
                        kind=media.media_type.value.lower(),
                        tmdb_id=media.tmdb_id,
                        title=media.original_title,
                        year=_year(release),
                        release=release,
                        poster_path=media.poster_path,
                        watched=(
                            user is not None
                            and user.status == TrackingStatus.WATCHED
                        ),
                        upcoming=release is not None and release > today,
                    )
                )
            result.append(
                Franchise(
                    key=f"list:{custom_list.id}",
                    group="custom",
                    name=custom_list.name,
                    parts=tuple(parts),
                )
            )
        return result
