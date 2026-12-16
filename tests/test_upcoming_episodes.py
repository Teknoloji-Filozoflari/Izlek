"""Upcoming episodes: offline schedule and the daily TMDb check."""

from datetime import date, datetime, timedelta

import pytest

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaItem, MediaType, TrackingStatus
from izlek.repositories.local import (
    EpisodeRepository,
    MediaRepository,
    SeasonRepository,
    UserMediaRepository,
)
from izlek.services.upcoming_episodes import UpcomingEpisodesService
from izlek.tmdb.client import AuthenticationError, NetworkError, NotFoundError
from izlek.tmdb.models import SeasonDetail, TvDetail

TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 9, 0)


@pytest.fixture
def factory(tmp_path):
    engine = initialize_database(tmp_path / "upcoming.sqlite3")
    yield create_session_factory(engine)
    engine.dispose()


def add_show(
    factory,
    tmdb_id,
    title,
    status=TrackingStatus.WATCHING,
    *,
    episodes=(),
    watched=(),
    metadata=None,
    dismissed=False,
):
    """Save a show with (season, episode, air_date) rows; mark ``watched`` ones."""
    with factory.begin() as session:
        media = MediaRepository(session).upsert(
            tmdb_id,
            MediaType.TV,
            title,
            original_language="en",
            metadata_json=metadata,
        )
        users = UserMediaRepository(session)
        users.set_status(media.id, status)
        if dismissed:
            users.set_dismissed(media.id, True)
        seasons = SeasonRepository(session)
        repo = EpisodeRepository(session)
        for season_number, episode_number, aired in episodes:
            season = seasons.upsert(media.id, season_number)
            episode = repo.upsert(
                season.id, episode_number, air_date=aired, name=f"E{episode_number}"
            )
            if (season_number, episode_number) in watched:
                repo.set_watched(episode.id, True)
        return media.id


def day(offset):
    return TODAY + timedelta(days=offset)


def test_schedule_keeps_window_sorts_and_flags(factory):
    detail = {"detail": {"seasons": [{"season_number": 2, "episode_count": 3}]}}
    add_show(
        factory,
        1,
        "Alpha",
        episodes=[
            (1, 1, day(-30)),
            (1, 2, day(-20)),
            (2, 1, day(2)),
            (2, 2, day(9)),
            (2, 3, day(40)),
        ],
        watched={(1, 1)},
        metadata=detail,
    )
    add_show(factory, 2, "Beta", episodes=[(1, 5, day(0)), (1, 4, day(-1))])
    service = UpcomingEpisodesService(factory)

    week = service.schedule(days=7, today=TODAY)
    assert [(e.title, e.season_number, e.episode_number) for e in week.episodes] == [
        ("Beta", 1, 5),
        ("Alpha", 2, 1),
    ]
    beta, alpha = week.episodes
    assert beta.days_until == 0 and not beta.premiere and beta.behind == 0
    assert alpha.premiere and alpha.behind == 1 and alpha.started
    assert alpha.episode_title == "E1"

    quarter = service.schedule(days=90, today=TODAY)
    finale = [e for e in quarter.episodes if e.episode_number == 3][0]
    assert finale.finale and finale.days_until == 40
    assert len(quarter.episodes) == 4


def test_watched_dismissed_specials_and_ignored_shows_stay_out(factory):
    add_show(factory, 1, "Seen", episodes=[(1, 1, day(1))], watched={(1, 1)})
    add_show(factory, 2, "Hidden", episodes=[(1, 1, day(1))], dismissed=True)
    add_show(factory, 3, "Special", episodes=[(0, 1, day(1))])
    add_show(factory, 4, "Untracked", status=None, episodes=[(1, 1, day(1))])
    with factory.begin() as session:
        MediaRepository(session).upsert(5, MediaType.MOVIE, "Film")
    assert UpcomingEpisodesService(factory).schedule(today=TODAY).episodes == []


def test_planned_shows_only_when_asked(factory):
    add_show(factory, 1, "Later", TrackingStatus.PLANNED, episodes=[(1, 1, day(3))])
    service = UpcomingEpisodesService(factory)
    assert service.schedule(today=TODAY).episodes == []
    (episode,) = service.schedule(today=TODAY, include_planned=True).episodes
    assert not episode.started and episode.behind == 0


def test_stored_next_episode_finale_and_provider(factory):
    metadata = {
        "providers": {
            "results": {"TR": {"flatrate": [{"provider_name": "Netflix"}]}}
        },
        "upcoming": {
            "checked_at": NOW.isoformat(),
            "status": "Returning Series",
            "next": {
                "season_number": 3,
                "episode_number": 8,
                "air_date": day(5).isoformat(),
                "name": "The End",
            },
            "finales": [[3, 8]],
        },
    }
    add_show(factory, 7, "Gamma", metadata=metadata)
    schedule = UpcomingEpisodesService(factory).schedule(today=TODAY, region="TR")
    (episode,) = schedule.episodes
    assert (episode.season_number, episode.episode_number) == (3, 8)
    assert episode.finale and episode.provider == "Netflix"
    assert episode.episode_title == "The End"
    assert schedule.checked_at == NOW
    assert schedule.announced == []


