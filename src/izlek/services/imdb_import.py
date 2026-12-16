"""Read IMDb CSV exports and match their ``tt`` ids to TMDb.

IMDb exports (ratings, watchlist and other lists) carry IMDb ids only, so every
row is looked up once with TMDb's ``/find`` endpoint. Answers are kept in the
``tmdb_cache`` table, so a second preview or the import itself does not go back
to the network.
"""

from __future__ import annotations

import csv
import io
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

from sqlalchemy.orm import Session, sessionmaker

from izlek.db.models import TmdbCacheEntry
from izlek.services.import_adapters import (
    ExternalImport,
    ExternalImportBuilder,
    ExternalImportError,
    _normalize_header,
    _parse_datetime,
)
from izlek.tmdb.client import NotFoundError, TMDbError
from izlek.tmdb.models import FindResults

ImdbKind = Literal["ratings", "watchlist", "list"]
Destination = Literal["planned", "list"]
MatchKind = Literal["MOVIE", "TV", "EPISODE"]

CACHE_PREFIX = "imdb:"
FOUND_TTL = timedelta(days=365)
MISSING_TTL = timedelta(days=7)
MAX_UNMATCHED_TITLES = 200

# IMDb "Title Type" values that are neither films nor series on TMDb.
_UNSUPPORTED_TYPES = {
    "videogame",
    "podcastseries",
    "podcastepisode",
    "musicvideo",
}
_SERIES_TYPES = {"tvseries", "tvminiseries"}
_EPISODE_TYPES = {"tvepisode"}


class ImdbLookupError(ExternalImportError):
    """TMDb could not be reached or refused the lookups; nothing was imported."""


class ImdbCancelled(ExternalImportError):
    """The user stopped the TMDb matching step."""


@dataclass(frozen=True)
class ImdbRow:
    """One usable row of an IMDb export."""

    imdb_id: str
    title: str
    title_type: str
    year: int | None = None
    rating: int | None = None
    rated_at: datetime | None = None
    added_at: datetime | None = None
    position: int | None = None

    @property
    def label(self) -> str:
        parts = [self.title or self.imdb_id]
        if self.year:
            parts.append(str(self.year))
        return " · ".join(parts)


@dataclass(frozen=True)
class ImdbFile:
    """A parsed IMDb CSV before TMDb matching."""

    kind: ImdbKind
    rows: tuple[ImdbRow, ...]
    name: str
    skipped: int = 0

    @property
    def imdb_ids(self) -> list[str]:
        return list(dict.fromkeys(row.imdb_id for row in self.rows))


@dataclass(frozen=True)
class ImdbMatch:
    """Where an IMDb id lives on TMDb."""

    kind: MatchKind
    tmdb_id: int
    title: str = ""
    season: int | None = None
    episode: int | None = None

    def to_payload(self) -> dict:
        return {
            "kind": self.kind,
            "tmdb_id": self.tmdb_id,
            "title": self.title,
            "season": self.season,
            "episode": self.episode,
        }

    @classmethod
    def from_payload(cls, payload: Mapping) -> ImdbMatch | None:
        kind = payload.get("kind")
        tmdb_id = payload.get("tmdb_id")
        if kind not in ("MOVIE", "TV", "EPISODE") or not isinstance(tmdb_id, int):
            return None
        season = payload.get("season")
        episode = payload.get("episode")
        if kind == "EPISODE" and (
            not isinstance(season, int) or not isinstance(episode, int)
        ):
            return None
        title = payload.get("title")
        return cls(
            kind=kind,
            tmdb_id=tmdb_id,
            title=title if isinstance(title, str) else "",
            season=season if isinstance(season, int) else None,
            episode=episode if isinstance(episode, int) else None,
        )


@dataclass(frozen=True)
class ImdbOptions:
    """Choices the user makes in the preview for list files."""

    destination: Destination = "planned"
    list_name: str | None = None


