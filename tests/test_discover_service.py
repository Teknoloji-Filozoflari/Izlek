"""DiscoverService owns TMDb Discover filters and suppression flags."""

import pytest

from izlek.services.discover import (
    MIN_VOTE_COUNT,
    DiscoverService,
    page_size_for_columns,
)
from izlek.services.personal_media import PersonalMediaService
from izlek.tmdb.models import MovieSearchResults, TvSearchResults


class _Client:
    def __init__(self):
        self.calls = []

    def discover_movie(self, **filters):
        self.calls.append(("movie", filters))
        return MovieSearchResults.model_validate(
            {
                "page": filters["page"],
                "total_pages": 3,
                "total_results": 1,
                "results": [
                    {
                        "id": 10,
                        "title": "Hidden",
                        "original_title": "Movie Original",
                        "release_date": "2024-01-01",
                        "vote_average": 8.4,
                        "poster_path": "/p.jpg",
                    }
                ],
            }
        )

    def discover_tv(self, **filters):
        self.calls.append(("tv", filters))
        return TvSearchResults.model_validate(
            {
                "page": filters["page"],
                "total_pages": 1,
                "total_results": 1,
                "results": [
                    {
                        "id": 20,
                        "name": "Show",
                        "original_name": "Show Original",
                        "first_air_date": "2021-01-01",
                        "vote_average": 7.2,
                    }
                ],
            }
        )


def test_discover_service_converts_score_filters_and_marks_dismissed(
    initialized_factory,
):
    preferences = PersonalMediaService(initialized_factory)
    preferences.dismiss(
        {"id": 10, "mediaType": "movie", "title": "Hidden", "posterPath": ""}, True
    )
    client = _Client()
    service = DiscoverService(client, preferences)

    page = service.fetch_page(
        "movie",
        page=2,
        year=2024,
        genre_id=18,
        country="TR",
        min_score=75,
        max_score=90,
    )

    assert client.calls[-1] == (
        "movie",
        {
            "page": 2,
            "year": 2024,
            "genre_id": 18,
            "country": "TR",
            "min_score": 7.5,
            "max_score": 9.0,
            "min_vote_count": MIN_VOTE_COUNT,
        },
    )
    assert page.page == 2
    assert page.total_pages == 3
    assert page.items == [
        {
            "id": 10,
            "mediaType": "movie",
            "title": "Movie Original",
            "year": "2024",
            "releaseDate": "2024-01-01",
            "posterPath": "/p.jpg",
            "progressText": "TMDb 8.4",
            "score": 8.4,
            "dismissed": True,
        }
    ]
    preferences.close()


def test_discover_service_tv_page_without_hidden_ids(initialized_factory):
    service = DiscoverService(_Client(), PersonalMediaService(initialized_factory))
    page = service.fetch_page("tv", page=1)
    assert page.items[0]["title"] == "Show Original"
    assert page.items[0]["dismissed"] is False
    service._preferences.close()


class _PagedClient:
    """Five TMDb pages of 20 titles: ids 1..100 in popularity order."""

    def __init__(self, total_results=100):
        self.pages = []
        self.total_results = total_results

    def discover_movie(self, **filters):
        page = filters["page"]
        self.pages.append(page)
        first = (page - 1) * 20 + 1
        last = min(page * 20, self.total_results)
        return MovieSearchResults.model_validate(
            {
                "page": page,
                "total_pages": -(-self.total_results // 20),
                "total_results": self.total_results,
                "results": [
                    {
                        "id": item_id,
                        "title": f"Film {item_id}",
                        "original_title": f"Film {item_id}",
                        "release_date": "2026-01-01",
                        "vote_average": 7.0,
                    }
                    for item_id in range(first, last + 1)
                ],
            }
        )


@pytest.mark.parametrize(
    ("columns", "size"),
    [(1, 20), (4, 20), (5, 20), (6, 24), (7, 21), (8, 24), (3, 21), (0, 20)],
)
def test_page_size_fills_whole_rows(columns, size):
    assert page_size_for_columns(columns) == size
    assert size % max(1, columns) == 0


def test_window_spans_tmdb_pages_without_gaps(initialized_factory):
    client = _PagedClient()
    service = DiscoverService(client, PersonalMediaService(initialized_factory))
    first = service.fetch_window("movie", page=1, page_size=24)
    second = service.fetch_window("movie", page=2, page_size=24)
    last = service.fetch_window("movie", page=5, page_size=24)
    assert [item["id"] for item in first.items] == list(range(1, 25))
    assert [item["id"] for item in second.items] == list(range(25, 49))
    assert [item["id"] for item in last.items] == list(range(97, 101))
    assert first.total_pages == 5
    assert client.pages == [1, 2, 2, 3, 5]
    service._preferences.close()


class _RepeatingClient(_PagedClient):
    """Popularity shifted between requests: page 2 repeats title 5."""

    def discover_movie(self, **filters):
        result = super().discover_movie(**filters)
        if filters["page"] == 2:
            result.results[0].id = 5
        return result


def test_window_skips_repeated_titles_and_keeps_rows_full(initialized_factory):
    client = _RepeatingClient()
    service = DiscoverService(client, PersonalMediaService(initialized_factory))
    page = service.fetch_window("movie", page=1, page_size=24)
    ids = [item["id"] for item in page.items]
    assert len(ids) == 24
    assert len(set(ids)) == 24
    assert ids == [*range(1, 21), 22, 23, 24, 25]
    service._preferences.close()


def test_window_stops_at_the_last_tmdb_page(initialized_factory):
    client = _PagedClient(total_results=30)
    service = DiscoverService(client, PersonalMediaService(initialized_factory))
    page = service.fetch_window("movie", page=1, page_size=24)
    assert len(page.items) == 24
    assert page.total_pages == 2
    tail = service.fetch_window("movie", page=2, page_size=24)
    assert [item["id"] for item in tail.items] == list(range(25, 31))
    service._preferences.close()