def test_announced_lists_continuing_shows_without_dates(factory):
    detail = {
        "detail": {
            "status": "Returning Series",
            "seasons": [
                {"season_number": 1, "episode_count": 2},
                {"season_number": 2, "episode_count": 0},
            ],
        }
    }
    add_show(factory, 1, "Waiting", episodes=[(1, 1, day(-90))], metadata=detail)
    add_show(
        factory,
        2,
        "Over",
        episodes=[(1, 1, day(-90))],
        metadata={"detail": {"status": "Ended"}},
    )
    schedule = UpcomingEpisodesService(factory).schedule(today=TODAY)
    assert [(a.title, a.season_number) for a in schedule.announced] == [("Waiting", 2)]


class FakeClient:
    def __init__(self, details, seasons=None, fail=None):
        self.details = details
        self.seasons = seasons or {}
        self.fail = fail or {}
        self.calls = []

    def tv(self, tmdb_id, language=None):
        self.calls.append(("tv", tmdb_id))
        if tmdb_id in self.fail:
            raise self.fail[tmdb_id]
        return TvDetail.model_validate(self.details[tmdb_id])

    def tv_season(self, tmdb_id, season_number, language=None):
        self.calls.append(("season", tmdb_id, season_number, language))
        return SeasonDetail.model_validate(self.seasons[(tmdb_id, season_number)])


def tv_payload(tmdb_id, status="Returning Series", upcoming=None):
    return {
        "id": tmdb_id,
        "name": "Show",
        "original_name": "Show",
        "status": status,
        "seasons": [
            {"id": 10, "season_number": 1, "name": "S1", "episode_count": 2},
        ],
        "next_episode_to_air": upcoming,
    }


def test_refresh_saves_next_episode_and_season(factory):
    media_id = add_show(factory, 1, "Delta", metadata={"detail": {"keep": True}})
    client = FakeClient(
        {
            1: tv_payload(
                1,
                upcoming={
                    "id": 99,
                    "season_number": 1,
                    "episode_number": 2,
                    "air_date": day(4).isoformat(),
                    "name": "Two",
                },
            )
        },
        {
            (1, 1): {
                "id": 10,
                "season_number": 1,
                "name": "S1",
                "episodes": [
                    {"id": 98, "episode_number": 1, "name": "One",
                     "air_date": day(-3).isoformat()},
                    {"id": 99, "episode_number": 2, "name": "Two",
                     "air_date": day(4).isoformat(), "episode_type": "finale"},
                ],
            }
        },
    )
    service = UpcomingEpisodesService(factory)
    assert service.needs_refresh(now=NOW)
    assert service.refresh(client, now=NOW) == 1
    assert ("season", 1, 1, "en") in client.calls
    assert not service.needs_refresh(now=NOW + timedelta(hours=2))

    with factory() as session:
        media = session.get(MediaItem, media_id)
        assert media.metadata_json["detail"] == {"keep": True}
        assert media.metadata_json["upcoming"]["finales"] == [[1, 2]]
        assert media.last_synced_at is None
    (episode,) = service.schedule(today=TODAY).episodes
    assert episode.finale and episode.days_until == 4

    client.calls.clear()
    assert service.refresh(client, now=NOW + timedelta(hours=1)) == 0
    assert client.calls == []
    assert service.refresh(client, now=NOW + timedelta(hours=1), force=True) == 1
    assert service.refresh(client, now=NOW + timedelta(hours=26)) == 1


def test_refresh_skips_finished_and_missing_shows(factory):
    add_show(factory, 1, "Done", metadata={"detail": {"status": "Ended"}})
    add_show(factory, 2, "Gone")
    add_show(factory, 3, "Fine")
    client = FakeClient(
        {3: tv_payload(3)}, fail={2: NotFoundError("missing")}
    )
    service = UpcomingEpisodesService(factory)
    assert service.refresh(client, now=NOW) == 1
    assert ("tv", 1) not in client.calls
    schedule = service.schedule(today=TODAY)
    assert [a.title for a in schedule.announced] == ["Fine"]


@pytest.mark.parametrize("error", [NetworkError("down"), AuthenticationError("no")])
def test_refresh_raises_network_and_auth_errors(factory, error):
    add_show(factory, 1, "Echo")
    with pytest.raises(type(error)):
        UpcomingEpisodesService(factory).refresh(
            FakeClient({}, fail={1: error}), now=NOW
        )
