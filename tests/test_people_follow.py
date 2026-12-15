"""Following actors and directors: filmography choice, news and suggestions."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import FollowedPerson, MediaType, TrackingStatus
from izlek.repositories.local import MediaRepository, UserMediaRepository
from izlek.services.people_follow import (
    CREDITS_TTL,
    FollowedPeopleService,
    pick_works,
)
from izlek.tmdb.client import NetworkError
from izlek.tmdb.models import (
    CastMovieCredit,
    CastTvCredit,
    DirectedMovieCredit,
    PersonDetail,
    PersonMovieCredits,
    PersonTvCredits,
)

TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 9, 0)


def _cast(id_, title, release, character="Paul", poster="/p.jpg"):
    return CastMovieCredit(
        id=id_, title=title, original_title=title, release_date=release,
        poster_path=poster, character=character,
    )


def _directed(id_, title, release, job="Director", poster="/p.jpg"):
    return DirectedMovieCredit(
        id=id_, title=title, original_title=title, release_date=release,
        poster_path=poster, job=job,
    )


VILLENEUVE_MOVIES = PersonMovieCredits(
    id=137427,
    crew=[
        _directed(438631, "Dune", "2021-09-15"),
        _directed(693134, "Dune: Bölüm İki", "2024-02-27"),
        _directed(1170608, "Dune: Mesih", "2026-12-18"),
        _directed(27205, "Başka Bir Film", "2010-07-15", job="Producer"),
        _directed(999, "Duyurulan Film", None),
        _directed(998, "Boş Kayıt", None, poster=None),
    ],
)
CHALAMET_MOVIES = PersonMovieCredits(
    id=1190668,
    cast=[
        _cast(438631, "Dune", "2021-09-15"),
        _cast(1170608, "Dune: Mesih", "2026-12-18"),
        _cast(5000, "Belgesel", "2022-01-01", character="Himself"),
        _cast(5001, "Yeni Film", "2026-11-20"),
    ],
)
CHALAMET_TV = PersonTvCredits(
    id=1190668,
    cast=[
        CastTvCredit(id=10, name="Bir Dizi", original_name="Bir Dizi",
                     first_air_date="2012-01-01", poster_path="/d.jpg",
                     character="Luke"),
        CastTvCredit(id=11, name="Gece Şovu", original_name="Gece Şovu",
                     first_air_date="2014-01-01", poster_path="/s.jpg",
                     character="Guest", genre_ids=[10767]),
    ],
)


class FakeClient:
    def __init__(self, *, fail_on=None):
        self.calls: list[tuple[str, int]] = []
        self.fail_on = fail_on

    def person_movie_credits(self, person_id):
        self.calls.append(("movie", person_id))
        if person_id == self.fail_on:
            raise NetworkError("yok")
        return {137427: VILLENEUVE_MOVIES, 1190668: CHALAMET_MOVIES}.get(
            person_id, PersonMovieCredits(id=person_id)
        )

    def person_tv_credits(self, person_id):
        self.calls.append(("tv", person_id))
        if person_id == 1190668:
            return CHALAMET_TV
        return PersonTvCredits(id=person_id)

    def person(self, person_id):
        self.calls.append(("person", person_id))
        return PersonDetail(id=person_id, name="Kişi", profile_path="/face.jpg")


@pytest.fixture
def factory(tmp_path):
    engine = initialize_database(tmp_path / "people.sqlite3")
    try:
        yield create_session_factory(engine)
    finally:
        engine.dispose()


@pytest.fixture
def service(factory):
    return FollowedPeopleService(factory, language=lambda: "tr-TR")


def _save(factory, tmdb_id, title, status, kind=MediaType.MOVIE, credits=None):
    with factory.begin() as session:
        media = MediaRepository(session).upsert(tmdb_id, kind, title)
        if credits is not None:
            media.metadata_json = {"credits": credits}
        UserMediaRepository(session).set_status(media.id, status)


def test_pick_works_keeps_real_roles_only():
    directed = pick_works(VILLENEUVE_MOVIES, PersonTvCredits(id=1), "director")
    assert [row["id"] for row in directed] == [999, 1170608, 693134, 438631]

    acted = pick_works(CHALAMET_MOVIES, CHALAMET_TV, "actor")
    ids = {(row["kind"], row["id"]) for row in acted}
    assert ("movie", 5000) not in ids  # playing himself
    assert ("tv", 11) not in ids  # talk show guest
    assert ("tv", 10) in ids and ("movie", 5001) in ids

    with pytest.raises(ValueError):
        pick_works(VILLENEUVE_MOVIES, PersonTvCredits(id=1), "writer")


def test_follow_validates_and_unfollow_removes(service):
    service.follow(137427, "  Denis   Villeneuve ", "director")
    assert service.followed_ids() == {137427}
    with pytest.raises(ValueError):
        service.follow(0, "Kimse", "actor")
    with pytest.raises(ValueError):
        service.follow(5, "Kimse", "writer")
    service.unfollow(137427)
    service.unfollow(137427)
    assert service.followed_ids() == set()


def test_sync_saves_works_and_profile_then_waits(service, factory):
    client = FakeClient()
    service.follow(137427, "Denis Villeneuve", "director")
    service.follow(1190668, "Timothée Chalamet", "actor", "/tc.jpg")
    assert service.needs_sync(now=NOW)

    assert service.sync(client, now=NOW) == 2
    assert ("person", 137427) in client.calls
    assert ("person", 1190668) not in client.calls  # profile already known
    with factory() as session:
        row = session.get(FollowedPerson, 137427)
        assert row.profile_path == "/face.jpg"
        assert row.credits["language"] == "tr-TR"
        assert len(row.credits["works"]) == 4
    assert not service.needs_sync(now=NOW + timedelta(hours=1))
    assert service.needs_sync(now=NOW + CREDITS_TTL + timedelta(minutes=1))

    client.calls.clear()
    assert service.sync(client, now=NOW + timedelta(hours=1)) == 0
    assert client.calls == []


def test_language_change_and_role_change_fetch_again(factory):
    language = ["tr-TR"]
    service = FollowedPeopleService(factory, language=lambda: language[0])
    service.follow(1190668, "Timothée Chalamet", "actor", "/tc.jpg")
    service.sync(FakeClient(), now=NOW)
    language[0] = "en-US"
    assert service.needs_sync(now=NOW)
    service.sync(FakeClient(), now=NOW)
    assert not service.needs_sync(now=NOW)

    service.follow(1190668, "Timothée Chalamet", "director")
    assert service.needs_sync(now=NOW)
    with factory() as session:
        assert session.get(FollowedPerson, 1190668).credits is None


def test_network_error_keeps_earlier_people(service, factory):
    service.follow(137427, "Denis Villeneuve", "director")
    service.follow(1190668, "Timothée Chalamet", "actor", "/tc.jpg")
    with pytest.raises(NetworkError):
        service.sync(FakeClient(fail_on=1190668), now=NOW)
    with factory() as session:
        assert session.get(FollowedPerson, 137427).credits_synced_at == NOW
        assert session.get(FollowedPerson, 1190668).credits_synced_at is None


def test_overview_counts_watched_upcoming_and_news(service, factory):
    service.follow(137427, "Denis Villeneuve", "director")
    service.follow(1190668, "Timothée Chalamet", "actor", "/tc.jpg")
    service.sync(FakeClient(), now=NOW)
    _save(factory, 438631, "Dune", TrackingStatus.WATCHED)

    overview = service.overview(today=TODAY)
    by_id = {person.tmdb_id: person for person in overview.followed}
    denis = by_id[137427]
    assert denis.watched_count == 1
    assert len(denis.released) == 2
    assert [work.tmdb_id for work in denis.upcoming] == [1170608, 999]
    assert denis.latest_unwatched.tmdb_id == 693134

    news = [(item.work.tmdb_id, item.people) for item in overview.news]
    # Coming soon first, then lately released; shared works list both people.
    assert news[0] == (1170608, ("Timothée Chalamet", "Denis Villeneuve"))
    assert news[1] == (5001, ("Timothée Chalamet",))
    assert all(item.work.tmdb_id != 999 for item in overview.news)  # no date


def test_saved_works_leave_the_news(service, factory):
    service.follow(1190668, "Timothée Chalamet", "actor", "/tc.jpg")
    service.sync(FakeClient(), now=NOW)
    _save(factory, 5001, "Yeni Film", TrackingStatus.PLANNED)
    news = [item.work.tmdb_id for item in service.overview(today=TODAY).news]
    assert news == [1170608]


def test_suggestions_come_from_watched_credits(service, factory):
    def credits(director_id, actor_id, extra_order=0):
        return {
            "cast": [
                {"id": actor_id, "name": "Florence Pugh", "order": extra_order,
                 "profile_path": "/fp.jpg"},
                {"id": 77, "name": "Arka Plan", "order": 20},
            ],
            "crew": [{"id": director_id, "name": "Greta Gerwig", "job": "Director"}],
        }

    _save(factory, 1, "Bir", TrackingStatus.WATCHED, credits=credits(42, 7))
    _save(factory, 2, "İki", TrackingStatus.WATCHED, credits=credits(42, 7))
    _save(factory, 3, "Üç", TrackingStatus.WATCHED, credits=credits(42, 7))
    # A planned film does not count; a show being watched does.
    _save(factory, 4, "Dört", TrackingStatus.PLANNED, credits=credits(42, 7))
    _save(factory, 5, "Beş", TrackingStatus.WATCHING, MediaType.TV,
          credits=credits(43, 7))

    suggestions = service.overview(today=TODAY).suggestions
    assert [(item.tmdb_id, item.role, item.count) for item in suggestions] == [
        (7, "actor", 4), (42, "director", 3),
    ]
    assert suggestions[0].profile_path == "/fp.jpg"

    service.follow(7, "Florence Pugh", "actor")
    assert [item.tmdb_id for item in service.overview(today=TODAY).suggestions] == [42]


def test_set_watched_and_watchlist(service, factory):
    service.set_watched(
        "movie", 693134, True,
        {"title": "Dune: Bölüm İki", "poster_path": "/d2.jpg",
         "release_date": "2024-02-27"},
    )
    service.set_watched("movie", 693134, False)
    service.add_to_watchlist(
        {"mediaType": "tv", "id": 10, "title": "Bir Dizi", "posterPath": "/d.jpg"}
    )
    with factory() as session:
        repo = MediaRepository(session)
        users = UserMediaRepository(session)
        film = repo.get_by_tmdb(693134, MediaType.MOVIE)
        assert users.get(film.id).status == TrackingStatus.PLANNED
        assert film.release_date == date(2024, 2, 27)
        show = repo.get_by_tmdb(10, MediaType.TV)
        assert users.get(show.id).status is not None
    with pytest.raises(ValueError):
        service.set_watched("tv", 10, True)
    with pytest.raises(LookupError):
        service.set_watched("movie", 1, True)


def test_unfollow_cascades_nothing_else(service, factory):
    _save(factory, 438631, "Dune", TrackingStatus.WATCHED)
    service.follow(137427, "Denis Villeneuve", "director")
    service.unfollow(137427)
    with factory() as session:
        assert session.scalars(select(FollowedPerson)).all() == []
        assert MediaRepository(session).get_by_tmdb(438631, MediaType.MOVIE)
