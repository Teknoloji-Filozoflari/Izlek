"""Series and universe progress built from local data and cached TMDb data."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import (
    CustomList,
    MediaItem,
    MediaType,
    TmdbCacheEntry,
    TrackingStatus,
    UserMedia,
)
from izlek.repositories.local import (
    CustomListRepository,
    MediaRepository,
    UserMediaRepository,
)
from izlek.services.franchises import (
    STATE_ACTIVE,
    STATE_DONE,
    STATE_NEW,
    BundledEntry,
    BundledUniverse,
    FranchiseService,
    load_universes,
    normalize_title,
    pick_search_result,
)
from izlek.tmdb.client import NetworkError, TMDbError
from izlek.tmdb.models import (
    CollectionDetail,
    CollectionMembership,
    MovieDetail,
    MovieSearchResults,
    MovieSummary,
    TvSearchResults,
    TvSummary,
)

TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 9, 0)


def _movie(id_, title, release, poster=None):
    return MovieSummary(
        id=id_,
        title=title,
        original_title=title,
        release_date=release,
        poster_path=poster,
    )


HARRY = CollectionDetail(
    id=1241,
    name="Harry Potter Serisi",
    parts=[
        _movie(672, "Sırlar Odası", "2002-11-13"),
        _movie(671, "Felsefe Taşı", "2001-11-16", "/hp1.jpg"),
        _movie(673, "Azkaban Tutsağı", "2004-05-31"),
    ],
)
DUNE = CollectionDetail(
    id=726871,
    name="Dune Serisi",
    parts=[
        _movie(438631, "Dune", "2021-09-15"),
        _movie(693134, "Dune: Çöl Gezegeni Bölüm İki", "2024-02-27"),
        _movie(1170608, "Dune: Part Three", "2026-12-16"),
    ],
)


class FakeClient:
    def __init__(self, *, memberships=None, collections=None, movies=None, tv=None):
        self.memberships = memberships or {}
        self.collections = collections or {}
        self.movies = movies or {}
        self.tv_results = tv or {}
        self.calls: list[tuple] = []

    def movie(self, id, *, language=None):
        self.calls.append(("movie", id))
        membership = self.memberships.get(id)
        if isinstance(membership, Exception):
            raise membership
        return MovieDetail(
            id=id,
            title="x",
            original_title="x",
            belongs_to_collection=(
                CollectionMembership(id=membership[0], name=membership[1])
                if membership
                else None
            ),
        )

    def collection(self, id, *, language=None):
        self.calls.append(("collection", id, language))
        found = self.collections.get(id)
        if isinstance(found, Exception):
            raise found
        return found

    def search_movie(self, query, *, page=1, language=None):
        self.calls.append(("search_movie", query))
        results = self.movies.get(query, [])
        if isinstance(results, Exception):
            raise results
        return MovieSearchResults(
            page=1, results=results, total_pages=1, total_results=len(results)
        )

    def search_tv(self, query, *, page=1, language=None):
        self.calls.append(("search_tv", query))
        results = self.tv_results.get(query, [])
        return TvSearchResults(
            page=1, results=results, total_pages=1, total_results=len(results)
        )


MINI = BundledUniverse(
    id="mini",
    entries=(
        BundledEntry("first", "movie", "First Film", 2001, date(2001, 5, 1)),
        BundledEntry("show", "tv", "The Show", 2003, None),
        BundledEntry("second", "movie", "Second Film", 2005, date(2005, 6, 1)),
        BundledEntry("future", "movie", "Future Film", 2027, date(2027, 1, 1)),
    ),
    story_order=("second", "first", "show", "future"),
    approximate=True,
)


@pytest.fixture
def factory(tmp_path):
    engine = initialize_database(tmp_path / "franchises.sqlite3")
    try:
        yield create_session_factory(engine)
    finally:
        engine.dispose()


def _service(factory, universes=(MINI,)):
    return FranchiseService(factory, universes=universes, language=lambda: "tr-TR")


def _add(factory, tmdb_id, status=TrackingStatus.WATCHED, *, collection=None,
         kind=MediaType.MOVIE, title="Film"):
    with factory.begin() as session:
        metadata = {}
        if collection is not None:
            metadata = {
                "detail": {
                    "belongs_to_collection": (
                        {"id": collection, "name": "Koleksiyon"}
                        if collection
                        else None
                    )
                }
            }
        media = MediaRepository(session).upsert(
            tmdb_id, kind, title, metadata_json=metadata
        )
        if status is not None:
            UserMediaRepository(session).set_status(media.id, status)
        return media.id


def test_bundled_universes_load_and_keep_middle_earth_story_order():
    universes = {item.id: item for item in load_universes()}
    assert set(universes) == {"mcu", "middle-earth", "wizarding-world"}
    middle_earth = universes["middle-earth"].story_order
    assert middle_earth.index(
        "the-lord-of-the-rings-the-war-of-the-rohirrim"
    ) < middle_earth.index("the-hobbit-an-unexpected-journey")
    assert universes["mcu"].approximate is True
    for universe in universes.values():
        keys = [entry.key for entry in universe.entries]
        assert sorted(keys) == sorted(universe.story_order)
        years = [entry.year for entry in universe.entries]
        assert years == sorted(years)


def test_broken_universe_file_is_rejected(tmp_path):
    path = tmp_path / "u.json"
    path.write_text(
        '{"universes": [{"id": "x", "entries": [{"key": "a", "type": "movie",'
        ' "title": "A", "year": 2000}], "story_order": ["b"]}]}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        load_universes(path)


def test_pick_search_result_prefers_exact_title_in_same_year():
    results = [
        _movie(1, "Thor: Ragnarok Behind the Scenes", "2017-11-03"),
        _movie(2, "Thor: Ragnarok", "2017-10-24"),
        _movie(3, "Thor: Ragnarok", "1999-01-01"),
    ]
    assert pick_search_result(results, "Thor: Ragnarok", 2017, kind="movie").id == 2
    assert pick_search_result(results, "Unknown", 2017, kind="movie").id == 1
    assert pick_search_result(results, "Unknown", 1980, kind="movie") is None
    shows = [TvSummary(id=9, name="Loki", original_name="Loki",
                       first_air_date="2021-06-09")]
    assert pick_search_result(shows, "Loki", 2021, kind="tv").id == 9
    assert normalize_title("Thunderbolts*") == "thunderbolts"


def test_series_come_from_library_collections_after_sync(factory):
    _add(factory, 671, collection=1241)
    _add(factory, 438631, TrackingStatus.PLANNED)  # detail never opened
    _add(factory, 555, collection=0)  # known to have no collection
    service = _service(factory, universes=())
    assert service.overview(today=TODAY).series == ()
    assert service.overview(today=TODAY).pending_movies == 1
    assert service.needs_sync(now=NOW)

    client = FakeClient(
        memberships={438631: (726871, "Dune")},
        collections={1241: HARRY, 726871: DUNE},
    )
    report = service.sync(client, now=NOW)
    assert report.requests == 3
    assert ("movie", 555) not in client.calls
    assert not service.needs_sync(now=NOW)

    overview = service.overview(today=TODAY)
    assert overview.pending_movies == 0
    names = [item.name for item in overview.series]
    assert names == ["Harry Potter Serisi", "Dune Serisi"]
    harry, dune = overview.series
    assert [part.title for part in harry.parts] == [
        "Felsefe Taşı",
        "Sırlar Odası",
        "Azkaban Tutsağı",
    ]
    assert (harry.watched_count, harry.total, harry.state) == (1, 3, STATE_ACTIVE)
    assert harry.next_part().tmdb_id == 672
    assert dune.state == STATE_NEW
    assert dune.total == 2
    assert [part.tmdb_id for part in dune.upcoming] == [1170608]


def test_finished_series_points_to_upcoming_film(factory):
    for movie_id in (438631, 693134):
        _add(factory, movie_id, collection=726871)
    service = _service(factory, universes=())
    service.sync(FakeClient(collections={726871: DUNE}), now=NOW)
    dune = service.overview(today=TODAY).series[0]
    assert dune.state == STATE_DONE
    upcoming = dune.next_part()
    assert upcoming.tmdb_id == 1170608 and upcoming.upcoming
    assert upcoming.release == date(2026, 12, 16)


def test_collections_refresh_weekly_and_on_force(factory):
    _add(factory, 671, collection=1241)
    service = _service(factory, universes=())
    client = FakeClient(collections={1241: HARRY})
    service.sync(client, now=NOW)
    assert not service.needs_sync(now=NOW + timedelta(days=6))
    assert service.needs_sync(now=NOW + timedelta(days=8))
    client.calls.clear()
    service.sync(client, now=NOW + timedelta(hours=1), force=True)
    assert client.calls == [("collection", 1241, "tr-TR")]


def test_sync_survives_failed_titles_and_stops_on_network_error(factory):
    _add(factory, 1, TrackingStatus.PLANNED)
    _add(factory, 2, TrackingStatus.PLANNED)
    service = _service(factory, universes=())
    client = FakeClient(memberships={1: TMDbError("yok"), 2: None})
    report = service.sync(client, now=NOW)
    assert report.failures == 1
    assert service.overview(today=TODAY).pending_movies == 0

    _add(factory, 3, TrackingStatus.PLANNED)
    with pytest.raises(NetworkError):
        service.sync(FakeClient(memberships={3: NetworkError("ağ")}), now=NOW)


def test_sync_respects_budget_and_stop(factory):
    for movie_id in range(1, 6):
        _add(factory, movie_id, TrackingStatus.PLANNED)
    service = _service(factory, universes=())
    client = FakeClient()
    report = service.sync(client, now=NOW, max_requests=2)
    assert report.requests == 2
    assert service.overview(today=TODAY).pending_movies == 3
    stopped = service.sync(client, now=NOW, should_stop=lambda: True)
    assert stopped.stopped and stopped.requests == 0


def test_universe_titles_are_resolved_by_search_and_cached(factory):
    service = _service(factory)
    before = service.overview(today=TODAY).universes[0]
    assert all(not part.resolved for part in before.parts)
    assert [part.title for part in before.parts][0] == "First Film"

    client = FakeClient(
        movies={
            "First Film": [_movie(11, "İlk Film", "2001-05-01", "/1.jpg")],
            "Second Film": [_movie(12, "Başka", "1990-01-01")],
            "Future Film": [_movie(14, "Gelecek", "2027-01-01")],
        },
        tv={"The Show": [TvSummary(id=13, name="Dizi", original_name="The Show",
                                   first_air_date="2003-02-02")]},
    )
    service.sync(client, now=NOW)
    _add(factory, 11, collection=0)
    universe = service.overview(today=TODAY).universes[0]
    assert universe.key == "universe:mini"
    assert universe.approximate
    first, show, second, future = universe.parts
    assert (first.tmdb_id, first.title, first.poster_path) == (11, "İlk Film", "/1.jpg")
    assert first.watched
    assert (show.kind, show.tmdb_id) == ("tv", 13)
    assert not second.resolved and second.title == "Second Film"
    assert future.upcoming
    assert (universe.watched_count, universe.total) == (1, 3)
    assert [part.title for part in universe.ordered("story")][:2] == [
        "Second Film",
        "İlk Film",
    ]
    assert universe.next_part("story").title == "Second Film"
    assert universe.next_part("release").tmdb_id == 13

    # Misses are retried after a week; hits are kept for a month.
    assert not service.needs_sync(now=NOW + timedelta(days=6))
    client.calls.clear()
    service.sync(client, now=NOW + timedelta(days=8))
    assert client.calls == [("search_movie", "Second Film")]


def test_set_watched_saves_unknown_movies_and_clears_status(factory):
    service = _service(factory)
    service.set_watched(
        "movie", 700, True,
        {"title": "Yeni", "poster_path": "/p.jpg", "release_date": "2020-01-02"},
    )
    with factory() as session:
        media = session.scalar(select(MediaItem).where(MediaItem.tmdb_id == 700))
        user = session.get(UserMedia, media.id)
        assert media.release_date == date(2020, 1, 2)
        assert user.status == TrackingStatus.WATCHED
    service.set_watched("movie", 700, True)
    service.set_watched("movie", 700, False)
    with factory() as session:
        user = session.get(UserMedia, media.id)
        assert user.status == TrackingStatus.PLANNED and user.rewatch_count == 0
    service.set_watched("movie", 999, False)
    with pytest.raises(LookupError):
        service.set_watched("movie", 998, True)
    with pytest.raises(ValueError):
        service.set_watched("tv", 1, True)


def test_custom_universe_follows_list_order(factory):
    ids = [
        _add(factory, 20, TrackingStatus.WATCHED, title="Birinci"),
        _add(factory, 21, None, title="İkinci"),
        _add(factory, 22, None, kind=MediaType.TV, title="Dizi"),
    ]
    with factory.begin() as session:
        repo = CustomListRepository(session)
        custom = repo.create("Benim evrenim")
        plain = repo.create("Sıradan")
        for order, media_id in enumerate(reversed(ids)):
            repo.add_item(custom.id, media_id, order)
        custom_id, plain_id = custom.id, plain.id
    service = _service(factory, universes=())
    assert service.overview(today=TODAY).universes == ()
    service.set_universe(custom_id, True)
    lists = {item["id"]: item for item in service.custom_lists()}
    assert lists[custom_id]["isUniverse"] and not lists[plain_id]["isUniverse"]
    universe = service.overview(today=TODAY).universes[0]
    assert universe.key == f"list:{custom_id}" and universe.name == "Benim evrenim"
    assert [part.title for part in universe.parts] == ["Dizi", "İkinci", "Birinci"]
    assert universe.parts[0].kind == "tv"
    assert (universe.watched_count, universe.total) == (1, 3)
    assert service.franchise(f"list:{custom_id}", today=TODAY) == universe
    service.set_universe(custom_id, False)
    assert service.overview(today=TODAY).universes == ()
    with pytest.raises(LookupError):
        service.set_universe(9999, True)


def test_movie_series_uses_cache_only(factory):
    _add(factory, 672, collection=1241)
    service = _service(factory, universes=())
    assert service.movie_series(672, today=TODAY) is None
    service.sync(FakeClient(collections={1241: HARRY}), now=NOW)
    series = service.movie_series(672, today=TODAY)
    assert series.name == "Harry Potter Serisi"
    assert series.watched_count == 1
    assert series.next_part().tmdb_id == 671
    assert service.movie_series(12345, today=TODAY) is None

    service.remember_collection(9, 1241, "Harry", now=NOW)
    assert service.movie_series(9, today=TODAY).key == "collection:1241"


def test_dismissed_and_untracked_movies_do_not_start_series(factory):
    media_id = _add(factory, 671, collection=1241)
    _add(factory, 672, None, collection=1241)
    with factory.begin() as session:
        session.get(UserMedia, media_id).dismissed = True
    service = _service(factory, universes=())
    service.sync(FakeClient(collections={1241: HARRY}), now=NOW)
    assert service.overview(today=TODAY).series == ()
    with factory() as session:
        assert session.scalars(select(TmdbCacheEntry)).all() == []
        assert session.scalars(select(CustomList)).all() == []


def test_movie_detail_load_caches_collection_and_shows_series_progress(factory):
    import httpx

    from izlek.services.movie_detail import MovieDetailService
    from izlek.tmdb.client import TmdbClient
    from test_collection_lists import _collection_payload

    payload = _collection_payload()
    seen = []

    def handle(request):
        seen.append(request.url.path)
        return httpx.Response(200, json=payload[request.url.path])

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        detail = MovieDetailService(TmdbClient(http, token="test-only"), factory)
        _add(factory, 43, TrackingStatus.WATCHED, collection=10)
        presented = detail.load(42)
        progress = presented["seriesProgress"]
        assert progress["name"] == "Example Collection"
        assert (progress["watched"], progress["total"]) == (1, 3)
        assert progress["nextId"] == 42 and progress["nextTitle"] == "One"
        assert progress["nextUpcoming"] is False
        assert seen.count("/3/collection/10") == 1
        detail.load(42)
        assert seen.count("/3/collection/10") == 1  # fresh for a week
        assert detail.cached(42)["seriesProgress"]["total"] == 3
        detail.close()
