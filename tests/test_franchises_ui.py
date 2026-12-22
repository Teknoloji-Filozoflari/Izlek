"""Series and universes controller and its page in the shell."""

from PySide6.QtCore import QPoint, QPointF, Qt, QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

from izlek.app import create_application
from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import TrackingStatus
from izlek.i18n import set_locale
from izlek.repositories.local import CustomListRepository
from izlek.security.token_store import StoredToken
from izlek.services.franchises import FranchiseService
from izlek.tmdb.client import NetworkError
from izlek.ui.controllers.franchises_controller import FranchisesController
from izlek.ui.controllers.token_controller import TokenController
from test_awards_ui import _items, _wait_for
from test_franchises import DUNE, HARRY, MINI, NOW, TODAY, FakeClient, _add, _movie
from test_tv_detail import FakeImages


def _plain(value):
    """Older PySide6 hands QML objects back as QJSValue; newer as a dict."""
    return value.toVariant() if hasattr(value, "toVariant") else value


class Store:
    def __init__(self, token="test-only"):
        self.token = token

    def load(self):
        return StoredToken(self.token, "keyring") if self.token else None


def _client():
    return FakeClient(
        collections={1241: HARRY, 726871: DUNE},
        movies={
            "First Film": [_movie(11, "İlk Film", "2001-05-01")],
            "Second Film": [_movie(12, "İkinci Film", "2005-06-01")],
            "Future Film": [_movie(14, "Gelecek Film", "2027-01-01")],
        },
    )


def _seed(tmp_path):
    engine = initialize_database(tmp_path / "franchises-ui.sqlite3")
    factory = create_session_factory(engine)
    _add(factory, 671, collection=1241)
    _add(factory, 438631, collection=726871)
    _add(factory, 693134, collection=726871)
    _add(factory, 11, collection=0)
    return engine, factory


def _controller(factory, client=None, store=None):
    QGuiApplication.instance() or QGuiApplication([])
    set_locale("tr")
    client = client or _client()
    return FranchisesController(
        FranchiseService(factory, universes=(MINI,), language=lambda: "tr-TR"),
        store=store or Store(),
        images=FakeImages(),
        client_factory=lambda token: client,
        today=lambda: TODAY,
    ), client


def _settle(controller):
    return _wait_for(lambda: not controller.busy, 3000)


def test_controller_fetches_missing_data_and_presents_cards(tmp_path):
    engine, factory = _seed(tmp_path)
    controller, client = _controller(factory)
    try:
        controller.refresh()
        assert _settle(controller)
        assert controller.error == ""
        assert controller.filterCounts == {"active": 1, "new": 0, "done": 1, "all": 2}
        cards = controller.series
        assert [card["name"] for card in cards] == ["Harry Potter Serisi"]
        harry = cards[0]
        assert harry["progressText"] == "1/3 izlendi"
        assert harry["countText"] == "3 yapım"
        assert harry["nextLine"] == "Sıradaki: Sırlar Odası"
        assert harry["nextId"] == 672

        controller.setSeriesFilter("done")
        dune = controller.series[0]
        assert dune["state"] == "done"
        assert dune["nextLine"] == "Yeni film geliyor: Dune: Part Three, 16 Aralık 2026"

        universe = controller.universes[0]
        assert universe["key"] == "universe:mini"
        assert universe["progressText"] == "1/3 izlendi"

        calls = len(client.calls)
        controller.refresh()
        assert _settle(controller)
        assert len(client.calls) == calls  # nothing is due

        controller.openDetail("universe:mini")
        detail = controller.detail
        assert detail["order"] == "release"
        assert [option["value"] for option in detail["orders"]] == ["release", "story"]
        assert detail["note"] == ""
        titles = [row["title"] for row in detail["rows"]]
        assert titles == ["İlk Film", "The Show", "İkinci Film", "Gelecek Film"]
        show = detail["rows"][1]
        assert (show["resolved"], show["canCheck"]) == (False, False)
        assert show["isNext"]  # still the next title, even without a TMDb match
        assert detail["rows"][2]["canCheck"] and not detail["rows"][2]["isNext"]
        assert detail["rows"][3]["meta"] == "1 Ocak 2027 çıkıyor"
        assert not detail["rows"][3]["canCheck"]

        controller.setOrder("story")
        detail = controller.detail
        assert detail["rows"][0]["title"] == "İkinci Film"
        assert detail["note"].startswith("Hikâye sırası yaklaşıktır")
        controller.setHideWatched(True)
        assert "İlk Film" not in [row["title"] for row in controller.detail["rows"]]

        controller.setWatched("movie", 12, True)
        assert _wait_for(
            lambda: controller.detail.get("progressText") == "2/3 izlendi", 3000
        )
        assert "İkinci Film" not in [row["title"] for row in controller.detail["rows"]]
        controller.closeDetail()
        assert controller.detail == {}
    finally:
        controller.close()
        engine.dispose()


