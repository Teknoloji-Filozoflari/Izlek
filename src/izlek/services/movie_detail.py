"""Movie metadata and local tracking transactions."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from threading import Lock
from typing import Any, TypeVar

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaType, TrackingStatus, utc_now
from izlek.i18n import t, tmdb_language
from izlek.metadata.catalog import normalize_watch_region
from izlek.metadata.registry import MetadataClientRegistry
from izlek.repositories.local import (
    CustomListRepository,
    MediaRepository,
    UserMediaRepository,
)
from izlek.services.custom_lists import CustomListsService
from izlek.services.franchises import FranchiseService
from izlek.services.metadata_enrichment import enrich_detail
from izlek.services.metadata_freshness import metadata_is_fresh
from izlek.services.metadata_retention import merge_remote_metadata
from izlek.services.provider_presentation import present_providers
from izlek.tmdb.client import NetworkError, TmdbClient, TMDbError
from izlek.tmdb.models import (
    MovieCredits,
    MovieDetail,
    MovieSearchResults,
    MovieVideos,
    TvDetail,
)

_Detail = TypeVar("_Detail", MovieDetail, TvDetail)

_OPTIONAL = (
    ("credits", "movie_credits"),
    ("videos", "movie_videos"),
    ("similar", "movie_similar"),
    ("recommendations", "movie_recommendations"),
    ("providers", "movie_watch_providers"),
)


def _date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def _trailer_url(videos: MovieVideos | None, language: str = "") -> str:
    """Pick a YouTube trailer: UI language first, then official, then any."""
    if videos is None:
        return ""
    choices = [
        video for video in videos.results
        if video.site == "YouTube" and video.type == "Trailer"
        and video.key.replace("-", "").replace("_", "").isalnum()
    ]
    if not choices:
        return ""
    primary = (language or tmdb_language()).split("-", 1)[0].lower()
    localized = [video for video in choices if video.iso_639_1 == primary]
    pool = localized or choices
    selected = next((video for video in pool if video.official), pool[0])
    return "https://www.youtube.com/watch?v=" + selected.key


def with_overview_fallback(
    detail: _Detail, fetch: Callable[..., _Detail], language: str
) -> _Detail:
    """Fill an empty localized overview from TMDb's English record.

    TMDb returns an empty ``overview`` when no translation exists for the
    requested language; one extra request keeps the detail page useful.
    """
    if (detail.overview or "").strip():
        return detail
    if (language or "").lower().startswith("en"):
        return detail
    try:
        english = fetch(detail.id, language="en-US")
    except TMDbError:
        return detail
    if not (english.overview or "").strip():
        return detail
    return detail.model_copy(update={"overview": english.overview})


class MovieDetailService:
    """Keep remote movie metadata separate from durable personal state."""

    def __init__(
        self,
        client: TmdbClient,
        session_factory: sessionmaker[Session] | None = None,
        *,
        watch_region: str | Callable[[], str] = "TR",
        metadata_registry: MetadataClientRegistry | None = None,
    ) -> None:
        self.client = client
        self._factory = session_factory
        self._owned_engine: Engine | None = None
        self._session_lock = Lock()
        self._watch_region = watch_region
        self.metadata_registry = metadata_registry

    def watch_provider_region(self) -> str:
        if callable(self._watch_region):
            value = self._watch_region()
        else:
            value = self._watch_region
        return normalize_watch_region(value)

    def _sessions(self) -> sessionmaker[Session]:
        with self._session_lock:
            if self._factory is None:
                self._owned_engine = initialize_database()
                self._factory = create_session_factory(self._owned_engine)
        return self._factory

    def close(self) -> None:
        """Dispose the database connection only when this service opened it."""
        if self._owned_engine is not None:
            self._owned_engine.dispose()

    def load(self, movie_id: int) -> dict[str, Any]:
        """Fetch movie sections concurrently and persist successful metadata."""
        try:
            with ThreadPoolExecutor(max_workers=6) as executor:
                main = executor.submit(self.client.movie, movie_id)
                extras = {
                    name: executor.submit(getattr(self.client, method), movie_id)
                    for name, method in _OPTIONAL
                }
                detail = with_overview_fallback(
                    main.result(), self.client.movie, self.client.language
                )
                extra_data: dict[str, Any] = {}
                for name, future in extras.items():
                    try:
                        extra_data[name] = future.result().model_dump(mode="json")
                    except TMDbError:
                        pass
        except NetworkError:
            cached = self.cached(movie_id)
            if cached is not None:
                return cached
            raise
        blob = {"detail": detail.model_dump(mode="json"), **extra_data}
        sessions = self._sessions()
        with sessions.begin() as session:
            repo = MediaRepository(session)
            existing = repo.get_by_tmdb(movie_id, MediaType.MOVIE)
            synced_at = utc_now()
            blob = merge_remote_metadata(existing, blob, synced_at)
            repo.upsert(
                movie_id,
                MediaType.MOVIE,
                detail.original_title,
                original_language=detail.original_language,
                overview=detail.overview,
                poster_path=detail.poster_path,
                backdrop_path=detail.backdrop_path,
                release_date=_date(detail.release_date),
                runtime=detail.runtime,
                metadata_json=blob,
                last_synced_at=synced_at,
            )
        self._refresh_collection(detail)
        presented = self.cached(movie_id) or {}
        enriched = enrich_detail(
            presented,
            media_type="movie",
            tmdb_id=movie_id,
            client=self.client,
            registry=self.metadata_registry,
            title=presented.get("title") or "",
            year=presented.get("year") or "",
        )
        enrichment = {
            key: enriched[key]
            for key in (
                "imdbId", "imdbRating", "imdbVotes", "traktRating", "traktVotes",
            )
            if enriched.get(key) not in (None, "")
        }
        if enrichment:
            with sessions.begin() as session:
                item = MediaRepository(session).get_by_tmdb(movie_id, MediaType.MOVIE)
                if item is not None:
                    blob = dict(item.metadata_json or {})
                    blob["enrichment"] = enrichment
                    item.metadata_json = blob
            for key, value in enrichment.items():
                enriched[key] = value
        return enriched

    def needs_refresh(self, movie_id: int, *, now: datetime | None = None) -> bool:
        """Check the saved timestamp without making a network request."""
        with self._sessions()() as session:
            item = MediaRepository(session).get_by_tmdb(movie_id, MediaType.MOVIE)
            return item is None or not metadata_is_fresh(
                item.last_synced_at, now=now
            )

    def cached(self, movie_id: int) -> dict[str, Any] | None:
        """Read the last saved movie detail and local user state."""
        sessions = self._sessions()
        with sessions() as session:
            item = MediaRepository(session).get_by_tmdb(movie_id, MediaType.MOVIE)
            if item is None:
                return None
            user = UserMediaRepository(session).get(item.id)
            lists = CustomListRepository(session).list_all()
            list_repo = CustomListRepository(session)
            selected = list_repo.list_names_for_media(item.id)
            state = {
                "status": user.status.value if user and user.status else "",
                "favorite": bool(user.favorite) if user else False,
                "watchedAt": (
                    user.watched_at.replace(microsecond=0).isoformat() + "Z"
                    if user and user.watched_at
                    else ""
                ),
                "rewatchCount": int(user.rewatch_count or 0) if user else 0,
                "lists": selected,
                "availableLists": [entry.name for entry in lists],
            }
            if not (item.metadata_json or {}).get("detail"):
                return {
                    "id": item.tmdb_id,
                    "title": item.original_title,
                    "year": "",
                    "runtime": 0,
                    "genres": [],
                    "score": 0,
                    "overview": "",
                    "posterPath": "",
                    "backdropPath": "",
                    "poster": "",
                    "backdrop": "",
                    "collectionId": 0,
                    "collectionName": "",
                    "cast": [],
                    "directors": [],
                    "directorPeople": [],
                    "companies": [],
                    "countries": [],
                    "providers": {},
                    "providerLink": "",
                    "trailerUrl": "",
                    "similar": [],
                    "recommendations": [],
                    "metadataExpired": True,
                    "seriesProgress": {},
                    **state,
                }
            excluded = (
                MediaRepository(session).recommendation_excluded_ids(
                    MediaType.MOVIE
                )
                if any(item.metadata_json.get(key)
                       for key in ("similar", "recommendations")) else set()
            )
            presented = self._presentation(item.metadata_json, state, excluded)
            enrichment = (item.metadata_json or {}).get("enrichment") or {}
            if isinstance(enrichment, dict):
                for key in (
                    "imdbId", "imdbRating", "imdbVotes", "traktRating", "traktVotes",
                ):
                    value = enrichment.get(key)
                    if value not in (None, ""):
                        presented[key] = value
        presented["seriesProgress"] = self._series_progress(
            int(presented.get("collectionId") or 0)
        )
        return presented

    def _franchises(self) -> FranchiseService:
        return FranchiseService(self._sessions())

    def _refresh_collection(self, detail: MovieDetail) -> None:
        """Keep the movie's series fresh for the strip; failures are ignored."""
        membership = detail.belongs_to_collection
        if membership is None:
            return
        franchises = self._franchises()
        if franchises.collection_is_fresh(membership.id):
            return
        try:
            remote = self.client.collection(membership.id, language=tmdb_language())
        except (TMDbError, NetworkError):
            return
        franchises.store_collection(remote)

    def _series_progress(self, collection_id: int) -> dict[str, Any]:
        if not collection_id:
            return {}
        series = self._franchises().collection_series(collection_id)
        if series is None or len(series.parts) < 2:
            return {}
        upcoming = series.next_part()
        if upcoming is None:
            next_line = t("detail.series_done")
        elif upcoming.upcoming:
            when = (
                t(
                    "franchises.date",
                    day=upcoming.release.day,
                    month=t(f"awards.month.{upcoming.release.month}"),
                    year=upcoming.release.year,
                )
                if upcoming.release
                else t("franchises.soon")
            )
            next_line = t("detail.series_coming", title=upcoming.title, date=when)
        else:
            next_line = t("detail.series_next", title=upcoming.title)
        return {
            "line": t(
                "detail.series_line",
                name=series.name,
                watched=series.watched_count,
                total=series.total,
            ),
            "nextLine": next_line,
            "key": series.key,
            "name": series.name,
            "watched": series.watched_count,
            "total": series.total,
            "nextId": upcoming.tmdb_id if upcoming else 0,
            "nextTitle": upcoming.title if upcoming else "",
            "nextUpcoming": bool(upcoming and upcoming.upcoming),
            "nextDate": (
                upcoming.release.isoformat()
                if upcoming and upcoming.release else ""
            ),
        }

    def _presentation(
        self, blob: dict[str, Any], state: dict[str, Any],
        excluded: set[int] | None = None,
    ) -> dict[str, Any]:
        detail = MovieDetail.model_validate(blob["detail"])
        credits = (
            MovieCredits.model_validate(blob["credits"]).model_dump(mode="json")
            if blob.get("credits") else {}
        )
        videos = (
            MovieVideos.model_validate(blob["videos"])
            if blob.get("videos")
            else None
        )
        region_code = self.watch_provider_region()
        region = (
            (blob.get("providers") or {}).get("results", {}).get(region_code, {})
        )
        groups, provider_link = present_providers(region)
        def related(key: str) -> list[dict[str, Any]]:
            data = blob.get(key)
            if not data:
                return []
            page = MovieSearchResults.model_validate(data)
            return [
                {
                    "id": movie.id,
                    "mediaType": "movie",
                    "title": movie.original_title,
                    "year": movie.release_date[:4] if movie.release_date else "",
                    "posterPath": movie.poster_path or "",
                    "poster": "",
                }
                for movie in page.results
                if movie.id != detail.id and movie.id not in (excluded or set())
            ][:8]

        cast = sorted(
            credits.get("cast", []), key=lambda member: member.get("order", 0)
        )
        director_people = [
            {
                "id": member.get("id", 0),
                "name": member["name"],
                "profilePath": member.get("profile_path") or "",
            }
            for member in credits.get("crew", [])
            if member.get("job") == "Director"
        ]
        directors = [member["name"] for member in director_people]
        collection = detail.belongs_to_collection
        return {
            "id": detail.id,
            "title": detail.original_title,
            "year": detail.release_date[:4] if detail.release_date else "",
            "runtime": detail.runtime or 0,
            "genres": [genre.name for genre in detail.genres],
            "score": round(detail.vote_average, 1),
            "overview": detail.overview,
            "posterPath": detail.poster_path or "",
            "backdropPath": detail.backdrop_path or "",
            "poster": "",
            "backdrop": "",
            "collectionId": collection.id if collection else 0,
            "collectionName": collection.name if collection else "",
            "cast": [
                {
                    "id": member.get("id", 0),
                    "name": member["name"],
                    "character": member.get("character", ""),
                    "profilePath": member.get("profile_path") or "",
                }
                for member in cast[:12]
            ],
            "directors": directors,
            "directorPeople": director_people,
            "companies": [company.name for company in detail.production_companies],
            "countries": [country.name for country in detail.production_countries],
            "providers": groups,
            "providerLink": provider_link,
            "trailerUrl": _trailer_url(videos),
            "similar": related("similar"),
            "recommendations": related("recommendations"),
            **state,
        }

    def set_status(self, movie_id: int, status: str | None) -> dict[str, Any]:
        """Set tracking status; None removes library membership only.

        Selecting WATCHED again records a rewatch for diary and statistics.
        """
        selected = TrackingStatus(status) if status is not None else None
        with self._sessions().begin() as session:
            media = MediaRepository(session).get_by_tmdb(movie_id, MediaType.MOVIE)
            if media is None:
                raise LookupError("Film yerel veritabanında yok")
            users = UserMediaRepository(session)
            current = users.get(media.id)
            rewatch = (
                selected == TrackingStatus.WATCHED
                and current is not None
                and current.status == TrackingStatus.WATCHED
            )
            users.set_status(media.id, selected, rewatch=rewatch)
        return self.cached(movie_id) or {}

    def set_favorite(self, movie_id: int, favorite: bool) -> dict[str, Any]:
        """Persist favorite independently of tracking status."""
        with self._sessions().begin() as session:
            media = MediaRepository(session).get_by_tmdb(movie_id, MediaType.MOVIE)
            if media is None:
                raise LookupError("Film yerel veritabanında yok")
            UserMediaRepository(session).set_favorite(media.id, favorite)
        return self.cached(movie_id) or {}

    def add_to_list(self, movie_id: int, name: str) -> dict[str, Any]:
        """Add a movie to a named list, creating the list when needed."""
        CustomListsService(self._sessions()).add_by_name("movie", movie_id, name)
        return self.cached(movie_id) or {}

    def add_collection_to_list(
        self, movie_id: int
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Fetch the movie's TMDb collection and merge parts into a custom list.

        Membership is list-only: collection movies are upserted locally without
        forcing library tracking status. Existing list members are kept; missing
        parts are added and the list is ordered by release year, then title.
        """
        with self._sessions()() as session:
            item = MediaRepository(session).get_by_tmdb(movie_id, MediaType.MOVIE)
            if item is None:
                raise LookupError("Film yerel veritabanında yok")
            detail_blob = (item.metadata_json or {}).get("detail") or {}
            membership = detail_blob.get("belongs_to_collection")
            if not isinstance(membership, dict) or not membership.get("id"):
                raise LookupError("Bu film bir koleksiyona bağlı değil")
            collection_id = int(membership["id"])
            fallback_name = str(membership.get("name") or "").strip()

        remote = self.client.collection(collection_id)
        list_name = (remote.name or fallback_name or "Koleksiyon").strip()
        movies = [
            {
                "tmdb_id": part.id,
                "title": part.original_title,
                "poster_path": part.poster_path,
                "overview": part.overview,
                "release_date": part.release_date,
            }
            for part in remote.parts
        ]
        summary = CustomListsService(self._sessions()).add_collection_movies(
            list_name, movies
        )
        return self.cached(movie_id) or {}, summary
