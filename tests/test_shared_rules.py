"""Samples both the desktop and the phone app must agree on."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaItem, MediaType, UserMedia
from izlek.repositories.local import (
    EpisodeRepository,
    MediaRepository,
    SeasonRepository,
)
from izlek.services.continue_watching import ContinueWatchingService
from izlek.services.transfer import TransferError, TransferService
from izlek.services.tv_detail import TvDetailService
from izlek.services.upcoming_episodes import UpcomingEpisodesService
from izlek.sync.http import ServerError, parse_address
from izlek.sync.merge import DEFAULTS
from izlek.sync.records import apply_records, read_records

SPEC = Path(__file__).parents[1] / "sync-spec"


def _cases(name):
    return json.loads((SPEC / f"{name}.json").read_text(encoding="utf-8"))


def _name(case):
    return case["name"]


@pytest.fixture
def factory(tmp_path):
    engine = initialize_database(tmp_path / "izlek.sqlite3")
    yield create_session_factory(engine)
    engine.dispose()


def _apply(session, records):
    apply_records(session, {
        key: {**DEFAULTS.get(key.partition(":")[0], {}), **value}
        for key, value in records.items()
    })


@pytest.mark.parametrize("case", _cases("address"), ids=lambda case: case["typed"])
def test_shared_addresses(case):
    if case["origin"] is not None:
        assert parse_address(case["typed"]) == case["origin"]
        return
    with pytest.raises(ServerError) as caught:
        parse_address(case["typed"])
    assert caught.value.code == "address"


def _day(offset):
    return date.today() + timedelta(days=offset)


def _add_show(session, show):
    media = MediaRepository(session).upsert(
        show["id"], MediaType.TV, f"Dizi {show['id']}"
    )
    for row in show["seasons"]:
        season = SeasonRepository(session).upsert(media.id, row["number"])
        for number, air in row["episodes"]:
            EpisodeRepository(session).upsert(season.id, number, air_date=_day(air))
    if show.get("detail") is False:
        return
    media.metadata_json = {
        "detail": {
            "id": show["id"], "name": "", "original_name": "",
            "status": show["state"],
            "seasons": [
                {"id": row["number"] + 1, "season_number": row["number"], "name": "",
                 "episode_count": row["count"]}
                for row in show["seasons"]
            ],
        }
    }
    if "next" in show:
        season, episode, air = show["next"]
        media.metadata_json = {**media.metadata_json, "upcoming": {
            "status": show["state"],
            "next": {"season_number": season, "episode_number": episode,
                     "air_date": _day(air).isoformat(), "name": ""},
        }}


@pytest.mark.parametrize("case", _cases("shows"), ids=_name)
def test_shared_show_rules(case, factory):
    with factory.begin() as session:
        for show in case["shows"]:
            _add_show(session, show)
        _apply(session, case["records"])
    service = TvDetailService(object(), factory)
    if action := case.get("action"):
        service.set_episode_watched(
            action["show"], action["season"], action["episode"], action["watched"]
        )

    with factory() as session:
        found = {
            str(media.tmdb_id): user.status.value if user and user.status else None
            for media, user in MediaRepository(session).list_all_with_tracking()
        }
    assert found == case["status"]
    assert [
        [item.tmdb_id, item.season_number, item.episode_number,
         item.watched_count, item.aired_count]
        for item in ContinueWatchingService(factory).list_next()
    ] == case["continue"]
    schedule = UpcomingEpisodesService(factory).schedule()
    assert [
        [item.tmdb_id, item.season_number, item.episode_number, item.days_until,
         item.premiere, item.finale, item.behind]
        for item in schedule.episodes
    ] == case["upcoming"]
    assert [
        [item.tmdb_id, item.season_number] for item in schedule.announced
    ] == case["announced"]


def _named(records):
    """New lists get a random identity, so the samples name them."""
    names = {
        key.partition(":")[2]: value["name"]
        for key, value in records.items()
        if key.startswith(("list:", "tag:"))
    }
    result = {}
    for key, value in records.items():
        kind, _, identity = key.partition(":")
        if kind in ("list", "tag"):
            key = f"{kind}:{names[identity]}"
        elif key == "order:lists":
            value = {"ids": [names[item] for item in value["ids"]]}
        result[key] = value
    return result


@pytest.mark.parametrize("case", _cases("backup"), ids=_name)
def test_shared_backup_rules(case, factory, tmp_path):
    with factory.begin() as session:
        _apply(session, case["before"])
        session.execute(update(UserMedia).values(updated_at=datetime(2026, 5, 1)))
        before = read_records(session)
    path = tmp_path / "yedek.json"
    path.write_text(json.dumps(case["file"]), encoding="utf-8")
    service = TransferService(factory)

    if case["after"] is None:
        with pytest.raises(TransferError):
            service.import_file(path)
        with factory() as session:
            assert read_records(session) == before
            assert len(list(session.scalars(select(MediaItem)))) == 1
        return
    for _again in range(2):
        service.import_file(path)
        with factory() as session:
            assert _named(read_records(session)) == case["after"]