def test_controller_builds_custom_universes(tmp_path):
    engine, factory = _seed(tmp_path)
    with factory.begin() as session:
        existing = CustomListRepository(session).create("Hafta sonu").id
    controller, _client_used = _controller(factory)
    lists_changed = []
    controller.listsChanged.connect(lambda: lists_changed.append(True))
    try:
        controller.reload()
        assert _settle(controller)
        controller.createUniverse("Benim sıram")
        assert _wait_for(lambda: len(controller.universes) == 2, 3000)
        assert controller.universes[1]["name"] == "Benim sıram"
        assert _wait_for(lambda: lists_changed, 2000)
        controller.setListUniverse(existing, True)
        assert _wait_for(lambda: len(controller.universes) == 3, 3000)
        flags = {item["name"]: item["isUniverse"] for item in controller.customLists}
        assert flags == {"Hafta sonu": True, "Benim sıram": True}
        controller.openDetail(controller.universes[2]["key"])
        assert controller.detail["orders"] == []
        assert controller.detail["note"].startswith("Bu senin evrenin")
        controller.createUniverse("Benim sıram")
        duplicate = "Bu adla bir liste zaten var"
        assert _wait_for(lambda: controller.error == duplicate, 3000)
    finally:
        controller.close()
        engine.dispose()


def test_controller_reports_missing_token_and_network(tmp_path):
    engine, factory = _seed(tmp_path)
    controller, _ = _controller(factory, store=Store(token=""))
    try:
        controller.refresh()
        assert _settle(controller)
        assert controller.error == ""
        assert controller.pendingText == ""  # memberships come from details
        controller.refreshRemote()
        assert _settle(controller)
        assert controller.error.startswith("TMDb")
    finally:
        controller.close()

    failing = FakeClient(collections={1241: NetworkError("ağ")})
    controller, _ = _controller(factory, client=failing)
    try:
        controller.refresh()
        assert _settle(controller)
        assert controller.error
        assert controller.series == []
    finally:
        controller.close()
        engine.dispose()


def _click(window, item):
    point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
    QTest.mouseClick(
        window,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPoint(int(point.x()), int(point.y())),
    )
    QGuiApplication.processEvents()


def test_series_page_in_the_shell(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    warnings = []

    def collect(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    previous = qInstallMessageHandler(collect)
    engine_db, factory = _seed(tmp_path)
    FranchiseService(
        factory, universes=(MINI,), language=lambda: "tr-TR"
    ).sync(_client(), now=NOW)
    controller, _ = _controller(factory)
    try:
        application, engine, window = create_application(
            token_controller=TokenController(store=Store()),
            franchises_controller=controller,
        )
        QTest.keyClick(window, Qt.Key.Key_8, Qt.KeyboardModifier.ControlModifier)
        application.processEvents()
        assert window.property("currentIndex") == 8
        assert _wait_for(lambda: len(_items(window, "seriesGrid")) == 1, 2000)
        # Loading rebuilds the cards and rows; a click in the middle is lost.
        assert _settle(controller)
        grid = _items(window, "seriesGrid")[0]
        assert _wait_for(lambda: len(grid.childItems()) >= 2, 3000)
        card = [item for item in grid.childItems() if item.property("item")][0]
        assert _plain(card.property("item"))["name"] == "Harry Potter Serisi"
        # Cards widen to share the row, so a full row reaches the right edge.
        gap = 14
        width = grid.width()
        columns = max(1, int((width + gap) // (300 + gap)))
        assert card.width() >= 300
        row = columns * card.width() + (columns - 1) * gap
        assert width - columns < row <= width
        _click(window, card)
        assert _wait_for(lambda: controller.detailKey == "collection:1241", 2000)
        assert _wait_for(lambda: len(_items(window, "seriesRow")) == 3, 3000)
        buttons = [
            item for item in _items(window, "seriesRowWatched") if item.isVisible()
        ]
        assert len(buttons) == 3
        _click(window, buttons[1])
        assert _wait_for(
            lambda: controller.detail.get("progressText") == "2/3 izlendi", 3000
        )
        _click(window, _items(window, "seriesBack")[0])
        assert _wait_for(lambda: controller.detailKey == "", 2000)

        tabs = _items(window, "seriesTabs")[0]
        tabs.setProperty("currentIndex", 1)
        tabs.selected.emit(1)
        assert _wait_for(lambda: _items(window, "universeGrid")[0].isVisible(), 2000)
        _click(window, _items(window, "buildUniverse")[0])
        assert _wait_for(lambda: _items(window, "universeName"), 2000)
        window.close()
        application.processEvents()
        assert not [text for text in warnings if "tmdb.svg" not in text], warnings
    finally:
        qInstallMessageHandler(previous)
        set_locale("tr")
        engine_db.dispose()


def test_watched_status_is_kept_when_row_unchecked(tmp_path):
    engine, factory = _seed(tmp_path)
    controller, _ = _controller(factory)
    try:
        controller.refresh()
        assert _settle(controller)
        controller.openDetail("collection:1241")
        controller.setWatched("movie", 671, False)
        assert _wait_for(
            lambda: controller.detail.get("progressText") == "0/3 izlendi", 3000
        )
        with factory() as session:
            from sqlalchemy import select

            from izlek.db.models import MediaItem, UserMedia

            status = session.scalar(
                select(UserMedia.status)
                .join(MediaItem, MediaItem.id == UserMedia.media_id)
                .where(MediaItem.tmdb_id == 671)
            )
        assert status == TrackingStatus.PLANNED
    finally:
        controller.close()
        engine.dispose()
