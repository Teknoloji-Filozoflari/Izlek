"""Versions, devices, daily copies and restoring."""

import shutil
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from izlek_server import store as store_module
from izlek_server.store import (
    DATABASE_NAME,
    KEEP_BACKUPS,
    InvalidChange,
    Store,
    backup_if_due,
    backups,
    restore,
    write_backup,
)


@pytest.fixture
def store(tmp_path):
    made = Store(tmp_path / DATABASE_NAME)
    yield made
    made.close()


def library(store):
    return store.exchange(None, 0, [])["library_id"]


def push(store, key, value, base=0):
    change = {"key": key, "value": value, "base_version": base}
    return store.exchange(library(store), 0, [change])["accepted"]


def pull(store, cursor=0):
    return store.exchange(library(store), cursor, [])


def test_versions_grow_and_outdated_writes_are_refused(store):
    assert push(store, "title:movie:1", {"rating": 5}) == {"title:movie:1": 1}
    assert push(store, "title:movie:2", {"rating": 5}) == {"title:movie:2": 2}
    assert push(store, "title:movie:1", {"rating": 6}, base=1) == {"title:movie:1": 3}
    assert push(store, "title:movie:1", {"rating": 7}, base=1) == {}
    # The answer was lost and the device repeats itself.
    assert push(store, "title:movie:1", {"rating": 6}, base=1) == {"title:movie:1": 3}
    assert pull(store, 2)["records"] == [
        {"key": "title:movie:1", "value": {"rating": 6}, "version": 3}
    ]


def test_a_deletion_is_remembered(store):
    push(store, "title:movie:1", {"rating": 5})
    assert push(store, "title:movie:1", None, base=1) == {"title:movie:1": 2}
    assert push(store, "title:movie:1", {"rating": 5}, base=1) == {}
    assert pull(store)["records"][0]["value"] is None


def test_another_library_stores_nothing(store):
    change = {"key": "title:movie:1", "value": {}, "base_version": 0}
    answer = store.exchange("başka", 7, [change])
    assert answer["library_id"] != "başka"
    assert answer["accepted"] == {} and pull(store)["records"] == []


def test_an_older_file_put_in_place_by_hand_is_noticed(tmp_path):
    path = tmp_path / DATABASE_NAME
    store = Store(path)
    push(store, "title:movie:1", {"rating": 5})
    known = library(store)
    store.close()
    shutil.copy(path, tmp_path / "old")
    store = Store(path)
    push(store, "title:movie:2", {"rating": 5})
    store.close()
    shutil.copy(tmp_path / "old", path)
    store = Store(path)
    assert store.exchange(known, 2, [])["library_id"] != known
    store.close()


def test_pages_cover_everything_once(store, monkeypatch):
    monkeypatch.setattr(store_module, "PAGE_RECORDS", 3)
    monkeypatch.setattr(store_module, "PAGE_BYTES", 60)
    for number in range(1, 8):
        note = "x" * (100 if number == 4 else 1)
        push(store, f"title:movie:{number}", {"note": note})
    seen, cursor, more = [], 0, True
    while more:
        answer = pull(store, cursor)
        assert answer["records"]
        seen += [item["key"] for item in answer["records"]]
        cursor, more = answer["cursor"], answer["more"]
    assert seen == [f"title:movie:{number}" for number in range(1, 8)]


@pytest.mark.parametrize("changes", [
    None,
    ["x"],
    [{"key": "mood:1", "value": {}, "base_version": 0}],
    [{"key": "title:movie:1\n", "value": {}, "base_version": 0}],
    [{"key": "title:movie:1", "value": [], "base_version": 0}],
    [{"key": "title:movie:1", "value": {}, "base_version": -1}],
    [{"key": "title:movie:1", "value": {}, "base_version": True}],
    [{"key": "title:movie:1", "value": {"note": "\ud800"}, "base_version": 0}],
    [{"key": "title:movie:1", "value": {"n": "ş" * 600_000}, "base_version": 0}],
    [{"key": "title:movie:1", "value": {}, "base_version": 0}] * 2,
    [{"key": f"title:movie:{n}", "value": {}, "base_version": 0}
     for n in range(1, 502)],
])
def test_invalid_changes_store_nothing(store, changes):
    with pytest.raises(InvalidChange):
        store.exchange(library(store), 0, changes)
    assert pull(store)["records"] == []


def test_only_one_of_two_simultaneous_writers_wins(store):
    push(store, "title:movie:1", {"rating": 1})
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(
            lambda n: push(store, "title:movie:1", {"rating": n}, base=1), range(2, 10)
        ))
    assert sum(bool(answer) for answer in answers) == 1


def test_devices_and_a_changed_password(store, tmp_path):
    assert store.apply_password("parola-bir") is False
    token = store.add_device("Telefon")
    device = store.device_for(token)
    assert device and store.device_for("yanlış") is None
    assert [item["name"] for item in store.devices()] == ["Telefon"]
    for file in tmp_path.iterdir():
        assert token.encode() not in file.read_bytes()
        assert b"parola-bir" not in file.read_bytes()
    assert store.apply_password("parola-bir") is False and store.device_for(token)
    assert store.apply_password("parola-iki") is True
    assert store.device_for(token) is None
    assert store.remove_device(device) is False


def test_daily_copies_are_pruned_and_skip_quiet_days(store, tmp_path):
    day = datetime(2026, 1, 1, tzinfo=UTC)
    assert backup_if_due(tmp_path, now=day)
    assert backup_if_due(tmp_path, now=day + timedelta(hours=23)) is None
    assert backup_if_due(tmp_path, now=day + timedelta(days=2)) is None
    for number in range(1, 20):
        push(store, f"title:movie:{number}", {"rating": 5})
        assert backup_if_due(tmp_path, now=day + timedelta(days=2 + number))
    names = [item.name for item in backups(tmp_path)]
    assert len(names) == KEEP_BACKUPS
    assert names[0] == "izlek-server-20260122-000000.sqlite3"


def test_restoring_under_a_running_server(store, tmp_path):
    store.apply_password("parola-bir")
    removed = store.add_device("Eski")
    push(store, "title:movie:1", {"rating": 5})
    before = library(store)
    copy = write_backup(tmp_path, now=datetime(2026, 1, 1, tzinfo=UTC))
    store.remove_device(store.device_for(removed))
    store.apply_password("parola-iki")
    kept = store.add_device("Yeni")
    push(store, "title:movie:1", {"rating": 9}, base=1)

    restore(tmp_path, copy.name)

    assert library(store) != before
    assert pull(store)["records"][0]["value"] == {"rating": 5}
    # Access follows today's state, not the copy's.
    assert store.device_for(removed) is None and store.device_for(kept)
    assert store.apply_password("parola-iki") is False
    assert push(store, "title:movie:1", {"rating": 6}, base=1)
    assert len(backups(tmp_path)) == 2
    for name in ("../x", "izlek-server-20200101-000000.sqlite3"):
        with pytest.raises(FileNotFoundError):
            restore(tmp_path, name)


def test_restoring_the_oldest_of_a_full_folder(store, tmp_path):
    for number in range(KEEP_BACKUPS):
        write_backup(tmp_path, now=datetime(2026, 1, 1 + number, tzinfo=UTC))
    push(store, "title:movie:1", {"rating": 5})
    restore(tmp_path, backups(tmp_path)[-1].name)
    assert pull(store)["records"] == []
