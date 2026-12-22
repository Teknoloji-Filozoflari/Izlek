"""Two devices and a server: nothing is lost and both end up equal."""

import time

import pytest
from sqlalchemy import text

from izlek.db.models import MediaItem, TrackingStatus, UserMedia, utc_now
from izlek.repositories.local import MediaRepository
from izlek.sync.engine import MassDeletionError, SyncBusyError
from izlek.sync.records import SyncDataError
from sync_support import Device, MemoryServer


@pytest.fixture
def server():
    return MemoryServer()


@pytest.fixture
def devices(tmp_path, server):
    pair = [Device(tmp_path / f"{name}.sqlite3", server) for name in "ab"]
    yield pair
    for item in pair:
        item.engine.dispose()


def settle(*devices):
    """Sync in turn until every device has seen the others' changes."""
    for _ in range(3):
        for device in devices:
            assert device.sync().finished
    first, *others = [device.records() for device in devices]
    assert all(records == first for records in others)
    return first


def list_names(device):
    return sorted(
        value["name"]
        for key, value in device.records().items()
        if key.startswith("list:")
    )


def test_offline_changes_to_different_records_both_arrive(devices, server):
    a, b = devices
    a.edit(1, personal_rating=8)
    settle(a, b)
    a.edit(1, personal_note="güzel")
    b.edit(1, favorite=True)
    b.edit(2, "tv", status=TrackingStatus.PLANNED)
    settle(a, b)

    row = a.row(1)
    assert (row.personal_rating, row.personal_note, row.favorite) == (8, "güzel", True)
    assert a.row(2, "tv").status == TrackingStatus.PLANNED
    assert server.values() == a.records()


def test_a_finished_sync_leaves_nothing_to_send(devices, server):
    a, b = devices
    a.edit(1, status=TrackingStatus.WATCHED, watched_at=utc_now(), sort_order=0)
    a.lists.create("Bir")
    settle(a, b)
    before = server.sequence
    assert a.sync().sent == b.sync().sent == 0
    assert server.sequence == before


def test_same_rating_changed_twice_asks_and_keeps_the_local_value(devices):
    a, b = devices
    a.edit(1, personal_rating=5)
    settle(a, b)
    a.edit(1, personal_rating=8)
    b.edit(1, personal_rating=6, favorite=True)
    a.sync()
    report = b.sync()

    assert report.conflicts == 1
    assert b.row(1).personal_rating == 6
    b.title(1, name="Matrix")
    [conflict] = b.sync_engine.conflicts()
    assert (conflict.field, conflict.title) == ("rating", "Matrix")
    assert (conflict.local, conflict.server) == (6, 8)
    a.sync()
    assert a.row(1).favorite and a.row(1).personal_rating == 8

    b.sync_engine.resolve(conflict.key, "rating", "local")
    assert settle(a, b)["title:movie:1"]["rating"] == 6
    assert b.sync_engine.conflicts() == []


def test_choosing_the_server_value(devices):
    a, b = devices
    a.edit(1, personal_note="A")
    b.edit(1, personal_note="B", personal_rating=4)
    a.sync()
    b.sync()
    b.sync_engine.resolve("title:movie:1", "note", "server")

    value = settle(a, b)["title:movie:1"]
    assert (value["note"], value["rating"]) == ("A", 4)
    with pytest.raises(LookupError):
        b.sync_engine.resolve("title:movie:1", "note", "server")


def test_an_open_conflict_follows_both_sides(devices):
    a, b = devices
    a.edit(1, personal_rating=8)
    b.edit(1, personal_rating=6)
    a.sync()
    b.sync()
    a.edit(1, personal_rating=9)
    a.sync()
    b.edit(1, personal_rating=3)
    b.sync()

    [conflict] = b.sync_engine.conflicts()
    assert (conflict.local, conflict.server) == (3, 9)
    b.edit(1, personal_rating=9)
    assert b.sync().conflicts == 0


def test_deleted_records_do_not_come_back_from_an_old_device(devices):
    a, b = devices
    first = a.lists.create("Bir")
    a.lists.add(first, "movie", a_movie(a, 1))
    a.edit(5, favorite=True)
    a.tags.set_for_media("movie", 5, ["Korku"])
    settle(a, b)
    a.lists.delete(first)
    a.edit(5, favorite=False)
    a.tags.set_for_media("movie", 5, [])
    a.sync()
    b.edit(9, favorite=True)
    records = settle(b, a)

    assert list_names(b) == []
    assert "title:movie:5" not in records and "title:movie:9" in records


def a_movie(device, tmdb_id):
    device.title(tmdb_id)
    return tmdb_id


def list_id(device, name):
    """Row numbers differ between devices, so look the list up by name."""
    with device.factory() as session:
        return session.scalar(
            text("SELECT id FROM custom_list WHERE name = :name"), {"name": name}
        )


