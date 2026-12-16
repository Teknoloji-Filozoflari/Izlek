"""The Settings data card previews, matches and imports IMDb files."""

import threading
import time

from PySide6.QtCore import (
    Q_ARG,
    QMetaObject,
    QObject,
    QtMsgType,
    qInstallMessageHandler,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from sqlalchemy import select

from izlek.app import create_application
from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import CustomList, MediaItem, TrackingStatus, UserMedia
from izlek.i18n import set_locale, t
from izlek.security.token_store import StoredToken
from izlek.services.imdb_import import ImdbResolver
from izlek.services.transfer import TransferService
from izlek.ui.controllers.token_controller import TokenController
from izlek.ui.controllers.transfer_controller import TransferController
from test_imdb_import import RATINGS_CSV, WATCHLIST_CSV, FakeClient


class ExistingTokenStore:
    def load(self):
        return StoredToken("test-only", "keyring")


def wait_until(application, condition, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        application.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return condition()


def controller_for(tmp_path, client=None):
    engine = initialize_database(tmp_path / "ui.sqlite3")
    sessions = create_session_factory(engine)
    client = client or FakeClient()
    service = TransferService(
        sessions, imdb_resolver_factory=lambda factory: ImdbResolver(client, factory)
    )
    return TransferController(service=service), sessions


def test_controller_previews_and_imports_into_a_named_list(tmp_path):
    application = QGuiApplication.instance() or QGuiApplication([])
    set_locale("tr")
    controller, sessions = controller_for(tmp_path)
    path = tmp_path / "Favoriler.csv"
    path.write_text(WATCHLIST_CSV, encoding="utf-8")
    progress = []
    controller._progressed.connect(lambda _g, done, total: progress.append(total))
    try:
        controller.previewImport(str(path))
        assert wait_until(application, lambda: not controller.busy)
        assert controller.preview["imdb_kind"] == "list"
        assert progress and progress[-1] == 2
        assert controller.progressTotal == 0

        controller.setImdbDestination("list")
        controller.setImdbListName("  Klasikler ")
        assert controller.imdbListName == "Klasikler"
        controller.importSelected()
        assert wait_until(application, lambda: not controller.busy)
        assert controller.feedbackKind == "success"
        assert controller.feedback == t("transfer.imdb_imported", count=2)
        with sessions() as session:
            names = session.scalars(select(CustomList.name)).all()
        assert names == ["Klasikler"]
    finally:
        controller.close()


def test_controller_reports_unmatched_and_copies_them(tmp_path):
    application = QGuiApplication.instance() or QGuiApplication([])
    set_locale("tr")
    controller, sessions = controller_for(tmp_path)
    path = tmp_path / "ratings.csv"
    path.write_text(RATINGS_CSV, encoding="utf-8")
    try:
        controller.previewImport(str(path))
        assert wait_until(application, lambda: not controller.busy)
        assert controller.copyUnmatched() is True
        assert QGuiApplication.clipboard().text() == "Unknown Film · 2020 · Movie"
        controller.importSelected()
        assert wait_until(application, lambda: not controller.busy)
        assert controller.feedback == t(
            "transfer.imdb_imported_with_unmatched", count=2, unmatched=1
        )
        with sessions() as session:
            states = session.scalars(select(UserMedia.status)).all()
        assert set(states) == {TrackingStatus.WATCHED}
    finally:
        controller.close()


def test_cancel_stops_matching_without_adding_anything(tmp_path):
    application = QGuiApplication.instance() or QGuiApplication([])
    set_locale("tr")
    gate = threading.Event()

    class SlowClient(FakeClient):
        def find_by_imdb(self, imdb_id):
            gate.wait(timeout=2)
            return super().find_by_imdb(imdb_id)

    controller, sessions = controller_for(tmp_path, SlowClient())
    path = tmp_path / "ratings.csv"
    path.write_text(RATINGS_CSV, encoding="utf-8")
    try:
        controller.previewImport(str(path))
        assert wait_until(application, lambda: controller.progressTotal == 4)
        controller.cancel()
        gate.set()
        assert wait_until(application, lambda: not controller.busy)
        assert controller.feedback == t("transfer.imdb_cancelled")
        assert controller.feedbackKind == "neutral"
        assert controller.preview == {}
        with sessions() as session:
            assert session.scalar(select(MediaItem)) is None
    finally:
        gate.set()
        controller.close()


def test_settings_card_shows_imdb_preview(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    set_locale("tr")
    warnings = []

    def collect_warning(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    previous_handler = qInstallMessageHandler(collect_warning)
    controller, _ = controller_for(tmp_path)
    path = tmp_path / "Favoriler.csv"
    path.write_text(WATCHLIST_CSV, encoding="utf-8")
    try:
        application, engine, window = create_application(
            token_controller=TokenController(store=ExistingTokenStore()),
            transfer_controller=controller,
        )
        QMetaObject.invokeMethod(window, "navigate", Q_ARG("QVariant", 5))
        application.processEvents()
        page = window.findChild(QQuickItem, "contentStack").property("currentItem")
        assert page.objectName() == "settingsPage"

        controller.previewImport(str(path))
        assert wait_until(application, lambda: not controller.busy)
        application.processEvents()
        preview = page.findChild(QQuickItem, "importPreview")
        assert preview.isVisible()
        title = page.findChild(QObject, "importSummaryTitle")
        assert title.property("text") == t("transfer.imdb_kind_list")
        destination = page.findChild(QQuickItem, "imdbDestination")
        assert destination.isVisible()
        list_name = page.findChild(QQuickItem, "imdbListNameInput")
        assert not list_name.isVisible()
        controller.setImdbDestination("list")
        application.processEvents()
        assert list_name.isVisible()
        assert list_name.property("text") == "IMDb: Favoriler"
        assert not page.findChild(QQuickItem, "imdbUnmatched").isVisible()
        window.close()
        application.processEvents()
        assert not warnings
    finally:
        qInstallMessageHandler(previous_handler)
        controller.close()
