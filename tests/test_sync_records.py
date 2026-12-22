"""Portable records: schema, reading, writing and validation."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

import izlek.db.engine as db_engine
from izlek.db.engine import create_database_engine, upgrade_database
from izlek.db.models import FollowedPerson, TrackingStatus, utc_now
from izlek.sync.records import SyncDataError, apply_records, kind_of, validate
from sync_support import Device, MemoryServer

TIME = "2026-01-01T10:00:00.000000Z"
A, B = (f"tag:{digit * 8}-0000-4000-8000-000000000000" for digit in "ab")


@pytest.fixture
def device(tmp_path):
    made = []

    def make(name):
        made.append(Device(tmp_path / f"{name}.sqlite3", MemoryServer()))
        return made[-1]

    yield make
    for item in made:
        item.engine.dispose()


def _tag(name, *items):
    return {
        "name": name,
        "created_at": TIME,
        "items": [{"media": media, "added_at": TIME} for media in items],
    }


def _apply(target, changes):
    with target.factory.begin() as session:
        apply_records(session, changes)


def test_upgrade_gives_existing_lists_and_tags_an_identity(tmp_path):
    engine = create_database_engine(tmp_path / "old.sqlite3")
    config = Config()
    config.set_main_option(
        "script_location", str(Path(db_engine.__file__).parent / "migrations")
    )
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0011_episode_ratings_favorites")
        connection.execute(text(
            "INSERT INTO media_item (id, tmdb_id, media_type, original_title) "
            "VALUES (1, 603, 'MOVIE', 'Matrix')"
        ))
        connection.execute(text(
            "INSERT INTO custom_list (id, name, sort_order) "
            "VALUES (1, 'Bir', 0), (2, 'İki', 1)"
        ))
        connection.execute(text("INSERT INTO tag (id, name) VALUES (1, 'Korku')"))
        connection.execute(text(
            "INSERT INTO custom_list_item (list_id, media_id, sort_order) "
            "VALUES (1, 1, 0)"
        ))
        connection.execute(text(
            "INSERT INTO media_tag (tag_id, media_id) VALUES (1, 1)"
        ))
    upgrade_database(engine)
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT name, sync_id FROM custom_list ORDER BY id")
        ).all()
        assert [row.name for row in rows] == ["Bir", "İki"]
        assert len({row.sync_id for row in rows}) == 2
        assert all(kind_of(f"list:{row.sync_id}") == "list" for row in rows)
        assert connection.scalar(text("SELECT sync_id FROM tag"))
        assert connection.scalar(text("SELECT count(*) FROM custom_list_item")) == 1
        assert connection.scalar(text("SELECT count(*) FROM media_tag")) == 1
    engine.dispose()


def test_a_full_library_survives_the_trip_to_an_empty_one(device):
    source, target = device("a"), device("b")
    source.edit(603, status=TrackingStatus.WATCHED, status_is_manual=True,
                watched_at=utc_now(), rewatch_count=2, personal_rating=9,
                personal_note="iyi", sort_order=1)
    source.edit(604, status=TrackingStatus.PLANNED, sort_order=0, favorite=True)
    source.edit(1399, "tv", status=TrackingStatus.WATCHING, dismissed=True)
    source.episodes(1399, [1, 2])
    first, second = source.lists.create("Bir"), source.lists.create("İki")
    source.lists.add(first, "movie", 604)
    source.lists.add(first, "movie", 603)
    source.lists.add(first, "tv", 1399)
    source.lists.reorder_list(second, first)
    source.tags.set_for_media("movie", 603, ["Korku", "Klasik"])
    with source.factory.begin() as session:
        session.add(FollowedPerson(tmdb_id=6384, name="Keanu Reeves", role="actor"))
    records = source.records()
    assert {kind_of(key) for key in records} == {
        "title", "episode", "list", "tag", "person", "order"
    }
    assert "Keanu" not in str(records) and "Ad 603" not in str(records)

    _apply(target, records)

    assert target.records() == records
    _apply(target, dict.fromkeys(records))
    assert target.records() == {}


def test_two_tags_can_swap_names(device):
    target = device("a")
    _apply(target, {A: _tag("Bir", "movie:1"), B: _tag("İki")})
    _apply(target, {A: _tag("İki", "movie:1"), B: _tag("Bir")})

    assert target.records() == {A: _tag("İki", "movie:1"), B: _tag("Bir")}


def test_applying_keeps_fetched_names(device):
    target = device("a")
    target.title(603, name="Matrix")
    _apply(target, {A: _tag("Bir", "movie:603", "movie:7")})
    with target.factory() as session:
        titles = dict(session.execute(
            text("SELECT tmdb_id, original_title FROM media_item")
        ).all())
    assert titles == {603: "Matrix", 7: "Film #7"}


@pytest.mark.parametrize("key, value", [
    ("episode:1:1:1", {"watched": 1, "watched_at": None, "favorite": False}),
    ("episode:1:1:1", {"watched": True, "watched_at": "dün", "favorite": False}),
    ("episode:1:1:1", {"watched": True, "favorite": False,
                       "watched_at": "2026-13-01T10:00:00.000000Z"}),
    (A, _tag("")),
    (A, _tag("Bir", "movie:0")),
    (A, _tag("Bir", "movie:1", "movie:1")),
    ("person:5", {"role": "singer", "followed_at": TIME}),
])
def test_broken_values_are_refused(key, value):
    with pytest.raises(SyncDataError):
        validate(key, value)


def test_unknown_keys_are_recognised_as_unknown():
    for key in ("mood:1", "title:game:5", "title:movie:x", "list:1", "order:people"):
        assert kind_of(key) is None