def test_a_list_edited_elsewhere_outlives_its_deletion(devices):
    a, b = devices
    first = a.lists.create("Bir")
    settle(a, b)
    a.lists.delete(first)
    a.sync()
    b.lists.add(list_id(b, "Bir"), "movie", a_movie(b, 7))
    settle(b, a)
    assert list_names(a) == ["Bir"]


def test_a_lost_answer_is_not_a_conflict(devices, server):
    a, b = devices
    a.edit(1, personal_rating=5)
    settle(a, b)
    a.edit(1, personal_rating=8)
    server.lose_next_answer = True
    with pytest.raises(ConnectionError):
        a.sync()
    a.edit(1, personal_rating=9)

    assert a.sync().conflicts == 0
    assert settle(a, b)["title:movie:1"]["rating"] == 9


def test_local_edit_during_a_request_is_kept_and_sent(devices, server):
    a, b = devices
    a.edit(1, personal_rating=5)
    server.before_next_push = lambda: a.edit(1, personal_rating=7, favorite=True)
    a.sync()
    value = settle(a, b)["title:movie:1"]
    assert (value["rating"], value["favorite"]) == (7, True)


def test_remote_write_between_pull_and_push(devices, server):
    a, b = devices
    a.edit(1, personal_rating=5)
    settle(a, b)
    a.edit(1, favorite=True)
    b.edit(1, personal_note="b")
    server.before_next_push = b.sync
    assert a.sync().finished
    value = settle(a, b)["title:movie:1"]
    assert (value["favorite"], value["note"]) == (True, "b")


def test_first_link_joins_two_full_libraries(devices):
    a, b = devices
    for device, ids in ((a, (1, 2)), (b, (2, 3))):
        made = device.lists.create("Korku" if device is a else "KORKU")
        for tmdb_id in ids:
            device.edit(tmdb_id, status=TrackingStatus.PLANNED, sort_order=tmdb_id)
            device.lists.add(made, "movie", tmdb_id)
        device.tags.set_for_media("movie", ids[0], ["Klasik"])
    records = settle(a, b)

    assert a.backups == b.backups == 1
    assert {key for key in records if key.startswith("title:")} == {
        "title:movie:1", "title:movie:2", "title:movie:3"
    }
    [joined] = [v for k, v in records.items() if k.startswith("list:")]
    assert {item["media"] for item in joined["items"]} == {
        "movie:1", "movie:2", "movie:3"
    }
    [tag] = [v for k, v in records.items() if k.startswith("tag:")]
    assert len(tag["items"]) == 2
    assert set(records["order:movie"]["ids"]) == {"movie:1", "movie:2", "movie:3"}


def test_no_link_without_a_backup(devices, server):
    a, _ = devices
    a.edit(1, favorite=True)

    def fail():
        raise OSError("disk dolu")

    a.sync_engine._backup = fail
    with pytest.raises(OSError):
        a.sync()
    assert server.records == {}


def test_an_empty_device_receives_everything(devices, server):
    a, b = devices
    for tmdb_id in range(1, 40):
        a.edit(tmdb_id, favorite=True)
    a.sync()
    b.sync()
    assert b.records() == a.records() == server.values()


@pytest.mark.parametrize("on_server", [True, False])
def test_mass_deletion_needs_consent(devices, server, on_server):
    a, b = devices
    for tmdb_id in range(1, 41):
        a.edit(tmdb_id, favorite=True)
    settle(a, b)
    with a.factory.begin() as session:
        for row in session.query(UserMedia).limit(21):
            session.delete(row)
    if on_server:
        device = a
    else:
        a.sync(allow_mass_delete=True)
        device = b
    count = len(server.values())
    with pytest.raises(MassDeletionError) as caught:
        device.sync()
    assert (caught.value.count, caught.value.total) == (21, 40)
    assert caught.value.on_server is on_server
    assert len(server.values()) == count
    device.sync(allow_mass_delete=True)
    assert len(device.records()) == 19


def test_server_restored_from_a_backup_joins_again(devices, server):
    a, b = devices
    a.edit(1, favorite=True)
    settle(a, b)
    backup = dict(server.records)
    a.edit(2, favorite=True)
    settle(a, b)
    server.records, server.sequence = backup, 1
    server.library_id = "library-2"
    assert set(settle(a, b)) == {"title:movie:1", "title:movie:2"}
    assert a.backups == 2


def test_fields_of_a_newer_version_survive_a_local_edit(devices, server):
    a, _ = devices
    a.edit(1, personal_rating=5)
    a.sync()
    key = "title:movie:1"
    server.put(key, {**server.records[key][0], "mood": "neşeli"})
    server.put("mood:1", {"text": "yeni tür"})
    a.sync()
    a.edit(1, personal_rating=6)
    a.sync()
    assert server.records[key][0]["mood"] == "neşeli"
    assert server.records[key][0]["rating"] == 6
    a.edit(1, personal_rating=None)
    a.sync()
    assert server.records[key][0]["mood"] == "neşeli"
    assert server.records["mood:1"][0] == {"text": "yeni tür"}


