"""Awards controller, the folding main menu and the Awards page in the shell."""

import time
from types import SimpleNamespace

from PySide6.QtCore import (
    QPoint,
    QPointF,
    QSettings,
    Qt,
    QtMsgType,
    qInstallMessageHandler,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from izlek.app import create_application
from izlek.security.token_store import StoredToken
from izlek.services.awards import WatchedIndex
from izlek.tmdb.client import NetworkError
from izlek.ui.controllers.awards_controller import AwardsController
from izlek.ui.controllers.sidebar_controller import SidebarController
from izlek.ui.controllers.token_controller import TokenController


def _items(window, name):
    found = []
    pending = [window.contentItem()]
    while pending:
        item = pending.pop()
        if item.objectName() == name:
            found.append(item)
        pending.extend(item.childItems())
    return found


def _wait_for(predicate, timeout=2000):
    deadline = time.monotonic() + timeout / 1000
    while time.monotonic() < deadline:
        if predicate():
            return True
        QTest.qWait(10)
    return bool(predicate())


class ExistingTokenStore:
    def load(self):
        return StoredToken("test-only", "keyring")


class _Library:
    def __init__(self, *titles):
        self.titles = titles
        self.closed = False

    def watched(self):
        index = WatchedIndex()
        for title in self.titles:
            index.add("movie", None, title)
        return index

    def close(self):
        self.closed = True


class _Client:
    def __init__(self, fail=False):
        self.fail = fail
        self.queries = []

    def search_movie(self, query):
        self.queries.append(query)
        if self.fail:
            raise NetworkError("offline")
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    id=872585,
                    title="Oppenheimer",
                    original_title="Oppenheimer",
                    release_date="2023-07-19",
                )
            ]
        )

    def search_tv(self, query):
        return SimpleNamespace(results=[])


def _controller(**kwargs):
    QGuiApplication.instance() or QGuiApplication([])
    kwargs.setdefault("library", _Library())
    kwargs.setdefault("client", _Client())
    return AwardsController(**kwargs)


def _click(window, item):
    center = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    QTest.mouseClick(
        window,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(int(center.x()), int(center.y())),
    )


def test_controller_filters_follow_award_and_tab():
    controller = _controller()
    try:
        assert controller.mediaKind == "movie"
        assert controller.items[0]["title"] == "Anora"
        assert controller.categories[0]["label"] == "Tüm kategoriler"
        controller.setAward("emmy")
        assert controller.mediaKind == "tv"
        assert controller.awardLabel == "Emmy"
        assert controller.info["title"] == "Emmy hakkında"
        assert {item["award"] for item in controller.items} == {"Emmy"}
        controller.setCategoryIndex(1)
        assert controller.categoryIndex == 1
        assert controller.items[0]["category"] == "En İyi Drama Dizisi"
        controller.setAward("cannes")
        assert controller.mediaKind == "movie" and controller.categoryIndex == 0
        controller.setResultIndex(1)
        controller.setKindIndex(1)
        assert controller.kindOptions[controller.kindIndex]["value"] == "festival"
        controller.setAward("goya")
        assert controller.items == []
        assert controller.emptyText == "Bu ödül için henüz veri yok"
        controller.clear()
        assert controller.awardId == "" and controller.info == {}
        assert controller.resultIndex == 0 and controller.kindIndex == 0
        controller.setSearchText("merve")
        assert [item["title"] for item in controller.items] == ["Merve Dizdar"]
    finally:
        controller.close()


def test_controller_detail_picks_and_watched():
    library = _Library("Anora")
    controller = _controller(library=library)
    try:
        _wait_for(lambda: controller.items[0]["watched"], 2000)
        controller.setHideWatched(True)
        assert all(item["title"] != "Anora" for item in controller.items)
        controller.setHideWatched(False)
        oppenheimer = next(
            item
            for item in controller.items
            if item["title"] == "Oppenheimer" and item["award"] == "Oscar"
        )
        controller.openDetail(oppenheimer["id"])
        detail = controller.detail
        assert detail["badge"] == "Oscar"
        assert detail["listHeading"] == "Adaylar"
        assert detail["list"][0]["winner"] is True
        assert [fact["value"] for fact in detail["facts"]][1] == "10 Mart 2024"
        assert detail["others"]
        controller.openDetail("missing")
        assert controller.detail["id"] == oppenheimer["id"]
        controller.closeDetail()
        assert controller.detail == {}
        controller.suggest()
        first = [pick["title"] for pick in controller.picks]
        controller.suggest()
        assert len(first) == 3 and "Anora" not in first
        assert first != [pick["title"] for pick in controller.picks]
    finally:
        controller.close()
    assert library.closed


