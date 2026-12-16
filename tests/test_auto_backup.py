"""Automatic JSON backups: when they run, what they keep, what they delete."""

import json
import os
import time
from datetime import datetime, timedelta

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QGuiApplication

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaItem, MediaType
from izlek.i18n import set_locale, t
from izlek.services.auto_backup import (
    PRE_IMPORT_KEEP,
    AutoBackupService,
    BackupSettings,
)
from izlek.services.transfer import TransferService
from izlek.ui.controllers.backup_controller import BackupController
from izlek.ui.controllers.transfer_controller import TransferController


class Clock:
    def __init__(self, start=datetime(2026, 12, 16, 9, 12, 0)):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, **delta):
        self.now += timedelta(**delta)


@pytest.fixture
def sessions(tmp_path):
    engine = initialize_database(tmp_path / "backup.sqlite3")
    try:
        yield create_session_factory(engine)
    finally:
        engine.dispose()


def add_movie(sessions, tmdb_id, title):
    with sessions.begin() as session:
        session.add(
            MediaItem(
                tmdb_id=tmdb_id, media_type=MediaType.MOVIE, original_title=title
            )
        )


def service_for(sessions, clock):
    return AutoBackupService(TransferService(sessions), clock=clock)


def names(folder):
    return sorted(path.name for path in folder.iterdir())


def set_mtime(path, moment):
    stamp = moment.timestamp()
    os.utime(path, (stamp, stamp))


def test_first_backup_is_due_and_written_privately(tmp_path, sessions):
    clock = Clock()
    service = service_for(sessions, clock)
    settings = BackupSettings(folder=tmp_path / "yedekler")
    assert service.is_due(settings)
    add_movie(sessions, 272, "Batman Begins")

    result = service.backup_if_due(settings)
    assert result is not None and result.status == "written"
    assert result.entry.path.name == "izlek-yedek-20261216-091200.json"
    assert result.entry.titles == 1
    assert oct(result.entry.path.stat().st_mode & 0o777) == "0o600"
    payload = json.loads(result.entry.path.read_text(encoding="utf-8"))
    assert payload["media"][0]["tmdb_id"] == 272


def test_unchanged_library_refreshes_the_newest_file(tmp_path, sessions):
    clock = Clock()
    service = service_for(sessions, clock)
    folder = tmp_path / "yedekler"
    settings = BackupSettings(folder=folder)
    add_movie(sessions, 272, "Batman Begins")
    first = service.backup(settings).entry.path
    set_mtime(first, clock.now)

    clock.advance(days=1, minutes=5)
    assert service.is_due(settings)
    result = service.backup_if_due(settings)
    assert result.status == "unchanged"
    assert names(folder) == [first.name]
    assert service.last_backup(settings) == clock.now
    assert not service.is_due(settings)

    add_movie(sessions, 603, "The Matrix")
    clock.advance(days=1, minutes=5)
    assert service.backup_if_due(settings).status == "written"
    assert len(names(folder)) == 2


def test_weekly_interval(tmp_path, sessions):
    clock = Clock()
    service = service_for(sessions, clock)
    settings = BackupSettings(interval="weekly", folder=tmp_path)
    path = service.backup(settings).entry.path
    set_mtime(path, clock.now)
    clock.advance(days=6)
    assert not service.is_due(settings)
    assert service.next_backup(settings) == datetime(2026, 12, 23, 9, 12)
    clock.advance(days=1)
    assert service.is_due(settings)


def test_disabled_never_due_and_skips_pre_import(tmp_path, sessions):
    service = service_for(sessions, Clock())
    settings = BackupSettings(enabled=False, folder=tmp_path / "yedekler")
    assert not service.is_due(settings)
    assert service.backup_before_import(settings) is None
    assert not (tmp_path / "yedekler").exists()


