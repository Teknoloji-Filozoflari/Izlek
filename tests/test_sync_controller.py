"""When the desktop synchronises and what Settings → Sunucu shows."""

import threading
import time

import httpx
import pytest
from PySide6.QtCore import QObject, Qt, QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication

from izlek.i18n import AVAILABLE_LOCALES, set_locale, t
from izlek.security.token_store import ServerKeyStore, StoredToken
from izlek.services.metadata_fill import MetadataFillService
from izlek.services.server_link import ServerLink
from izlek.ui.controllers.sync_controller import SyncController
from sync_support import Device, HttpServer, MemoryServer
from test_awards_ui import _items, _wait_for
from test_metadata_fill import Client


# Continues as soon as the work is done; only a real hang uses all of it. A build
# machine with a slow disk needs more than five seconds for a first link.
PATIENCE = 30_000


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


class Tokens:
    def load(self):
        return StoredToken("test-only", "keyring")


class Desk:
    """A desktop whose timer only moves when the test says so."""

    def __init__(self, path, server, backup=lambda: None):
        QGuiApplication.instance() or QGuiApplication([])
        set_locale("tr")
        self.server = server
        self.clock = Clock()
        self.device = Device(path / "desk.sqlite3", MemoryServer())
        self.other = Device(path / "other.sqlite3", server.memory)
        store = ServerKeyStore(path / "server-key")
        store.keyring = None
        self.client = Client()
        self.controller = SyncController(
            link=ServerLink(
                backup,
                self.device.factory,
                store=store,
                http=httpx.MockTransport(server),
            ),
            fill=MetadataFillService(self.device.factory),
            token_store=Tokens(),
            client_factory=lambda token: self.client,
            clock=self.clock,
        )
        self.controller._timer.setInterval(10**8)

    def settle(self):
        controller = self.controller
        assert _wait_for(
            lambda: not controller._job and not controller._fill_running, PATIENCE
        )

    def connect(self, password="gizli-parola"):
        self.controller.connectTo("sunucu", password)
        self.settle()

    def later(self, seconds):
        self.clock.now += seconds
        self.controller.tick()
        self.settle()


@pytest.fixture
def desk(tmp_path):
    made = Desk(tmp_path, HttpServer())
    yield made
    made.controller.close()


def test_connecting_synchronises_and_completes_titles(desk):
    desk.other.edit(603, personal_rating=9)
    desk.other.sync()
    changed, titles = [], []
    desk.controller.dataChanged.connect(lambda: changed.append(True))
    desk.controller.titlesChanged.connect(titles.append)
    desk.controller.start()
    desk.settle()
    assert not desk.controller.linked
    desk.connect("yanlış")
    assert not desk.controller.linked
    assert desk.controller.errorText == t("server.error.password")
    desk.connect()
    assert desk.controller.linked
    assert desk.controller.statusKind == "ok"
    assert desk.controller.lastSync.startswith("Son eşitleme: bugün")
    assert desk.controller.errorText == ""
    assert desk.device.row(603).personal_rating == 9
    assert titles == [["movie:603"]] and changed
    assert ("movie", 603) in desk.client.calls


def test_a_change_goes_out_after_five_quiet_seconds(desk):
    desk.connect()
    desk.later(1)
    desk.later(6)
    quiet = desk.server.requests
    desk.device.edit(603, personal_rating=7)
    desk.later(1)
    desk.later(3)
    assert desk.server.requests == quiet
    desk.later(3)
    assert desk.server.memory.values()["title:movie:603"]["rating"] == 7
    # The synchronisation's own writes must not start another one.
    after = desk.server.requests
    for _ in range(5):
        desk.later(10)
    assert desk.server.requests == after


def test_the_library_is_checked_every_five_minutes(desk):
    desk.connect()
    desk.other.edit(604, personal_rating=5)
    desk.other.sync()
    desk.later(290)
    assert "title:movie:604" not in desk.device.records()
    desk.later(20)
    desk.later(2)
    assert desk.device.records()["title:movie:604"]["rating"] == 5


def test_coming_to_the_front_synchronises_but_not_repeatedly(desk):
    desk.connect()
    active = Qt.ApplicationState.ApplicationActive
    before = desk.server.requests
    desk.controller.applicationStateChanged(active)
    desk.settle()
    assert desk.server.requests == before
    desk.clock.now += 31
    desk.controller.applicationStateChanged(active)
    desk.settle()
    assert desk.server.requests > before


def test_offline_changes_wait_and_retries_slow_down(desk):
    desk.connect()
    desk.server.down = True
    desk.device.edit(603, personal_rating=7)
    desk.later(1)
    desk.later(6)
    assert desk.controller.statusKind == "offline"
    assert desk.controller.statusText == t("server.offline_waiting")
    tries = desk.server.requests
    waits = []
    waited = 0
    while len(waits) < 5:
        desk.later(30)
        waited += 30
        if desk.server.requests != tries:
            waits.append(waited)
            tries, waited = desk.server.requests, 0
    assert waits == sorted(waits) and waits[-1] == 900
    # Another edit while offline does not add attempts.
    desk.device.edit(604, personal_rating=7)
    desk.later(1)
    desk.later(6)
    assert desk.server.requests == tries
    desk.server.down = False
    desk.controller.syncNow()
    desk.settle()
    assert desk.controller.statusKind == "ok"
    assert "title:movie:604" in desk.server.memory.values()