def test_controller_resolves_titles_before_opening_or_adding():
    client = _Client()
    controller = _controller(client=client)
    opened, added = [], []
    controller.mediaRequested.connect(lambda kind, item: opened.append((kind, item)))
    controller.addRequested.connect(added.append)
    try:
        record = next(
            item["id"] for item in controller.items if item["title"] == "Oppenheimer"
        )
        controller.openMedia(record)
        _wait_for(lambda: opened, 2000)
        assert opened == [("movie", 872585)]
        controller.addToLibrary(record)
        _wait_for(lambda: added, 2000)
        assert added[0] == {"mediaType": "movie", "id": 872585, "title": "Oppenheimer"}
        assert client.queries[0] == "Oppenheimer"
    finally:
        controller.close()


def test_controller_reports_lookup_problems():
    offline = _controller(client=_Client(fail=True))
    try:
        offline.openMedia(offline.items[0]["id"])
        _wait_for(lambda: offline.error != "", 2000)
        assert not offline.resolving
    finally:
        offline.close()
    no_token = _controller(client=None, store=SimpleNamespace(load=lambda: None))
    try:
        no_token.openMedia(no_token.items[0]["id"])
        assert "TMDb" in no_token.error
    finally:
        no_token.close()


def test_sidebar_choice_is_remembered(tmp_path):
    QGuiApplication.instance() or QGuiApplication([])
    path = str(tmp_path / "window.ini")
    settings = QSettings(path, QSettings.Format.IniFormat)
    sidebar = SidebarController(settings=settings)
    assert sidebar.expanded is False
    sidebar.toggle()
    assert (
        SidebarController(settings=QSettings(path, QSettings.Format.IniFormat)).expanded
        is True
    )
    sidebar.setExpanded(False)
    assert (
        SidebarController(settings=QSettings(path, QSettings.Format.IniFormat)).expanded
        is False
    )
    assert SidebarController().expanded is False


def test_awards_page_and_menu_toggle_in_the_shell(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    warnings = []

    def collect_warning(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    previous_handler = qInstallMessageHandler(collect_warning)
    awards = _controller()
    try:
        application, engine, window = create_application(
            token_controller=TokenController(store=ExistingTokenStore()),
            awards_controller=awards,
        )
        stack = window.findChild(QQuickItem, "contentStack")
        sidebar = window.findChild(QQuickItem, "sidebar")
        nav = window.findChild(QQuickItem, "navAwards")
        assert nav.property("iconReady") is True
        _click(window, nav)
        application.processEvents()
        assert window.property("currentIndex") == 6
        page = stack.property("currentItem")
        assert page.property("pageTitle") == "Ödüller"
        _wait_for(lambda: _items(window, "awardCard"), 2000)
        cards = _items(window, "awardCard")
        assert len(cards) == len(awards.items)
        cards.sort(
            key=lambda card: (
                card.mapToScene(QPointF(0, 0)).y(),
                card.mapToScene(QPointF(0, 0)).x(),
            )
        )

        _click(window, cards[0])
        application.processEvents()
        detail = window.findChild(QQuickItem, "awardsDetail")
        assert detail.isVisible()

        picker = window.findChild(QQuickItem, "awardPicker")
        _click(window, picker)
        _wait_for(lambda: picker.property("popupOpen"), 2000)
        assert page.property("filterPopupOpen") is True
        _wait_for(lambda: _items(window, "awardOption_emmy"), 2000)
        option = _items(window, "awardOption_emmy")[0]
        _wait_for(option.isVisible, 2000)
        _click(window, option)
        application.processEvents()
        assert awards.awardId == "emmy" and awards.mediaKind == "tv"
        assert window.findChild(QQuickItem, "awardsInfo").isVisible()

        QTest.keyClick(window, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
        application.processEvents()
        assert window.property("currentIndex") == 0
        QTest.keyClick(window, Qt.Key.Key_6, Qt.KeyboardModifier.ControlModifier)
        application.processEvents()
        assert window.property("currentIndex") == 6

        assert sidebar.width() == 76
        toggle = window.findChild(QQuickItem, "sidebarToggle")
        _click(window, toggle)
        application.processEvents()
        assert window.property("compactSidebar") is False
        _wait_for(lambda: sidebar.width() == 228, 2000)
        settings = QSettings(
            str(tmp_path / "izlek/window.ini"), QSettings.Format.IniFormat
        )
        assert settings.value("ui/sidebar_expanded", type=bool) is True
        _click(window, toggle)
        application.processEvents()
        _wait_for(lambda: sidebar.width() == 76, 2000)
        window.close()
        application.processEvents()
        assert not warnings
    finally:
        qInstallMessageHandler(previous_handler)