def test_prune_keeps_limits_and_never_touches_other_files(tmp_path, sessions):
    clock = Clock()
    service = service_for(sessions, clock)
    folder = tmp_path / "yedekler"
    folder.mkdir()
    keepers = [
        folder / "notlarim.json",
        folder / "izlek-yedek-elle.json",
        folder / "baska-izlek-yedek-20260101-000000.json",
    ]
    for path in keepers:
        path.write_text("{}", encoding="utf-8")
    old = datetime(2026, 1, 1)
    for index in range(7):
        path = folder / f"izlek-yedek-202601{index + 1:02d}-000000.json"
        path.write_text("{}", encoding="utf-8")
        set_mtime(path, old + timedelta(days=index))
        pre = folder / f"izlek-yedek-iceaktarma-202601{index + 1:02d}-000000.json"
        pre.write_text("{}", encoding="utf-8")
        set_mtime(pre, old + timedelta(days=index))
    target = folder / "izlek-yedek-20250101-000000.json"
    (tmp_path / "outside.json").write_text("{}", encoding="utf-8")
    target.symlink_to(tmp_path / "outside.json")

    service.backup(BackupSettings(keep=5, folder=folder))
    regular = [name for name in names(folder) if name.startswith("izlek-yedek-2026")]
    assert len(regular) == 5
    assert "izlek-yedek-20261216-091200.json" in regular
    pre_import = [name for name in names(folder) if "iceaktarma" in name]
    assert len(pre_import) == PRE_IMPORT_KEEP
    for path in keepers:
        assert path.exists()
    assert target.is_symlink()
    assert (tmp_path / "outside.json").exists()


def test_pre_import_copies_are_separate(tmp_path, sessions):
    clock = Clock()
    service = service_for(sessions, clock)
    folder = tmp_path / "yedekler"
    settings = BackupSettings(folder=folder)
    add_movie(sessions, 272, "Batman Begins")
    service.backup(settings)
    clock.advance(seconds=5)
    result = service.backup_before_import(settings)
    assert result.status == "written"
    assert result.entry.pre_import
    assert result.entry.path.name.startswith("izlek-yedek-iceaktarma-")
    entries = service.entries(folder)
    assert [entry.pre_import for entry in entries] == [True, False]


def test_settings_normalize_bad_values():
    settings = BackupSettings(interval="hourly", keep=7).normalized()
    assert settings.interval == "daily"
    assert settings.keep == 10