def test_a_broken_server_value_changes_nothing(devices, server):
    a, _ = devices
    a.edit(1, personal_rating=5)
    a.sync()
    before = a.records()
    server.put("title:movie:2", {**before["title:movie:1"], "favorite": True})
    server.put("title:movie:1", {**before["title:movie:1"], "rating": 99})
    with pytest.raises(SyncDataError, match="title:movie:1"):
        a.sync()
    assert a.records() == before


def test_renaming_two_lists_to_the_same_name(devices):
    a, b = devices
    a.lists.create("Bir")
    a.lists.create("İki")
    settle(a, b)
    a.lists.rename(list_id(a, "Bir"), "Ortak")
    b.lists.rename(list_id(b, "İki"), "Ortak")
    settle(a, b)
    assert list_names(a) == ["Ortak", "Ortak (2)"]


def test_swapped_tag_names_arrive(devices):
    a, b = devices
    one, two = a.tags.create("Bir"), a.tags.create("İki")
    settle(a, b)
    a.tags.rename(one, "geçici")
    a.tags.rename(two, "Bir")
    a.tags.rename(one, "İki")
    settle(a, b)


def _show(device, tmdb_id, episodes):
    """A tracked show whose metadata knows every episode."""
    from datetime import date

    device.edit(tmdb_id, "tv", status=TrackingStatus.WATCHING)
    device.episodes(tmdb_id, range(1, episodes + 1), watched=False)
    with device.factory.begin() as session:
        media = MediaRepository(session).get_by_tmdb(tmdb_id, "TV")
        media.metadata_json = {"detail": {
            "id": tmdb_id, "name": "Dizi", "original_name": "Dizi",
            "seasons": [{"id": 1, "name": "1", "season_number": 1,
                         "episode_count": episodes}],
        }}
        session.execute(text(
            "UPDATE episode SET air_date = :day"), {"day": date(2020, 1, 1)})


def test_episodes_watched_on_two_devices_finish_the_show(devices):
    a, b = devices
    for device in devices:
        _show(device, 1399, 4)
    settle(a, b)
    a.episodes(1399, [1, 2])
    b.episodes(1399, [3, 4])
    settle(a, b)
    assert a.row(1399, "tv").status == TrackingStatus.WATCHED


def test_synced_episodes_do_not_bring_a_removed_show_back(devices):
    a, b = devices
    for device in devices:
        device.episodes(1399, [1])
    settle(a, b)
    a.episodes(1399, [2])
    b.episodes(1399, [3])
    settle(a, b)
    assert "title:tv:1399" not in a.records()


def test_a_wrong_clock_does_not_decide(devices):
    from datetime import timedelta

    a, b = devices
    a.edit(1, status=TrackingStatus.PLANNED)
    settle(a, b)
    a.edit(1, updated_at=utc_now() + timedelta(days=4000))
    b.edit(1, status=TrackingStatus.WATCHING)
    settle(a, b)
    assert a.row(1).status == TrackingStatus.WATCHING


def test_disconnecting_keeps_both_copies(devices, server):
    a, _ = devices
    a.edit(1, favorite=True)
    a.sync()
    a.sync_engine.disconnect()
    assert a.records() == server.values() != {}
    a.sync()
    assert a.backups == 2


def test_a_large_library_syncs_in_pages(devices, server):
    a, b = devices
    server.page = 700
    with a.factory.begin() as session:
        session.add_all(
            MediaItem(tmdb_id=n, media_type="TV", original_title=str(n))
            for n in range(1, 101)
        )
    records = {
        f"episode:{show}:{season}:{number}": {
            "watched": True,
            "watched_at": "2026-01-01T10:00:00.000000Z",
            "favorite": False,
        }
        for show in range(1, 101)
        for season in range(1, 6)
        for number in range(1, 21)
    }
    from izlek.sync.records import apply_records

    with a.factory.begin() as session:
        apply_records(session, records)
    started = time.monotonic()
    a.sync()
    b.sync()
    assert b.records() == records
    assert max(len(request.changes) for request in server.requests) == 500
    # Generous: this guards against per-row queries, not a slow CI machine.
    assert time.monotonic() - started < 60


def test_only_one_synchronisation_runs_at_a_time(devices, server):
    a, _ = devices
    a.edit(1, favorite=True)
    refused = []

    def again():
        with pytest.raises(SyncBusyError):
            a.sync()
        refused.append(True)

    server.before_next_push = again
    a.sync()
    assert refused == [True]
    assert a.sync().finished
