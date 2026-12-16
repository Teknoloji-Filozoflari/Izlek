"""Upcoming episodes controller and its page in the shell."""

from datetime import date, datetime

from PySide6.QtCore import QPoint, QPointF, Qt, QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from izlek.app import create_application
from izlek.i18n import set_locale
from izlek.security.token_store import StoredToken
from izlek.services.upcoming_episodes import (
    AnnouncedShow,
    UpcomingEpisode,
    UpcomingSchedule,
)
from izlek.tmdb.client import NetworkError
from izlek.ui.controllers.token_controller import TokenController
from izlek.ui.controllers.upcoming_controller import UpcomingController
from test_awards_ui import _items, _wait_for
from test_tv_detail import FakeImages

TODAY = date(2026, 12, 15)  # a Tuesday


class Store:
    def __init__(self, token="test-only"):
        self.token = token

    def load(self):
        return StoredToken(self.token, "keyring") if self.token else None


def episode(tmdb_id, title, offset, number=1, **extra):
    values = dict(
        tmdb_id=tmdb_id,
        title=title,
        poster_path="",
        season_number=2,
        episode_number=number,
        episode_title="Pilot",
        air_date=date(2026, 12, 15 + offset),
        days_until=offset,
        premiere=number == 1,
        finale=False,
        behind=0,
        started=True,
        provider="",
    )
    values.update(extra)
    return UpcomingEpisode(**values)


class Service:
    def __init__(self, due=True, error=None):
        self.due = due
        self.error = error
        self.refreshed = []
        self.closed = False
        self.after = UpcomingSchedule(
            [
                episode(1, "Alpha", 0, behind=2),
                episode(2, "Beta", 0, 4, finale=True, provider="Netflix"),
                episode(1, "Alpha", 3, 2),
            ],
            [AnnouncedShow(3, "Gamma", 4)],
            datetime(2026, 12, 15, 8, 30),
        )
        self.before = UpcomingSchedule([episode(1, "Alpha", 1)], [], None)
        self.current = self.before

    def schedule(self, *, days, include_planned, today, region):
        return self.current

    def needs_refresh(self, *, include_planned=False, now=None):
        return self.due

    def refresh(self, client, *, include_planned, force, should_stop):
        self.refreshed.append((client, include_planned, force))
        if self.error:
            raise self.error
        self.current = self.after
        return 1

    def close(self):
        self.closed = True


def make(service, store=None):
    application = QGuiApplication.instance() or QGuiApplication([])
    set_locale("tr")
    controller = UpcomingController(
        service=service,
        store=store or Store(),
        images=FakeImages(),
        client_factory=lambda token: ("client", token),
        today=lambda: TODAY,
    )
    return application, controller


def test_controller_loads_saved_data_then_checks_tmdb():
    service = Service()
    application, controller = make(service)
    try:
        controller.refresh()
        _wait_for(lambda: not controller.busy, 3000)
        assert service.refreshed == [(("client", "test-only"), False, False)]
        days = controller.days
        assert [day["label"] for day in days] == ["Bugün", "Cuma"]
        assert days[0]["isToday"] and days[1]["dateText"] == "18 Aralık"
        alpha, beta = days[0]["episodes"]
        assert alpha["episodeLine"] == "2. sezon, 1. bölüm · Pilot"
        assert [b["text"] for b in alpha["badges"]] == [
            "2. sezon başlıyor",
            "2 bölüm geridesin",
        ]
        assert [b["kind"] for b in beta["badges"]] == ["finale"]
        assert beta["provider"] == "Netflix"
        assert controller.summary == {
            "episodes": 3,
            "shows": 2,
            "nextTitle": "Alpha",
            "nextWhen": "Bugün",
        }
        assert controller.announced == [
            {"tmdbId": 3, "title": "Gamma", "detail": "4. sezon bekleniyor"}
        ]
        assert controller.checkedText.startswith("Son güncelleme: 15 Aralık")
        assert controller.error == ""
    finally:
        controller.close()
    assert service.closed


def test_controller_skips_tmdb_when_fresh_and_keeps_data_offline():
    service = Service(due=False)
    application, controller = make(service)
    try:
        controller.refresh()
        _wait_for(lambda: not controller.busy, 3000)
        assert service.refreshed == []
        assert controller.days[0]["label"] == "Yarın"
        assert controller.checkedText == "Henüz güncellenmedi"

        service.error = NetworkError("offline")
        controller.refreshRemote()
        _wait_for(lambda: not controller.busy, 3000)
        assert service.refreshed[-1][2] is True
        assert "TMDb" in controller.error
        assert controller.days[0]["label"] == "Yarın"
    finally:
        controller.close()


def test_controller_range_and_planned_toggle_and_missing_token():
    service = Service()
    application, controller = make(service, Store(token=None))
    try:
        controller.setRangeDays(7)
        _wait_for(lambda: not controller.busy, 3000)
        assert controller.rangeDays == 7 and service.refreshed == []
        controller.setRangeDays(12)
        assert controller.rangeDays == 7
        controller.setIncludePlanned(True)
        _wait_for(lambda: not controller.busy, 3000)
        assert controller.includePlanned and controller.error == ""
        controller.refreshRemote()
        _wait_for(lambda: not controller.busy, 3000)
        assert "token" in controller.error
        assert service.refreshed == []
    finally:
        controller.close()


def _next_frame(window):
    swapped = []
    window.frameSwapped.connect(lambda: swapped.append(True))
    window.update()
    assert _wait_for(lambda: swapped, 2000)


def test_upcoming_page_in_the_shell(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    warnings = []

    def collect(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    previous = qInstallMessageHandler(collect)
    service = Service()
    application, controller = make(service)
    try:
        application, engine, window = create_application(
            token_controller=TokenController(store=Store()),
            upcoming_controller=controller,
        )
        nav = window.findChild(QQuickItem, "navUpcoming")
        assert nav is not None and nav.property("iconReady") is True
        center = nav.mapToScene(QPointF(nav.width() / 2, nav.height() / 2))
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(int(center.x()), int(center.y())),
        )
        application.processEvents()
        assert window.property("currentIndex") == 7
        stack = window.findChild(QQuickItem, "contentStack")
        assert stack.property("currentItem").property("pageTitle") == (
            "Yaklaşan Bölümler"
        )
        assert _wait_for(lambda: len(_items(window, "upcomingEpisode")) == 3, 3000)
        assert _items(window, "upcomingAnnounced")[0].isVisible()

        QTest.keyClick(window, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
        application.processEvents()
        assert window.property("currentIndex") == 0
        QTest.keyClick(window, Qt.Key.Key_7, Qt.KeyboardModifier.ControlModifier)
        application.processEvents()
        assert window.property("currentIndex") == 7

        opened = []
        page = stack.property("currentItem")
        page.tvSelected.connect(opened.append)
        # Coming back starts a new load, and each result or poster rebuilds the
        # cards. Click only once that work is over and a frame has laid them out.
        assert _wait_for(
            lambda: not controller.busy and not controller._image_futures, 3000
        )
        _next_frame(window)
        buttons = [
            item for item in _items(window, "upcomingOpenShow") if item.isVisible()
        ]
        assert buttons
        button = buttons[0]
        point = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(int(point.x()), int(point.y())),
        )
        application.processEvents()
        assert opened and opened[0] in (1, 2)
        window.close()
        application.processEvents()
        assert not [
            text for text in warnings if "tmdb.svg" not in text
        ], warnings
    finally:
        qInstallMessageHandler(previous)
