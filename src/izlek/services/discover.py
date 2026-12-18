"""TMDb Discover queries and recommendation-visibility filtering."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from izlek.services.personal_media import PersonalMediaService
from izlek.tmdb.client import TmdbClient
from izlek.tmdb.models import MovieSummary, TvSummary

MIN_VOTE_COUNT = 100
TMDB_PAGE_SIZE = 20
TMDB_MAX_PAGES = 500
MAX_COLUMNS = 40


def page_size_for_columns(columns: int) -> int:
    """Smallest whole-row page that still shows at least one TMDb page.

    TMDb always answers with 20 titles; with 6 columns that leaves a last row
    of 2 cards. Rounding up to full rows (24 for 6 columns, 21 for 7) keeps
    every row of a Discover page filled.
    """
    columns = max(1, min(columns, MAX_COLUMNS))
    rows = -(-TMDB_PAGE_SIZE // columns)
    return columns * rows


@dataclass(frozen=True)
class DiscoverPage:
    """One Discover response ready for the controller/UI layer."""

    page: int
    total_pages: int
    items: list[dict[str, Any]]
    total_results: int = 0


class DiscoverService:
    """Keep Discover business rules out of the Qt controller."""

    def __init__(
        self,
        client: TmdbClient,
        preferences: PersonalMediaService | None = None,
    ) -> None:
        self._client = client
        self._preferences = preferences or PersonalMediaService()

    def fetch_page(
        self,
        kind: str,
        *,
        page: int = 1,
        year: int = 0,
        genre_id: int = 0,
        country: str = "",
        min_score: int = 0,
        max_score: int = 100,
        min_vote_count: int = MIN_VOTE_COUNT,
    ) -> DiscoverPage:
        """Load one Discover page and mark locally suppressed titles."""
        if kind not in {"movie", "tv"}:
            raise ValueError("Geçersiz medya türü")
        filters = {
            "page": page,
            "year": year or None,
            "genre_id": genre_id or None,
            "country": country,
            "min_score": min_score / 10,
            "max_score": max_score / 10,
            "min_vote_count": min_vote_count,
        }
        result = (
            self._client.discover_movie(**filters)
            if kind == "movie"
            else self._client.discover_tv(**filters)
        )
        hidden = self._preferences.suppressed_ids(kind)
        items = [
            {**self.summary_dict(item, kind), "dismissed": item.id in hidden}
            for item in result.results
        ]
        return DiscoverPage(
            page=result.page,
            total_pages=result.total_pages,
            items=items,
            total_results=result.total_results,
        )

    def fetch_window(
        self,
        kind: str,
        *,
        page: int = 1,
        page_size: int = TMDB_PAGE_SIZE,
        **filters: Any,
    ) -> DiscoverPage:
        """Load one app page of ``page_size`` titles from TMDb's 20-title pages.

        The app page may start in the middle of a TMDb page and span the next
        one, so up to two TMDb requests are made for the usual page sizes.
        """
        page = max(1, page)
        page_size = max(1, page_size)
        start = (page - 1) * page_size
        first = start // TMDB_PAGE_SIZE + 1
        last = (start + page_size - 1) // TMDB_PAGE_SIZE + 1
        collected: list[dict[str, Any]] = []
        total_results = 0
        tmdb_pages = first
        for tmdb_page in range(first, min(last, TMDB_MAX_PAGES) + 1):
            if tmdb_page > first and tmdb_page > tmdb_pages:
                break
            result = self.fetch_page(kind, page=tmdb_page, **filters)
            total_results = result.total_results
            tmdb_pages = result.total_pages
            collected.extend(result.items)
        offset = start - (first - 1) * TMDB_PAGE_SIZE
        items: list[dict[str, Any]] = []
        # Popularity can shift between two requests and repeat a title. Skip
        # repeats, including titles the previous app page already showed, and
        # fill the gap from the titles after the window so rows stay full.
        seen = {item["id"] for item in collected[:offset]}
        for item in collected[offset:]:
            if len(items) >= page_size:
                break
            if item["id"] not in seen:
                seen.add(item["id"])
                items.append(item)
        tmdb_pages = max(1, min(tmdb_pages, TMDB_MAX_PAGES))
        if page_size == TMDB_PAGE_SIZE:
            total_pages = tmdb_pages
        else:
            available = min(
                total_results or len(collected), tmdb_pages * TMDB_PAGE_SIZE
            )
            total_pages = max(1, -(-available // page_size))
        return DiscoverPage(
            page=page,
            total_pages=total_pages,
            items=items,
            total_results=total_results,
        )

    @staticmethod
    def summary_dict(item: MovieSummary | TvSummary, kind: str) -> dict[str, Any]:
        """Convert a TMDb summary into the Discover card payload (sans poster URL)."""
        title = item.original_title if kind == "movie" else item.original_name
        date = item.release_date if kind == "movie" else item.first_air_date
        return {
            "id": item.id,
            "mediaType": kind,
            "title": title,
            "year": date[:4] if date else "",
            "releaseDate": date or "",
            "posterPath": item.poster_path or "",
            "progressText": f"TMDb {item.vote_average:.1f}",
            "score": item.vote_average,
        }
