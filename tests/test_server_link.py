"""Linking this device with a server and giving the link up again."""

import httpx
import pytest

from izlek.db.models import SyncState
from izlek.security.token_store import ServerKeyStore
from izlek.services.server_link import BackupFailedError, ServerLink
from izlek.sync.http import ServerError
from sync_support import Device, HttpServer, MemoryServer


class Keyring:
    def __init__(self):
        self.values = {}

    def get_password(self, service, account):
        return self.values.get((service, account))

    def set_password(self, service, account, value):
        self.values[(service, account)] = value

    def delete_password(self, service, account):
        del self.values[(service, account)]


@pytest.fixture
def server():
    return HttpServer()


@pytest.fixture
def device(tmp_path):
    return Device(tmp_path / "one.sqlite3", MemoryServer())


def make_link(device, server, tmp_path, *, keyring=None, backup=lambda: None):
    store = ServerKeyStore(tmp_path / "server-key", keyring)
    store.keyring = keyring  # Never the real one of the machine running the tests.
    return ServerLink(
        backup, device.factory, store=store, http=httpx.MockTransport(server)
    )


@pytest.mark.parametrize("keyring", [None, Keyring()])
def test_the_link_survives_a_restart_and_the_password_is_not_kept(
    device, server, tmp_path, keyring
):
    link = make_link(device, server, tmp_path, keyring=keyring)
    assert link.load() == ""
    assert link.connect("sunucu", server.password) == "http://sunucu:8095"
    device.edit(603, personal_rating=8)
    assert link.waiting() == 1
    assert link.sync().sent == 1 and link.waiting() == 0

    again = make_link(device, server, tmp_path, keyring=keyring)
    assert again.load() == "http://sunucu:8095"
    assert again.sync().finished and again.last_success()
    saved = str(keyring.values) if keyring else (tmp_path / "server-key").read_text()
    assert server.password not in saved
    if keyring is None:
        assert (tmp_path / "server-key").stat().st_mode & 0o077 == 0


def test_disconnecting_removes_the_device_but_no_records(device, server, tmp_path):
    keyring = Keyring()
    link = make_link(device, server, tmp_path, keyring=keyring)
    link.connect("sunucu", server.password)
    device.edit(603, personal_rating=8)
    link.sync()
    link.disconnect()
    assert server.tokens == {} and not keyring.values
    assert device.row(603).personal_rating == 8
    assert "title:movie:603" in server.memory.records
    assert make_link(device, server, tmp_path, keyring=keyring).load() == ""
    with pytest.raises(ServerError):
        link.sync()


def test_disconnecting_works_without_the_server(device, server, tmp_path):
    link = make_link(device, server, tmp_path)
    link.connect("sunucu", server.password)
    server.down = True
    link.disconnect()
    assert make_link(device, server, tmp_path).load() == ""


def test_no_backup_no_first_link(device, server, tmp_path):
    def broken():
        raise OSError("disk dolu")

    link = make_link(device, server, tmp_path, backup=broken)
    link.connect("sunucu", server.password)
    device.edit(603, personal_rating=8)
    with pytest.raises(BackupFailedError) as caught:
        link.sync()
    assert caught.value.undone
    assert server.memory.records == {} and server.tokens == {}
    assert make_link(device, server, tmp_path).load() == ""


def test_a_failed_backup_later_keeps_the_link(device, server, tmp_path):
    broken = []

    def backup():
        if broken:
            raise OSError("disk dolu")

    link = make_link(device, server, tmp_path, backup=backup)
    link.connect("sunucu", server.password)
    link.sync()
    broken.append(True)
    server.memory.library_id = "yedekten-donen"
    with pytest.raises(BackupFailedError) as caught:
        link.sync()
    assert not caught.value.undone
    assert make_link(device, server, tmp_path).load()
    with device.factory() as session:
        assert session.get(SyncState, 1).library_id != "yedekten-donen"


def test_a_removed_device_is_told_and_can_return(device, server, tmp_path):
    link = make_link(device, server, tmp_path)
    link.connect("sunucu", server.password)
    link.sync()
    server.tokens.clear()
    device.edit(603, personal_rating=8)
    with pytest.raises(ServerError) as caught:
        link.sync()
    assert caught.value.code == "signed_out"
    link.connect("sunucu", server.password)
    assert link.sync().sent == 1