def test_a_removed_device_asks_for_the_password_and_stops_trying(desk):
    desk.connect()
    desk.server.tokens.clear()
    desk.later(400)
    assert desk.controller.needsPassword
    tries = desk.server.requests
    desk.later(5000)
    assert desk.server.requests == tries
    desk.connect()
    assert not desk.controller.needsPassword
    assert desk.controller.statusKind == "ok"


def test_mass_deletion_waits_for_consent(desk):
    for number in range(1, 41):
        desk.device.edit(number, personal_rating=5)
    desk.connect()
    for number in range(1, 31):
        desk.device.edit(number, personal_rating=None)
    desk.later(1)
    desk.later(6)
    assert "30" in desk.controller.deletionText
    assert desk.controller.statusKind == "attention"
    tries = desk.server.requests
    desk.later(1000)
    assert desk.server.requests == tries
    assert len(desk.server.memory.values()) == 40
    desk.controller.approveDeletion()
    desk.settle()
    assert desk.controller.deletionText == ""
    assert len(desk.server.memory.values()) == 10


def test_a_failed_backup_leaves_everything_unlinked(tmp_path):
    def broken():
        raise OSError("disk dolu")

    desk = Desk(tmp_path, HttpServer(), broken)
    try:
        desk.connect()
        assert not desk.controller.linked
        assert desk.controller.errorText == t("server.error.backup")
        assert desk.server.memory.records == {}
    finally:
        desk.controller.close()


def test_devices_and_disconnecting(desk):
    desk.connect()
    desk.server.tokens["eski"] = "Eski bilgisayar"
    desk.controller.loadDevices()
    desk.settle()
    names = {row["name"]: row["current"] for row in desk.controller.devices}
    assert names.pop("Eski bilgisayar") is False and list(names.values()) == [True]
    desk.controller.removeDevice("eski")
    desk.settle()
    assert len(desk.controller.devices) == 1
    desk.controller.disconnectServer()
    desk.settle()
    assert not desk.controller.linked and desk.server.tokens == {}
    tries = desk.server.requests
    desk.later(5000)
    assert desk.server.requests == tries


def test_what_the_user_asks_is_not_lost_behind_a_silent_check(desk):
    desk.connect()
    gate = threading.Event()
    waiting = desk.controller._link.waiting
    desk.controller._link.waiting = lambda: gate.wait(5) and waiting()
    desk.controller._submit("check", desk.controller._link.waiting)
    desk.controller.syncNow()
    assert desk.controller.busy
    before = desk.server.requests
    gate.set()
    desk.settle()
    assert desk.server.requests > before


def test_a_hanging_server_does_not_hold_up_quitting(desk):
    desk.connect()
    gate = threading.Event()
    desk.controller._link.sync = lambda **_: gate.wait(20)
    desk.controller.syncNow()
    started = time.monotonic()
    desk.controller.close()
    assert time.monotonic() - started < 4
    gate.set()


def _conflict(desk, note="Buradaki not"):
    desk.device.edit(603, personal_note="Ortak")
    desk.connect()
    desk.other.sync()
    desk.other.edit(603, personal_note="Diğer cihazdaki not")
    desk.other.sync()
    desk.device.edit(603, personal_note=note)
    desk.controller.syncNow()
    desk.settle()


@pytest.mark.parametrize("keep, result", [
    ("local", "Buradaki not"), ("server", "Diğer cihazdaki not"),
])
def test_choosing_between_two_notes(desk, keep, result):
    _conflict(desk)
    assert desk.controller.conflictCount == 1
    desk.controller.loadConflicts()
    desk.settle()
    [row] = desk.controller.conflicts
    assert (row["local"], row["server"]) == ("Buradaki not", "Diğer cihazdaki not")
    desk.controller.resolve(row["key"], row["field"], keep)
    desk.settle()
    desk.later(1)
    assert desk.controller.conflictCount == 0
    assert desk.device.row(603).personal_note == result
    assert desk.server.memory.values()["title:movie:603"]["note"] == result


