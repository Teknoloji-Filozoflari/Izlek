"""Local-only year in review built from watch dates already stored in SQLite."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, tzinfo

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaItem, MediaType, TrackingStatus, UserMedia
from izlek.repositories.local import StatisticsRepository
from izlek.services.statistics import _genres

TOP_SHOWS = 5
TOP_FILMS = 3
TOP_GENRES = 3
CAST_DEPTH = 10
MIN_PERSON_TITLES = 2


@dataclass(frozen=True)
class ShowEntry:
    tmdb_id: int
    title: str
    poster_path: str
    episodes: int
    minutes: int


@dataclass(frozen=True)
class FilmEntry:
    tmdb_id: int
    title: str
    poster_path: str
    rating: int | None
    watched_on: date


@dataclass(frozen=True)
class PersonEntry:
    name: str
    titles: int


@dataclass(frozen=True)
class BusiestDay:
    day: date
    episodes: int
    show_title: str


@dataclass(frozen=True)
class Streak:
    days: int
    start: date
    end: date


@dataclass(frozen=True)
class YearReview:
    """Everything the year page and its share card show for one year."""

    year: int
    movies: int = 0
    episodes: int = 0
    shows: int = 0
    new_shows: int = 0
    movie_minutes: int = 0
    episode_minutes: int = 0
    missing_runtime: int = 0
    month_minutes: list[int] = field(default_factory=lambda: [0] * 12)
    top_shows: list[ShowEntry] = field(default_factory=list)
    top_films: list[FilmEntry] = field(default_factory=list)
    first_film: FilmEntry | None = None
    last_film: FilmEntry | None = None
    genres: list[tuple[str, float]] = field(default_factory=list)
    top_actor: PersonEntry | None = None
    top_director: PersonEntry | None = None
    busiest_day: BusiestDay | None = None
    longest_streak: Streak | None = None
    languages: list[tuple[str, int]] = field(default_factory=list)
    undated_movies: int = 0
    undated_episodes: int = 0

    @property
    def total_minutes(self) -> int:
        return self.movie_minutes + self.episode_minutes

    @property
    def has_activity(self) -> bool:
        return bool(self.movies or self.episodes)


def _local(value: datetime, zone: tzinfo | None) -> datetime:
    """Stored times are naive UTC; group them by the user's own calendar."""
    aware = value if value.tzinfo else value.replace(tzinfo=UTC)
    return aware.astimezone(zone)


def _known(runtime: int | None) -> int:
    return runtime if runtime and runtime > 0 else 0


def _credits(media: MediaItem) -> dict:
    credits = (media.metadata_json or {}).get("credits")
    return credits if isinstance(credits, dict) else {}


def _top_person(counter: Counter[str]) -> PersonEntry | None:
    if not counter:
        return None
    name, titles = sorted(counter.items(), key=lambda item: (-item[1], item[0]))[0]
    return PersonEntry(name, titles) if titles >= MIN_PERSON_TITLES else None


def _longest_streak(days: set[date]) -> Streak | None:
    best: Streak | None = None
    for day in sorted(days):
        if day - timedelta(days=1) in days:
            continue
        end = day
        while end + timedelta(days=1) in days:
            end += timedelta(days=1)
        length = (end - day).days + 1
        if length >= 2 and (best is None or length > best.days):
            best = Streak(length, day, end)
    return best


