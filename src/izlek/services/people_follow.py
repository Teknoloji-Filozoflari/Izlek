"""Follow actors and directors and see what of theirs is new or unwatched.

Filmographies come from TMDb and are saved in ``followed_person.credits``
with the language they were fetched in. Watched state always comes from the
library, so marking a film watched elsewhere shows up here at once.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import (
    FollowedPerson,
    MediaItem,
    MediaType,
    TrackingStatus,
    UserMedia,
    utc_now,
)
from izlek.i18n import tmdb_language
from izlek.repositories.local import MediaRepository, UserMediaRepository
from izlek.services.quick_library import QuickLibraryService
from izlek.tmdb.client import TmdbClient

ROLES = ("actor", "director")
CREDITS_TTL = timedelta(days=3)
SYNC_LIMIT = 25
NEWS_PAST = timedelta(days=90)
NEWS_AHEAD = timedelta(days=365)
NEWS_LIMIT = 20
SUGGESTION_MIN_TITLES = 3
SUGGESTION_LIMIT = 12
MAIN_CAST = 8
# Talk shows, news and reality TV list guests as cast; they are not roles.
_SKIPPED_TV_GENRES = frozenset({10763, 10764, 10767})
_SELF_ROLES = ("self", "himself", "herself", "themselves")


def _parse_date(raw: Any) -> date | None:
    if isinstance(raw, date):
        return raw
    try:
        return date.fromisoformat(str(raw)[:10]) if raw else None
    except ValueError:
        return None


def _is_self_role(character: str) -> bool:
    value = character.strip().casefold()
    return any(
        value == word or value.startswith(f"{word} ") or value.startswith(f"{word} (")
        for word in _SELF_ROLES
    )


def pick_works(movie_credits: Any, tv_credits: Any, role: str) -> list[dict]:
    """Choose the works that belong on a person's page.

    Actors keep acting roles without talk-show guest spots or playing
    themselves; directors keep films and episodes they directed. Entries
    with neither a date nor a poster are usually placeholders and are left out.
    """
    if role not in ROLES:
        raise ValueError("Geçersiz kişi rolü")
    rows: dict[tuple[str, int], dict] = {}

    def add(kind: str, item: Any, title: str, release: str | None) -> None:
        if not release and not item.poster_path:
            return
        rows.setdefault((kind, item.id), {
            "kind": kind,
            "id": item.id,
            "title": title,
            "poster_path": item.poster_path or "",
            "date": release or "",
            "votes": item.vote_count,
        })

    if role == "actor":
        for item in movie_credits.cast:
            if not _is_self_role(item.character):
                add("movie", item, item.title, item.release_date)
        for item in tv_credits.cast:
            if _SKIPPED_TV_GENRES.intersection(item.genre_ids):
                continue
            if not _is_self_role(item.character):
                add("tv", item, item.name, item.first_air_date)
    else:
        for item in movie_credits.crew:
            if item.job == "Director":
                add("movie", item, item.title, item.release_date)
        for item in tv_credits.crew:
            if item.job == "Director":
                add("tv", item, item.name, item.first_air_date)
    return sorted(
        rows.values(), key=lambda row: (row["date"] or "9999", row["id"]), reverse=True
    )


@dataclass(frozen=True)
class Work:
    kind: str
    tmdb_id: int
    title: str
    poster_path: str
    release: date | None
    status: str
    upcoming: bool

    @property
    def watched(self) -> bool:
        return self.status == TrackingStatus.WATCHED.value

    @property
    def saved(self) -> bool:
        return bool(self.status)

    @property
    def key(self) -> str:
        return f"{self.kind}:{self.tmdb_id}"


@dataclass(frozen=True)
class Person:
    tmdb_id: int
    name: str
    role: str
    profile_path: str
    works: tuple[Work, ...]
    synced: bool

    @property
    def released(self) -> tuple[Work, ...]:
        return tuple(work for work in self.works if not work.upcoming)

    @property
    def watched_count(self) -> int:
        return sum(1 for work in self.released if work.watched)

    @property
    def upcoming(self) -> tuple[Work, ...]:
        return tuple(sorted(
            (work for work in self.works if work.upcoming),
            key=lambda work: (work.release is None, work.release or date.max),
        ))

    @property
    def latest_unwatched(self) -> Work | None:
        """The newest released work the user has not watched yet."""
        return next((work for work in self.released if not work.watched), None)


@dataclass(frozen=True)
class NewsItem:
    work: Work
    people: tuple[str, ...]


@dataclass(frozen=True)
class Suggestion:
    tmdb_id: int
    name: str
    role: str
    profile_path: str
    titles: tuple[str, ...]

    @property
    def count(self) -> int:
        return len(self.titles)


@dataclass(frozen=True)
class PeopleOverview:
    followed: tuple[Person, ...]
    news: tuple[NewsItem, ...]
    suggestions: tuple[Suggestion, ...]


class FollowedPeopleService:
    """Read and change followed people; TMDb is only used by ``sync``."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        *,
        language: Callable[[], str] | None = None,
    ) -> None:
        self._factory = session_factory
        self._owned_engine: Engine | None = None
        self._language = language or tmdb_language

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    # Following -----------------------------------------------------------

    def follow(
        self, tmdb_id: int, name: str, role: str, profile_path: str = ""
    ) -> None:
        name = " ".join(str(name).split())
        if tmdb_id <= 0 or not name:
            raise ValueError("Geçersiz kişi")
        if role not in ROLES:
            raise ValueError("Geçersiz kişi rolü")
        with self._sessions().begin() as session:
            person = session.get(FollowedPerson, tmdb_id)
            if person is None:
                session.add(FollowedPerson(
                    tmdb_id=tmdb_id,
                    name=name,
                    role=role,
                    profile_path=profile_path or None,
                ))
                return
            if person.role != role:
                # The other role has other works; fetch them again.
                person.role = role
                person.credits = None
                person.credits_synced_at = None
            if profile_path and not person.profile_path:
                person.profile_path = profile_path

    def unfollow(self, tmdb_id: int) -> None:
        with self._sessions().begin() as session:
            person = session.get(FollowedPerson, tmdb_id)
            if person is not None:
                session.delete(person)

    def followed_ids(self) -> set[int]:
        with self._sessions()() as session:
            return set(session.scalars(select(FollowedPerson.tmdb_id)))

    # Reading -------------------------------------------------------------

    def overview(self, *, today: date | None = None) -> PeopleOverview:
        today = today or date.today()
        with self._sessions()() as session:
            statuses = _library_statuses(session)
            rows = list(session.scalars(
                select(FollowedPerson).order_by(
                    FollowedPerson.followed_at.desc(), FollowedPerson.tmdb_id.desc()
                )
            ))
            followed = tuple(_person(row, statuses, today) for row in rows)
            suggestions = _suggestions(session, {row.tmdb_id for row in rows})
        return PeopleOverview(followed, _news(followed, today), suggestions)

    # Syncing -------------------------------------------------------------

    def needs_sync(self, *, now: datetime | None = None) -> bool:
        return bool(self._due(now or utc_now(), force=False))

    def _due(self, now: datetime, *, force: bool) -> list[int]:
        language = self._language()
        with self._sessions()() as session:
            rows = list(session.scalars(
                select(FollowedPerson).order_by(FollowedPerson.followed_at)
            ))
        due = [
            row.tmdb_id for row in rows
            if force
            or row.credits_synced_at is None
            or now - row.credits_synced_at > CREDITS_TTL
            or (row.credits or {}).get("language") != language
        ]
        return due[:SYNC_LIMIT]

    def sync(
        self,
        client: TmdbClient,
        *,
        force: bool = False,
        should_stop: Callable[[], bool] = lambda: False,
        now: datetime | None = None,
    ) -> int:
        """Fetch filmographies that are missing, old or in another language.

        Network errors stop the run and keep what was saved before them.
        """
        moment = now or utc_now()
        language = self._language()
        updated = 0
        for tmdb_id in self._due(moment, force=force):
            if should_stop():
                break
            with self._sessions()() as session:
                row = session.get(FollowedPerson, tmdb_id)
                if row is None:
                    continue
                role = row.role
                needs_profile = not row.profile_path
            works = pick_works(
                client.person_movie_credits(tmdb_id),
                client.person_tv_credits(tmdb_id),
                role,
            )
            profile = client.person(tmdb_id).profile_path if needs_profile else None
            with self._sessions().begin() as session:
                row = session.get(FollowedPerson, tmdb_id)
                if row is None or row.role != role:
                    continue
                row.credits = {"language": language, "works": works}
                row.credits_synced_at = moment
                if profile:
                    row.profile_path = profile
            updated += 1
        return updated

    # Library actions -----------------------------------------------------

    def set_watched(
        self, kind: str, tmdb_id: int, watched: bool, fallback: dict | None = None
    ) -> None:
        """Mark a film watched, or move it back to the watchlist.

        A film that is not saved yet is saved first from the row's data.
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

    def add_to_watchlist(self, summary: dict) -> None:
        QuickLibraryService(self._sessions()).add(summary)

    def close(self) -> None:
        if self._owned_engine is not None:
            self._owned_engine.dispose()
            self._owned_engine = None
            self._factory = None


def _library_statuses(session: Session) -> dict[tuple[str, int], str]:
    rows = session.execute(
        select(MediaItem.media_type, MediaItem.tmdb_id, UserMedia.status)
        .join(UserMedia, UserMedia.media_id == MediaItem.id)
        .where(UserMedia.status.is_not(None))
    )
    return {
        (media_type.value.lower(), tmdb_id): status.value
        for media_type, tmdb_id, status in rows
    }


def _person(
    row: FollowedPerson, statuses: dict[tuple[str, int], str], today: date
) -> Person:
    works = []
    for item in (row.credits or {}).get("works") or []:
        try:
            kind = str(item["kind"])
            tmdb_id = int(item["id"])
        except (KeyError, TypeError, ValueError):
            continue
        release = _parse_date(item.get("date"))
        status = statuses.get((kind, tmdb_id), "")
        works.append(Work(
            kind=kind,
            tmdb_id=tmdb_id,
            title=str(item.get("title") or ""),
            poster_path=str(item.get("poster_path") or ""),
            release=release,
            status=status,
            upcoming=(release is None or release > today)
            and status != TrackingStatus.WATCHED.value,
        ))
    return Person(
        tmdb_id=row.tmdb_id,
        name=row.name,
        role=row.role,
        profile_path=row.profile_path or "",
        works=tuple(works),
        synced=row.credits_synced_at is not None,
    )


def _news(followed: tuple[Person, ...], today: date) -> tuple[NewsItem, ...]:
    """Dated works that are coming soon or came out lately, not yet saved."""
    found: dict[str, tuple[Work, list[str]]] = {}
    for person in followed:
        for work in person.works:
            if work.saved or work.release is None:
                continue
            if not today - NEWS_PAST <= work.release <= today + NEWS_AHEAD:
                continue
            entry = found.setdefault(work.key, (work, []))
            if person.name not in entry[1]:
                entry[1].append(person.name)
    coming = sorted(
        (item for item in found.values() if item[0].release > today),
        key=lambda item: item[0].release,
    )
    recent = sorted(
        (item for item in found.values() if item[0].release <= today),
        key=lambda item: item[0].release,
        reverse=True,
    )
    return tuple(
        NewsItem(work, tuple(names)) for work, names in (*coming, *recent)
    )[:NEWS_LIMIT]


def _suggestions(session: Session, followed: set[int]) -> tuple[Suggestion, ...]:
    """People who appear in at least three titles the user has watched.

    Only credits already saved with library items are used, so this never
    asks TMDb for anything.
    """
    titles: dict[int, list[str]] = defaultdict(list)
    names: dict[int, str] = {}
    profiles: dict[int, str] = {}
    directing: dict[int, int] = defaultdict(int)
    rows = session.execute(
        select(MediaItem, UserMedia)
        .join(UserMedia, UserMedia.media_id == MediaItem.id)
        .where(UserMedia.status.in_((TrackingStatus.WATCHED, TrackingStatus.WATCHING)))
    )
    for media, user in rows:
        is_movie = media.media_type == MediaType.MOVIE
        if is_movie and user.status != TrackingStatus.WATCHED:
            continue
        credits = (media.metadata_json or {}).get("credits") or {}
        title = _title(media)
        seen: set[int] = set()
        for member in credits.get("crew") or []:
            if not isinstance(member, dict) or member.get("job") != "Director":
                continue
            person_id = _person_id(member)
            if person_id and person_id not in seen:
                seen.add(person_id)
                directing[person_id] += 1
                _remember(person_id, member, title, titles, names, profiles)
        for member in credits.get("cast") or []:
            if not isinstance(member, dict) or member.get("order", 0) >= MAIN_CAST:
                continue
            person_id = _person_id(member)
            if person_id and person_id not in seen:
                seen.add(person_id)
                _remember(person_id, member, title, titles, names, profiles)
    picks = [
        Suggestion(
            tmdb_id=person_id,
            name=names[person_id],
            role="director" if directing[person_id] * 2 >= len(found) else "actor",
            profile_path=profiles.get(person_id, ""),
            titles=tuple(found),
        )
        for person_id, found in titles.items()
        if len(found) >= SUGGESTION_MIN_TITLES and person_id not in followed
    ]
    picks.sort(key=lambda item: (-item.count, item.name.casefold()))
    return tuple(picks[:SUGGESTION_LIMIT])


def _title(media: MediaItem) -> str:
    detail = (media.metadata_json or {}).get("detail") or {}
    return str(detail.get("title") or detail.get("name") or media.original_title)


def _person_id(member: dict) -> int:
    try:
        return int(member.get("id") or 0)
    except (TypeError, ValueError):
        return 0


def _remember(
    person_id: int,
    member: dict,
    title: str,
    titles: dict[int, list[str]],
    names: dict[int, str],
    profiles: dict[int, str],
) -> None:
    titles[person_id].append(title)
    names.setdefault(person_id, str(member.get("name") or ""))
    if member.get("profile_path") and person_id not in profiles:
        profiles[person_id] = str(member["profile_path"])
