"""Dated episodes still to come for the TV shows a user follows.

Reading the schedule is offline: it uses the episodes already saved locally and
a small ``upcoming`` section kept in each show's metadata. A separate refresh
asks TMDb, at most once a day per show, for the next episode to air and the
season it belongs to.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import (
    Episode,
    EpisodeProgress,
    MediaItem,
    MediaType,
    Season,
    TrackingStatus,
    UserMedia,
)
from izlek.services.metadata_freshness import METADATA_MAX_AGE
from izlek.services.tv_detail import store_season_detail
from izlek.tmdb.client import AuthenticationError, NetworkError, TmdbClient, TMDbError

UPCOMING_KEY = "upcoming"
RANGE_CHOICES = (7, 30, 90)
# TMDb statuses after which no new episodes are expected.
FINISHED_STATUSES = frozenset({"Ended", "Canceled"})
CONTINUING_STATUSES = frozenset({"Returning Series", "In Production", "Planned"})


@dataclass(frozen=True)
class UpcomingEpisode:
    tmdb_id: int
    title: str
    poster_path: str
    season_number: int
    episode_number: int
    episode_title: str
    air_date: date
    days_until: int
    premiere: bool
    finale: bool
    behind: int
    started: bool
    provider: str


@dataclass(frozen=True)
class AnnouncedShow:
    """A continuing show with no dated episode yet."""

    tmdb_id: int
    title: str
    season_number: int


@dataclass(frozen=True)
class UpcomingSchedule:
    episodes: list[UpcomingEpisode]
    announced: list[AnnouncedShow]
    checked_at: datetime | None


@dataclass
class _Show:
    media: MediaItem
    user: UserMedia
    episodes: dict[tuple[int, int], tuple[date | None, bool, str]]


def _naive_utc(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def _parse_date(value: object) -> date | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return _naive_utc(datetime.fromisoformat(value))
    except ValueError:
        return None


def _section(media: MediaItem) -> dict:
    blob = media.metadata_json or {}
    section = blob.get(UPCOMING_KEY)
    return section if isinstance(section, dict) else {}


def show_status(media: MediaItem) -> str:
    """Newest known TMDb status: the upcoming check, else the saved detail."""
    status = _section(media).get("status")
    if isinstance(status, str) and status:
        return status
    detail = (media.metadata_json or {}).get("detail")
    if isinstance(detail, dict) and isinstance(detail.get("status"), str):
        return detail["status"]
    return ""


def _season_sizes(media: MediaItem) -> dict[int, int]:
    """Episode counts per season, from the upcoming check or the saved detail."""
    sizes: dict[int, int] = {}
    detail = (media.metadata_json or {}).get("detail")
    sources = [_section(media).get("seasons")]
    if isinstance(detail, dict):
        sources.append(detail.get("seasons"))
    for source in reversed(sources):
        if not isinstance(source, list):
            continue
        for entry in source:
            if not isinstance(entry, dict):
                continue
            number = entry.get("season_number")
            count = entry.get("episode_count")
            if isinstance(number, int) and isinstance(count, int):
                sizes[number] = count
    return sizes


def _provider(media: MediaItem, region: str) -> str:
    providers = (media.metadata_json or {}).get("providers")
    if not isinstance(providers, dict) or not region:
        return ""
    results = providers.get("results")
    entry = results.get(region) if isinstance(results, dict) else None
    if not isinstance(entry, dict):
        return ""
    for key in ("flatrate", "free", "ads"):
        rows = entry.get(key)
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and row.get("provider_name"):
                    return str(row["provider_name"])
    return ""


class UpcomingEpisodesService:
    """Build the upcoming list offline and refresh it from TMDb on request."""

    def __init__(self, session_factory: sessionmaker[Session] | None = None) -> None:
        self._factory = session_factory
        self._owned_engine: Engine | None = None

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    def close(self) -> None:
        if self._owned_engine is not None:
            self._owned_engine.dispose()

    @staticmethod
    def _followed(session: Session, include_planned: bool) -> list[tuple]:
        statuses = [TrackingStatus.WATCHING, TrackingStatus.WATCHED]
        if include_planned:
            statuses.append(TrackingStatus.PLANNED)
        query = (
            select(MediaItem, UserMedia)
            .join(UserMedia, UserMedia.media_id == MediaItem.id)
            .where(
                MediaItem.media_type == MediaType.TV,
                UserMedia.status.in_(statuses),
                UserMedia.dismissed.is_(False),
            )
            .order_by(MediaItem.id)
        )
        return list(session.execute(query))

    def _shows(self, session: Session, include_planned: bool) -> list[_Show]:
        shows = {
            media.id: _Show(media, user, {})
            for media, user in self._followed(session, include_planned)
        }
        if not shows:
            return []
        rows = session.execute(
            select(Season.media_id, Season.season_number, Episode, EpisodeProgress)
            .join(Episode, Episode.season_id == Season.id)
            .outerjoin(EpisodeProgress, EpisodeProgress.episode_id == Episode.id)
            .where(Season.media_id.in_(shows), Season.season_number > 0)
        )
        for media_id, season_number, episode, progress in rows:
            shows[media_id].episodes[(season_number, episode.episode_number)] = (
                episode.air_date,
                bool(progress and progress.watched),
                episode.name or "",
            )
        return list(shows.values())

    def schedule(
        self,
        *,
        days: int = 30,
        include_planned: bool = False,
        today: date | None = None,
        region: str = "",
    ) -> UpcomingSchedule:
        """Episodes airing from today for ``days`` days, soonest first."""
        current = today or date.today()
        end = current + timedelta(days=max(1, days))
        episodes: list[UpcomingEpisode] = []
        announced: list[AnnouncedShow] = []
        checked: list[datetime] = []
        with self._sessions()() as session:
            for show in self._shows(session, include_planned):
                media = show.media
                section = _section(media)
                stamp = _parse_time(section.get("checked_at"))
                if stamp is not None:
                    checked.append(stamp)
                known = dict(show.episodes)
                upcoming_next = section.get("next")
                if isinstance(upcoming_next, dict):
                    key = (
                        upcoming_next.get("season_number"),
                        upcoming_next.get("episode_number"),
                    )
                    aired = _parse_date(upcoming_next.get("air_date"))
                    if (
                        all(isinstance(part, int) for part in key)
                        and key[0] > 0
                        and key not in known
                    ):
                        name = str(upcoming_next.get("name") or "")
                        known[key] = (aired, False, name)
                started = show.user.status != TrackingStatus.PLANNED or any(
                    watched for _, watched, _ in known.values()
                )
                # Only shows with episode progress can be "behind"; a show
                # marked watched as a whole has no per-episode record.
                behind = (
                    sum(
                        1
                        for aired, watched, _ in known.values()
                        if not watched and aired is not None and aired < current
                    )
                    if any(watched for _, watched, _ in known.values())
                    else 0
                )
                finales = {
                    tuple(item)
                    for item in section.get("finales", [])
                    if isinstance(item, list) and len(item) == 2
                }
                sizes = _season_sizes(media)
                provider = _provider(media, region)
                has_future = False
                for (season_number, episode_number), (aired, watched, name) in sorted(
                    known.items()
                ):
                    if aired is None or aired < current:
                        continue
                    has_future = True
                    if aired >= end or watched:
                        continue
                    size = sizes.get(season_number, 0)
                    episodes.append(
                        UpcomingEpisode(
                            tmdb_id=media.tmdb_id,
                            title=media.original_title,
                            poster_path=media.poster_path or "",
                            season_number=season_number,
                            episode_number=episode_number,
                            episode_title=name,
                            air_date=aired,
                            days_until=(aired - current).days,
                            premiere=episode_number == 1,
                            finale=(season_number, episode_number) in finales
                            or (size > 1 and episode_number == size),
                            behind=behind,
                            started=started,
                            provider=provider,
                        )
                    )
                if not has_future and show_status(media) in CONTINUING_STATUSES:
                    seen = [
                        number
                        for (number, _), (aired, _, _) in show.episodes.items()
                        if aired is not None and aired < current
                    ]
                    newest = max(seen, default=0)
                    waiting = [number for number in sizes if number > newest]
                    announced.append(
                        AnnouncedShow(
                            tmdb_id=media.tmdb_id,
                            title=media.original_title,
                            season_number=min(waiting, default=0),
                        )
                    )
        episodes.sort(
            key=lambda item: (
                item.air_date,
                item.title.casefold(),
                item.season_number,
                item.episode_number,
            )
        )
        announced.sort(key=lambda item: item.title.casefold())
        return UpcomingSchedule(episodes, announced, max(checked, default=None))

    def needs_refresh(
        self, *, include_planned: bool = False, now: datetime | None = None
    ) -> bool:
        """True when any followed, still-running show is due a daily check."""
        current = _naive_utc(now or datetime.now(UTC))
        with self._sessions()() as session:
            for media, _ in self._followed(session, include_planned):
                if self._due(media, current):
                    return True
        return False

    @staticmethod
    def _due(media: MediaItem, now: datetime) -> bool:
        if show_status(media) in FINISHED_STATUSES:
            return False
        stamp = _parse_time(_section(media).get("checked_at"))
        return stamp is None or not (now - METADATA_MAX_AGE <= stamp <= now)

    def refresh(
        self,
        client: TmdbClient,
        *,
        include_planned: bool = False,
        force: bool = False,
        now: datetime | None = None,
        should_stop: Callable[[], bool] | None = None,
    ) -> int:
        """Ask TMDb about each due show; return how many shows were checked.

        A network failure stops the refresh and is raised so the caller can
        keep showing saved data. Other per-show TMDb errors skip that show.
        """
        current = _naive_utc(now or datetime.now(UTC))
        with self._sessions()() as session:
            due = [
                (media.tmdb_id, media.original_language or "en")
                for media, _ in self._followed(session, include_planned)
                if (force and show_status(media) not in FINISHED_STATUSES)
                or self._due(media, current)
            ]
        checked = 0
        for tmdb_id, language in due:
            if should_stop is not None and should_stop():
                break
            try:
                detail = client.tv(tmdb_id)
                season = None
                upcoming = detail.next_episode_to_air
                if upcoming is not None and upcoming.season_number > 0:
                    season = client.tv_season(
                        tmdb_id, upcoming.season_number, language=language
                    )
            except (AuthenticationError, NetworkError):
                raise
            except TMDbError:
                continue
            self._save(tmdb_id, detail, season, current)
            checked += 1
        return checked

    def _save(self, tmdb_id: int, detail, season, now: datetime) -> None:
        upcoming = detail.next_episode_to_air
        finales = []
        if season is not None:
            finales = [
                [season.season_number, episode.episode_number]
                for episode in season.episodes
                if episode.episode_type == "finale"
            ]
        section = {
            "checked_at": now.isoformat(),
            "status": detail.status,
            "next": (
                {
                    "season_number": upcoming.season_number,
                    "episode_number": upcoming.episode_number,
                    "air_date": upcoming.air_date,
                    "name": upcoming.name,
                }
                if upcoming is not None
                else None
            ),
            "seasons": [
                {
                    "season_number": entry.season_number,
                    "episode_count": entry.episode_count,
                    "air_date": entry.air_date,
                }
                for entry in detail.seasons
            ],
            "finales": finales,
        }
        with self._sessions().begin() as session:
            media = session.scalar(
                select(MediaItem).where(
                    MediaItem.tmdb_id == tmdb_id, MediaItem.media_type == MediaType.TV
                )
            )
            if media is None:
                return
            blob = dict(media.metadata_json or {})
            blob[UPCOMING_KEY] = section
            media.metadata_json = blob
            if season is not None:
                store_season_detail(session, media.id, season.season_number, season)