class Shell:
    """The real window with this desk's controller."""

    def __init__(self, desk, monkeypatch, tmp_path):
        from izlek.app import create_application
        from izlek.ui.controllers.token_controller import TokenController

        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
        self.warnings = []
        self.controller = desk.controller
        self.previous = qInstallMessageHandler(self._collect)
        self.application, self.engine, self.window = create_application(
            token_controller=TokenController(store=Tokens()),
            sync_controller=desk.controller,
        )
        desk.settle()

    def _collect(self, kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            self.warnings.append(message)

    def open(self, index):
        from PySide6.QtCore import Q_ARG, QMetaObject

        QMetaObject.invokeMethod(self.window, "navigate", Q_ARG("QVariant", index))
        self.application.processEvents()

    def item(self, name):
        [found] = _items(self.window, name)[:1] or [None]
        return found

    def click(self, name):
        from PySide6.QtCore import QMetaObject

        assert self.item(name).isEnabled(), name
        QMetaObject.invokeMethod(self.item(name), "clicked")
        self.application.processEvents()

    def close(self):
        self.controller.setParent(None)  # The desk closes it, not the engine.
        self.window.close()
        self.application.processEvents()
        qInstallMessageHandler(self.previous)


def test_the_settings_card(desk, monkeypatch, tmp_path):
    shell = Shell(desk, monkeypatch, tmp_path)
    try:
        shell.open(5)
        assert shell.item("serverForm").isVisible()
        assert not shell.item("serverConnectButton").isEnabled()
        shell.item("serverAddressInput").setProperty("text", "sunucu")
        shell.item("serverPasswordInput").setProperty("text", desk.server.password)
        shell.click("serverConnectButton")
        desk.settle()
        assert not shell.item("serverForm").isVisible()
        assert shell.item("serverPasswordInput").property("text") == ""
        assert shell.item("serverAddressLabel").property("text") == "http://sunucu:8095"
        assert shell.item("serverStatus").property("text") == "Bağlı"

        shell.click("serverDevicesButton")
        desk.settle()
        assert not shell.item("serverRemoveDevice").isVisible()  # only this device

        desk.server.tokens.clear()
        shell.click("serverSyncButton")
        desk.settle()
        assert shell.item("serverForm").isVisible()
        assert shell.item("serverAddressInput").property("text") == "http://sunucu:8095"
        shell.item("serverPasswordInput").setProperty("text", desk.server.password)
        shell.click("serverConnectButton")
        desk.settle()

        shell.click("serverDisconnectButton")
        shell.click("serverDisconnectConfirmButton")
        desk.settle()
        assert shell.item("serverForm").isVisible()
        assert not shell.warnings
    finally:
        shell.close()


def _under(item, name):
    found = [item] if item.objectName() == name else []
    for child in item.childItems():
        found += _under(child, name)
    return found


def test_the_conflict_window(desk, monkeypatch, tmp_path):
    _conflict(desk, "<b>kalın</b> değil")
    shell = Shell(desk, monkeypatch, tmp_path)
    try:
        shell.open(5)
        shell.click("serverReviewButton")
        desk.settle()
        dialog = shell.window.findChild(QObject, "serverConflictsDialog")
        assert dialog.property("opened") or _wait_for(
            lambda: dialog.property("opened"), PATIENCE
        )
        content = dialog.property("contentItem")
        assert _wait_for(lambda: _under(content, "keepServerButton"), PATIENCE)
        [button] = _under(content, "keepServerButton")
        from PySide6.QtCore import QMetaObject

        QMetaObject.invokeMethod(button, "clicked")
        desk.settle()
        assert desk.device.row(603).personal_note == "Diğer cihazdaki not"
        assert not shell.item("serverConflicts").isVisible()
        assert not shell.warnings
    finally:
        shell.close()


def test_an_open_movie_follows_other_devices_but_not_while_writing(
    desk, monkeypatch, tmp_path
):
    desk.device.edit(603, personal_note="Eski")
    desk.connect()
    desk.other.sync()
    shell = Shell(desk, monkeypatch, tmp_path)
    try:
        personal = shell.engine.rootContext().contextProperty("personalController")
        opened = []
        personal.recordLoaded.connect(lambda *key: opened.append(key))
        shell.window.openMediaDetail("movie", 603)
        review = shell.item("moviePersonalReview")
        movie = shell.engine.rootContext().contextProperty("movieController")
        assert _wait_for(lambda: opened and not movie.property("busy"), PATIENCE)
        opened.clear()

        desk.other.edit(603, personal_note="Yeni")
        desk.other.sync()
        desk.controller.syncNow()
        desk.settle()
        assert _wait_for(lambda: ("movie", 603) in opened, PATIENCE)

        review.setProperty("dirty", True)
        assert desk.controller.held
        desk.other.edit(603, personal_note="Daha yeni")
        desk.other.sync()
        desk.later(1000)
        desk.later(1000)
        assert desk.device.row(603).personal_note == "Yeni"
        # Saving the draft now meets the other note instead of replacing it.
        desk.device.edit(603, personal_note="Taslağım")
        review.setProperty("dirty", False)
        desk.later(1000)
        desk.later(1000)
        assert desk.controller.conflictCount == 1
        assert desk.device.row(603).personal_note == "Taslağım"
    finally:
        shell.close()


def test_every_error_has_a_text_in_every_language(desk):
    codes = (
        "address", "unreachable", "not_izlek", "outdated_app", "outdated_server",
        "password", "too_many", "signed_out", "server", "backup", "local",
    )
    try:
        for locale in AVAILABLE_LOCALES:
            set_locale(locale)
            texts = {t(f"server.error.{code}") for code in codes}
            assert len(texts) == len(codes)
            assert not any(text.startswith("server.") for text in texts)
    finally:
        set_locale("tr")