def wait_until(application, condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        application.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def make_controller(tmp_path, sessions, clock):
    QGuiApplication.instance() or QGuiApplication([])
    settings = QSettings(str(tmp_path / "window.ini"), QSettings.Format.IniFormat)
    controller = BackupController(
        service_for(sessions, clock),
        settings=settings,
        clock=clock,
        start_timers=False,
    )
    return controller, settings


def test_controller_persists_choices(tmp_path, sessions):
    set_locale("tr")
    clock = Clock()
    controller, settings = make_controller(tmp_path, sessions, clock)
    try:
        assert controller.enabled
        assert controller.interval == "daily"
        assert controller.keep == 10
        assert controller.statusText == t("backup.none_yet")
        controller.setInterval("weekly")
        controller.setKeep(30)
        controller.setKeep(7)
        controller.setFolder(str(tmp_path / "bulut"))
        controller.setEnabled(False)
        assert controller.statusText == t("backup.off")
    finally:
        controller.close()
    again, _ = make_controller(tmp_path, sessions, clock)
    try:
        assert again.interval == "weekly"
        assert again.keep == 30
        assert again.folder == str(tmp_path / "bulut")
        assert again.customFolder
        assert not again.enabled
        again.useDefaultFolder()
        assert not again.customFolder
    finally:
        again.close()


def test_controller_backup_now_lists_rows(tmp_path, sessions):
    set_locale("tr")
    application = QGuiApplication.instance() or QGuiApplication([])
    clock = Clock(datetime.now().replace(microsecond=0))
    controller, _ = make_controller(tmp_path, sessions, clock)
    controller.setFolder(str(tmp_path / "yedekler"))
    add_movie(sessions, 272, "Batman Begins")
    try:
        controller.backupNow()
        assert wait_until(application, lambda: not controller.busy)
        assert controller.feedback == t("backup.done")
        rows = controller.backups
        assert len(rows) == 1
        assert rows[0]["tag"] == ""
        assert rows[0]["detail"].startswith(t("backup.titles", count=1))
        assert rows[0]["when"].startswith(t("backup.today_at", time="")[:5])
        assert controller.statusText.startswith("Son yedek bugün")
        assert "yarın" in controller.statusText

        controller.backupNow()
        assert wait_until(application, lambda: not controller.busy)
        assert controller.feedback == t("backup.unchanged")
        assert len(controller.backups) == 1

        restored = []
        controller.restoreRequested.connect(restored.append)
        controller.restore(rows[0]["url"])
        controller.restore(str(tmp_path / "elsewhere.json"))
        assert len(restored) == 1
    finally:
        controller.close()


def test_import_takes_a_backup_first(tmp_path, sessions):
    set_locale("tr")
    application = QGuiApplication.instance() or QGuiApplication([])
    clock = Clock(datetime.now().replace(microsecond=0))
    backup, _ = make_controller(tmp_path, sessions, clock)
    folder = tmp_path / "yedekler"
    backup.setFolder(str(folder))
    add_movie(sessions, 272, "Batman Begins")
    source = tmp_path / "export.json"
    TransferService(sessions).export_file(source)
    transfer = TransferController(service=TransferService(sessions))
    transfer.set_before_import(backup.backup_before_import)
    try:
        transfer.previewImport(str(source))
        assert wait_until(application, lambda: not transfer.busy)
        transfer.importSelected()
        assert wait_until(application, lambda: not transfer.busy)
        assert transfer.feedbackKind == "success"
        assert t("backup.pre_import_done") in transfer.feedback
        assert any("iceaktarma" in name for name in names(folder))
    finally:
        transfer.close()
        backup.close()


def test_import_stops_when_the_backup_fails(tmp_path, sessions):
    set_locale("tr")
    application = QGuiApplication.instance() or QGuiApplication([])
    source = tmp_path / "export.json"
    TransferService(sessions).export_file(source)
    transfer = TransferController(service=TransferService(sessions))

    def broken():
        raise OSError("disk full")

    transfer.set_before_import(broken)
    try:
        transfer.previewImport(str(source))
        assert wait_until(application, lambda: not transfer.busy)
        transfer.importSelected()
        assert wait_until(application, lambda: not transfer.busy)
        assert transfer.feedbackKind == "danger"
        assert transfer.feedback == t("backup.pre_import_failed")
    finally:
        transfer.close()


def test_settings_page_shows_backup_card(tmp_path, sessions, monkeypatch):
    from PySide6.QtCore import (
        Q_ARG,
        QMetaObject,
        QObject,
        QtMsgType,
        qInstallMessageHandler,
    )
    from PySide6.QtQuick import QQuickItem

    from izlek.app import create_application
    from izlek.security.token_store import StoredToken
    from izlek.ui.controllers.token_controller import TokenController

    class ExistingTokenStore:
        def load(self):
            return StoredToken("test-only", "keyring")

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    set_locale("tr")
    warnings = []

    def collect_warning(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    previous_handler = qInstallMessageHandler(collect_warning)
    clock = Clock(datetime.now().replace(microsecond=0))
    backup, _ = make_controller(tmp_path, sessions, clock)
    backup.setFolder(str(tmp_path / "yedekler"))
    try:
        application, engine, window = create_application(
            token_controller=TokenController(store=ExistingTokenStore()),
            backup_controller=backup,
        )
        QMetaObject.invokeMethod(window, "navigate", Q_ARG("QVariant", 5))
        application.processEvents()
        page = window.findChild(QQuickItem, "contentStack").property("currentItem")
        card = page.findChild(QQuickItem, "backupSettingsCard")
        assert card.isVisible()
        assert page.findChild(QQuickItem, "backupOptions").isVisible()
        assert page.findChild(QObject, "backupEmpty").property("visible")
        backup.backupNow()
        assert wait_until(application, lambda: not backup.busy)
        application.processEvents()
        assert not page.findChild(QObject, "backupEmpty").property("visible")
        backup.setEnabled(False)
        application.processEvents()
        assert not page.findChild(QQuickItem, "backupOptions").isVisible()
        window.close()
        application.processEvents()
        assert not warnings
    finally:
        qInstallMessageHandler(previous_handler)
