"""Titles from another device get their names, posters and next episodes."""

from datetime import date

import pytest

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import FollowedPerson, MediaItem, MediaType
from izlek.repositories.local import MediaRepository, UserMediaRepository
from izlek.services.continue_watching import ContinueWatchingService
from izlek.services.metadata_fill import MetadataFillService
from izlek.services.movie_detail import MovieDetailService
from izlek.sync.merge import DEFAULTS
from izlek.sync.records import apply_records, read_records
from izlek.tmdb.client import NetworkError, NotFoundError
from izlek.tmdb.models import (
    MovieDetail,
    PersonDetail,
    SeasonDetail,
    TvDetail,
)


class Client:
    language = "tr-TR"

    def __init__(self):
        self.calls = []
        self.fail = {}

    def _call(self, *key):
        self.calls.append(key)
        if key[1] in self.fail:
            raise self.fail[key[1]]

    def movie(self, tmdb_id):
        self._call("movie", tmdb_id)
        return MovieDetail.model_validate({
            "id": tmdb_id, "title": "Matris", "original_title": f"Matrix {tmdb_id}",
            "original_language": "en", "overview": "", "poster_path": "/m.jpg",
            "backdrop_path": None, "release_date": "1999-03-31", "runtime": 136,
        })

    def tv(self, tmdb_id):
        self._call("tv", tmdb_id)
        return TvDetail.model_validate({
            "id": tmdb_id, "name": "Dizi", "original_name": "Show",
            "original_language": "en", "overview": "", "poster_path": "/t.jpg",
            "backdrop_path": None, "first_air_date": "2008-01-20",
            "seasons": [
                {"id": n, "name": f"S{n}", "season_number": n, "episode_count": 2,
                 "air_date": None, "poster_path": None, "overview": ""}
                for n in range(0, 5)
            ],
        })

    def tv_season(self, tmdb_id, number, language=None):
        self._call("season", number)
        return SeasonDetail.model_validate({
            "id": number, "name": f"S{number}", "season_number": number,
            "overview": "", "poster_path": None, "air_date": None,
            "episodes": [
                {"id": number * 10 + n, "name": f"Bölüm {n}", "episode_number": n,
                 "season_number": number, "overview": "", "still_path": None,
                 "air_date": "2009-01-01", "runtime": 45}
                for n in (1, 2)
            ],
        })

    def person(self, tmdb_id):
        self._call("person", tmdb_id)
        return PersonDetail.model_validate(
            {"id": tmdb_id, "name": "Denis", "profile_path": "/d.jpg"}
        )


@pytest.fixture
def factory(tmp_path):
    engine = initialize_database(tmp_path / "fill.sqlite3")
    yield create_session_factory(engine)
    engine.dispose()


def receive(factory, *numbers):
    title = DEFAULTS["title"]
    with factory.begin() as session:
        apply_records(session, {
            f"title:movie:{number}": {**title, "rating": 8} for number in numbers
        })


def titles(factory):
    with factory() as session:
        return {
            (item.media_type, item.tmdb_id): item.original_title
            for item in session.query(MediaItem)
        }


def test_movies_get_names_without_touching_personal_records(factory):
    receive(factory, 603, 604)
    with factory.begin() as session:
        MediaRepository(session).upsert(1, MediaType.MOVIE, "Zaten Var")
        before = read_records(session)
    service, client = MetadataFillService(factory), Client()
    steps = []
    done = service.run(client, progress=lambda *step: steps.append(step))
    assert done == 2 and steps == [(2, 2)]
    assert titles(factory)[(MediaType.MOVIE, 603)] == "Matrix 603"
    assert ("movie", 1) not in client.calls
    assert service.due() == []
    with factory() as session:
        assert read_records(session) == before
        item = MediaRepository(session).get_by_tmdb(603, MediaType.MOVIE)
        assert item.poster_path == "/m.jpg" and item.release_date == date(1999, 3, 31)
    # Opening the page must still fetch cast, videos and the rest.
    assert MovieDetailService(client, factory).needs_refresh(603)


def test_a_watched_show_continues_with_the_next_season(factory):
    with factory.begin() as session:
        apply_records(session, {
            "title:tv:42": {**DEFAULTS["title"], "status": "WATCHING"},
            **{
                f"episode:42:1:{n}": {**DEFAULTS["episode"], "watched": True}
                for n in (1, 2)
            },
        })
    client = Client()
    MetadataFillService(factory).run(client)
    assert {call for call in client.calls if call[0] == "season"} == {
        ("season", 1), ("season", 2)
    }
    [item] = ContinueWatchingService(factory).list_next()
    assert (item.title, item.season_number, item.episode_number) == ("Show", 2, 1)
    with factory() as session:
        media = MediaRepository(session).get_by_tmdb(42, MediaType.TV)
        assert UserMediaRepository(session).get(media.id).status == "WATCHING"


def test_people_get_names(factory):
    with factory.begin() as session:
        apply_records(session, {
            "person:137427": {
                "role": "director", "followed_at": "2026-01-01T00:00:00.000000Z"
            }
        })
    MetadataFillService(factory).run(Client())
    with factory() as session:
        assert session.get(FollowedPerson, 137427).name == "Denis"


def test_titles_tmdb_does_not_know_are_asked_once(factory):
    receive(factory, 603, 604)
    service, client = MetadataFillService(factory), Client()
    client.fail[603] = NotFoundError("yok")
    assert service.run(client) == 1
    assert service.due() == [] and service.run(client) == 0
    assert client.calls.count(("movie", 603)) == 1


def test_a_lost_connection_keeps_what_arrived_and_continues_later(factory):
    receive(factory, *range(1, 61))
    service, client = MetadataFillService(factory), Client()
    client.fail[service.due()[0][1]] = NetworkError("koptu")
    assert service.run(client) == 19
    assert len(client.calls) == 20  # nothing after the batch that failed
    client.fail.clear()
    assert service.run(client) == 41
    assert service.due() == []


def test_stopping(factory):
    receive(factory, *range(1, 61))
    service, client = MetadataFillService(factory), Client()
    assert service.run(client, should_stop=lambda: len(client.calls) >= 20) == 20