@dataclass
class ImdbImport:
    """Result of turning an IMDb file into an İzlek document."""

    external: ExternalImport
    kind: ImdbKind
    unmatched: list[str] = field(default_factory=list)
    suggested_list_name: str = ""


def _type_key(value: str) -> str:
    return "".join(ch for ch in value.casefold() if ch.isalnum())


def _imdb_id(value: str) -> str | None:
    text = value.strip()
    if len(text) < 3 or not text.startswith("tt") or not text[2:].isdigit():
        return None
    return text


def _int_or_none(value: str | None) -> int | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return int(float(text.replace(",", ".")))
    except ValueError:
        return None


def _read_text(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeError:
        return content.decode("latin-1")


def looks_like_imdb_csv(content: bytes) -> bool:
    """True when the CSV header has IMDb's ``Const`` id column."""
    first_line = _read_text(content[:4096]).splitlines()[:1]
    if not first_line:
        return False
    try:
        header = next(csv.reader(first_line))
    except (csv.Error, StopIteration):
        return False
    names = {_normalize_header(name) for name in header}
    return "const" in names and ("titletype" in names or "yourrating" in names)


def parse_imdb_csv(path: Path, content: bytes) -> ImdbFile:
    """Read ratings, watchlist or list exports into usable rows."""
    reader = csv.DictReader(io.StringIO(_read_text(content)))
    if reader.fieldnames is None:
        raise ExternalImportError("IMDb CSV başlık satırı eksik")
    headers = {_normalize_header(name): name for name in reader.fieldnames if name}
    if "const" not in headers:
        raise ExternalImportError("IMDb CSV içinde Const sütunu yok")

    def column(*names: str) -> str | None:
        return next((headers[name] for name in names if name in headers), None)

    title_col = column("title", "originaltitle")
    type_col = column("titletype")
    year_col = column("year")
    rating_col = column("yourrating")
    rated_col = column("daterated")
    added_col = column("created", "dateadded")
    position_col = column("position")

    if position_col is None and rating_col is not None:
        kind: ImdbKind = "ratings"
    elif "watchlist" in path.name.casefold():
        kind = "watchlist"
    else:
        kind = "list"

    rows: list[ImdbRow] = []
    skipped = 0
    for raw in reader:
        imdb_id = _imdb_id(raw.get(headers["const"]) or "")
        title_type = (raw.get(type_col) or "").strip() if type_col else ""
        if imdb_id is None or _type_key(title_type) in _UNSUPPORTED_TYPES:
            skipped += 1
            continue
        rating = _int_or_none(raw.get(rating_col)) if rating_col else None
        if rating is not None and not 1 <= rating <= 10:
            rating = None
        year = _int_or_none(raw.get(year_col)) if year_col else None
        rows.append(
            ImdbRow(
                imdb_id=imdb_id,
                title=((raw.get(title_col) or "").strip() if title_col else "")[:500],
                title_type=title_type,
                year=year if year and year > 0 else None,
                rating=rating,
                rated_at=_parse_datetime(raw.get(rated_col)) if rated_col else None,
                added_at=_parse_datetime(raw.get(added_col)) if added_col else None,
                position=_int_or_none(raw.get(position_col)) if position_col else None,
            )
        )
    if position_col is not None:
        rows.sort(key=lambda row: (row.position is None, row.position or 0))
    return ImdbFile(kind=kind, rows=tuple(rows), name=path.stem, skipped=skipped)


def pick_match(results: FindResults, title_type: str = "") -> ImdbMatch | None:
    """Choose the TMDb record that fits the IMDb title type best."""
    key = _type_key(title_type)
    movie = results.movie_results[0] if results.movie_results else None
    show = results.tv_results[0] if results.tv_results else None
    episode = results.tv_episode_results[0] if results.tv_episode_results else None

    def from_movie() -> ImdbMatch | None:
        return ImdbMatch("MOVIE", movie.id, movie.title) if movie else None

    def from_show() -> ImdbMatch | None:
        return ImdbMatch("TV", show.id, show.name) if show else None

    def from_episode() -> ImdbMatch | None:
        if episode is None:
            return None
        return ImdbMatch(
            "EPISODE",
            episode.show_id,
            episode.name,
            season=episode.season_number,
            episode=episode.episode_number,
        )

    if key in _EPISODE_TYPES:
        order = (from_episode, from_show, from_movie)
    elif key in _SERIES_TYPES:
        order = (from_show, from_movie, from_episode)
    else:
        order = (from_movie, from_show, from_episode)
    for choose in order:
        match = choose()
        if match is not None:
            return match
    return None


Progress = Callable[[int, int], None]
Cancelled = Callable[[], bool]


class ImdbResolver:
    """Match IMDb ids to TMDb with a few parallel lookups and a local cache."""

    def __init__(
        self,
        client,
        sessions: sessionmaker[Session] | None = None,
        *,
        workers: int = 4,
        clock: Callable[[], datetime] | None = None,
        on_close: Callable[[], None] | None = None,
    ) -> None:
        self._client = client
        self._sessions = sessions
        self._workers = max(1, workers)
        self._clock = clock or (lambda: datetime.now(UTC).replace(tzinfo=None))
        self._on_close = on_close

    def close(self) -> None:
        """Release the HTTP connection pool, if this resolver owns one."""
        if self._on_close is not None:
            self._on_close()
            self._on_close = None

    def _cached(self, ids: Sequence[str]) -> dict[str, ImdbMatch | None]:
        if self._sessions is None:
            return {}
        now = self._clock()
        found: dict[str, ImdbMatch | None] = {}
        with self._sessions() as session:
            for imdb_id in ids:
                entry = session.get(TmdbCacheEntry, CACHE_PREFIX + imdb_id)
                if entry is None or not isinstance(entry.payload, dict):
                    continue
                match = ImdbMatch.from_payload(entry.payload)
                ttl = FOUND_TTL if match is not None else MISSING_TTL
                if entry.fetched_at + ttl < now:
                    continue
                found[imdb_id] = match
        return found

    def _store(self, answers: Mapping[str, ImdbMatch | None]) -> None:
        if self._sessions is None or not answers:
            return
        now = self._clock()
        with self._sessions.begin() as session:
            for imdb_id, match in answers.items():
                key = CACHE_PREFIX + imdb_id
                payload = match.to_payload() if match else {"kind": None}
                entry = session.get(TmdbCacheEntry, key)
                if entry is None:
                    session.add(
                        TmdbCacheEntry(key=key, payload=payload, fetched_at=now)
                    )
                else:
                    entry.payload = payload
                    entry.fetched_at = now

    def _lookup(self, imdb_id: str, title_type: str) -> ImdbMatch | None:
        try:
            results = self._client.find_by_imdb(imdb_id)
        except NotFoundError:
            return None
        return pick_match(results, title_type)

    def resolve(
        self,
        rows: Sequence[ImdbRow],
        *,
        progress: Progress | None = None,
        cancelled: Cancelled | None = None,
    ) -> dict[str, ImdbMatch | None]:
        """Return a match (or None) for every IMDb id in ``rows``."""
        types: dict[str, str] = {}
        for row in rows:
            types.setdefault(row.imdb_id, row.title_type)
        ids = list(types)
        total = len(ids)
        answers = self._cached(ids)
        done = len(answers)
        if progress:
            progress(done, total)
        missing = [imdb_id for imdb_id in ids if imdb_id not in answers]
        if not missing:
            return answers

        fresh: dict[str, ImdbMatch | None] = {}
        stop = threading.Event()
        error: Exception | None = None
        pending: dict[Future, str] = {}
        queue = iter(missing)
        with ThreadPoolExecutor(max_workers=self._workers) as pool:

            def submit_next() -> None:
                imdb_id = next(queue, None)
                if imdb_id is not None:
                    pending[pool.submit(self._lookup, imdb_id, types[imdb_id])] = (
                        imdb_id
                    )

            for _ in range(self._workers):
                submit_next()
            while pending:
                finished, _ = wait(pending, timeout=0.2, return_when=FIRST_COMPLETED)
                if cancelled is not None and cancelled():
                    stop.set()
                for future in finished:
                    imdb_id = pending.pop(future)
                    try:
                        fresh[imdb_id] = future.result()
                    except TMDbError as exc:
                        error = exc
                        stop.set()
                        continue
                    done += 1
                    if progress:
                        progress(done, total)
                    if not stop.is_set():
                        submit_next()
        # Keep what was learned, so a retry continues where this one stopped.
        self._store(fresh)
        if error is not None:
            raise ImdbLookupError(f"IMDb eşleştirmesi durdu: {error}") from None
        if stop.is_set():
            raise ImdbCancelled("IMDb eşleştirmesi durduruldu")
        answers.update(fresh)
        return answers


def tmdb_resolver_factory(
    load_token: Callable[[], str | None],
) -> Callable[[sessionmaker[Session]], ImdbResolver | None]:
    """Build resolvers that share one HTTP pool per import, or None without token."""

    def factory(sessions: sessionmaker[Session]) -> ImdbResolver | None:
        token = (load_token() or "").strip()
        if not token:
            return None
        import httpx

        from izlek.tmdb.client import TmdbClient

        http = httpx.Client(follow_redirects=False)
        return ImdbResolver(
            TmdbClient(client=http, token=token), sessions, on_close=http.close
        )

    return factory


def _release(year: int | None) -> date | None:
    return date(year, 1, 1) if year else None


def imdb_to_export(
    imdb_file: ImdbFile,
    matches: Mapping[str, ImdbMatch | None],
    options: ImdbOptions | None = None,
) -> ImdbImport:
    """Build an İzlek document from matched IMDb rows."""
    options = options or ImdbOptions()
    builder = ExternalImportBuilder(source="imdb")
    builder.skip(imdb_file.skipped)
    unmatched: list[str] = []
    list_name = (options.list_name or "").strip() or f"IMDb: {imdb_file.name}"
    into_list = imdb_file.kind == "list" and options.destination == "list"

    for row in imdb_file.rows:
        match = matches.get(row.imdb_id)
        if match is None:
            label = row.label
            if row.title_type:
                label = f"{label} · {row.title_type}"
            unmatched.append(label)
            continue
        title = row.title or match.title or f"TMDb {match.tmdb_id}"
        if match.kind == "EPISODE":
            show_title = f"TMDb {match.tmdb_id}"
            if imdb_file.kind == "ratings":
                builder.mark_watched_episode(
                    match.tmdb_id,
                    match.season or 0,
                    match.episode or 0,
                    show_title=show_title,
                    episode_title=match.title or row.title,
                )
            elif into_list:
                builder.add_list_item(
                    list_name, "TV", match.tmdb_id, title=show_title, when=row.added_at
                )
            else:
                builder.set_status(
                    "TV", match.tmdb_id, "PLANNED", title=show_title, when=row.added_at
                )
            continue
        media_type = "TV" if match.kind == "TV" else "MOVIE"
        if imdb_file.kind == "ratings":
            builder.set_status(
                media_type,
                match.tmdb_id,
                "WATCHED",
                title=title,
                when=row.rated_at,
                rating=row.rating,
                release=_release(row.year),
            )
        elif into_list:
            builder.add_list_item(
                list_name, media_type, match.tmdb_id, title=title, when=row.added_at
            )
        else:
            builder.set_status(
                media_type,
                match.tmdb_id,
                "PLANNED",
                title=title,
                when=row.added_at,
                rating=row.rating,
                release=_release(row.year),
            )

    try:
        external = builder.finish()
    except ExternalImportError:
        raise ExternalImportError(
            "IMDb dosyasındaki yapımların hiçbiri TMDb'de eşleşmedi"
        ) from None
    return ImdbImport(
        external=external,
        kind=imdb_file.kind,
        unmatched=unmatched,
        suggested_list_name=f"IMDb: {imdb_file.name}",
    )