class YearReviewService:
    """Summarize one calendar year of viewing without any network request."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        *,
        zone: tzinfo | None = None,
    ) -> None:
        self._factory = session_factory
        self._owned_engine: Engine | None = None
        self._zone = zone

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    def _read(self) -> tuple[list, list]:
        with self._sessions()() as session:
            repository = StatisticsRepository(session)
            tracked = [
                (media, user)
                for media, user in repository.media_with_tracking()
                if not user.dismissed
            ]
            activity = repository.watched_episode_activity()
            session.expunge_all()
        return tracked, activity

    def years(self, *, today: date | None = None) -> list[int]:
        """Years that have dated activity, newest first, always with this year."""
        current = (today or date.today()).year
        tracked, activity = self._read()
        found = {current}
        for media, user in tracked:
            if _watched_movie(media, user) and user.watched_at:
                found.add(_local(user.watched_at, self._zone).year)
        for _, _, _, progress in activity:
            if progress.watched_at:
                found.add(_local(progress.watched_at, self._zone).year)
        return sorted((year for year in found if year <= current), reverse=True)

    @staticmethod
    def featured_year(today: date | None = None) -> int:
        """In January the year that just ended is still the one worth showing."""
        today = today or date.today()
        return today.year - 1 if today.month == 1 else today.year

    def review(self, year: int) -> YearReview:
        tracked, activity = self._read()
        zone = self._zone

        films: list[FilmEntry] = []
        undated_movies = 0
        movie_minutes = 0
        missing = 0
        months = [0] * 12
        day_episodes: dict[date, Counter[str]] = defaultdict(Counter)
        active_days: set[date] = set()
        languages: Counter[str] = Counter()
        genre_titles: Counter[str] = Counter()
        actors: Counter[str] = Counter()
        directors: Counter[str] = Counter()
        counted_media: dict[int, MediaItem] = {}

        for media, user in tracked:
            if not _watched_movie(media, user):
                continue
            if user.watched_at is None:
                undated_movies += 1
                continue
            when = _local(user.watched_at, zone)
            if when.year != year:
                continue
            runtime = _known(media.runtime)
            missing += not runtime
            movie_minutes += runtime
            months[when.month - 1] += runtime
            active_days.add(when.date())
            films.append(
                FilmEntry(
                    media.tmdb_id,
                    media.original_title,
                    media.poster_path or "",
                    user.personal_rating,
                    when.date(),
                )
            )
            counted_media[media.id] = media
            directors.update(
                {
                    member.get("name")
                    for member in _credits(media).get("crew", [])
                    if isinstance(member, dict)
                    and member.get("job") == "Director"
                    and member.get("name")
                }
            )

        shows: dict[int, dict] = {}
        first_seen: dict[int, date] = {}
        undated_shows: set[int] = set()
        undated_episodes = 0
        episode_minutes = 0
        episodes = 0
        for media, _season, episode, progress in activity:
            if progress.watched_at is None:
                undated_episodes += 1
                undated_shows.add(media.id)
                continue
            when = _local(progress.watched_at, zone)
            day = when.date()
            if media.id not in first_seen or day < first_seen[media.id]:
                first_seen[media.id] = day
            if when.year != year:
                continue
            runtime = _known(episode.runtime)
            missing += not runtime
            episode_minutes += runtime
            episodes += 1
            months[when.month - 1] += runtime
            active_days.add(day)
            day_episodes[day][media.original_title] += 1
            entry = shows.setdefault(
                media.id,
                {"media": media, "episodes": 0, "minutes": 0},
            )
            entry["episodes"] += 1
            entry["minutes"] += runtime
            counted_media[media.id] = media

        for media in counted_media.values():
            if media.original_language:
                languages[media.original_language] += 1
            genre_titles.update(set(_genres(media)))
            actors.update(
                {
                    member.get("name")
                    for member in _credits(media).get("cast", [])
                    if isinstance(member, dict)
                    and member.get("name")
                    and int(member.get("order") or 0) < CAST_DEPTH
                }
            )

        top_shows = [
            ShowEntry(
                entry["media"].tmdb_id,
                entry["media"].original_title,
                entry["media"].poster_path or "",
                entry["episodes"],
                entry["minutes"],
            )
            for entry in sorted(
                shows.values(),
                key=lambda item: (
                    -item["minutes"],
                    -item["episodes"],
                    item["media"].original_title.casefold(),
                ),
            )[:TOP_SHOWS]
        ]
        rated = sorted(
            (film for film in films if film.rating),
            key=lambda film: (-(film.rating or 0), film.watched_on, film.title),
        )
        ordered = sorted(films, key=lambda film: (film.watched_on, film.title))
        genre_total = sum(genre_titles.values())
        busiest = None
        if day_episodes:
            day, counter = max(
                day_episodes.items(),
                key=lambda item: (sum(item[1].values()), -item[0].toordinal()),
            )
            count = sum(counter.values())
            if count >= 2:
                title = sorted(counter.items(), key=lambda item: (-item[1], item[0]))
                busiest = BusiestDay(day, count, title[0][0])

        return YearReview(
            year=year,
            movies=len(films),
            episodes=episodes,
            shows=len(shows),
            new_shows=sum(
                1
                for media_id in shows
                if first_seen[media_id].year == year
                and media_id not in undated_shows
            ),
            movie_minutes=movie_minutes,
            episode_minutes=episode_minutes,
            missing_runtime=missing,
            month_minutes=months,
            top_shows=top_shows,
            top_films=rated[:TOP_FILMS],
            first_film=ordered[0] if ordered else None,
            last_film=ordered[-1] if len(ordered) > 1 else None,
            genres=[
                (name, count / genre_total)
                for name, count in sorted(
                    genre_titles.items(),
                    key=lambda item: (-item[1], item[0].casefold()),
                )[:TOP_GENRES]
            ],
            top_actor=_top_person(actors),
            top_director=_top_person(directors),
            busiest_day=busiest,
            longest_streak=_longest_streak(active_days),
            languages=sorted(languages.items(), key=lambda item: (-item[1], item[0])),
            undated_movies=undated_movies,
            undated_episodes=undated_episodes,
        )

    def close(self) -> None:
        if self._owned_engine is not None:
            self._owned_engine.dispose()


def _watched_movie(media: MediaItem, user: UserMedia) -> bool:
    return media.media_type == MediaType.MOVIE and user.status == TrackingStatus.WATCHED
