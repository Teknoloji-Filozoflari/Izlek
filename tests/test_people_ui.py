"""People controller and its page in the shell."""

from PySide6.QtCore import QPoint, QPointF, Qt, QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest

from izlek.app import create_application
from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaType, TrackingStatus
from izlek.i18n import set_locale
from izlek.repositories.local import MediaRepository, UserMediaRepository
from izlek.security.token_store import StoredToken
from izlek.services.people_follow import FollowedPeopleService
from izlek.ui.controllers.people_controller import PeopleController
from izlek.ui.controllers.token_controller import TokenController
from test_awards_ui import _items, _wait_for
from test_people_follow import NOW, TODAY, FakeClient, _save
from test_tv_detail import FakeImages


def _plain(value):
    """Older PySide6 hands QML objects back as QJSValue; newer as a dict."""
    return value.toVariant() if hasattr(value, "toVariant") else value


class Store:
    def __init__(self, token="test-only"):
        self.token = token

    def load(self):
        return StoredToken(self.token, "keyring") if self.token else None


def _seed(tmp_path):
    engine = initialize_database(tmp_path / "people-ui.sqlite3")
    factory = create_session_factory(engine)
    _save(factory, 438631, "Dune", TrackingStatus.WATCHED)
    return engine, factory


def _controller(factory, client=None, store=None):
    QGuiApplication.instance() or QGuiApplication([])
    set_locale("tr")
    client = client or FakeClient()
    return PeopleController(
        FollowedPeopleService(factory, language=lambda: "tr-TR"),
        store=store or Store(),
        images=FakeImages(),
        client_factory=lambda token: client,
        today=lambda: TODAY,
    ), client


def _settle(controller):
    return _wait_for(lambda: not controller.busy, 3000)


def test_follow_fetches_works_and_presents_cards(tmp_path):
    engine, factory = _seed(tmp_path)
    controller, client = _controller(factory)
    try:
        controller.refresh()
        assert _settle(controller)
        assert controller.followed == []

        controller.follow(137427, "Denis Villeneuve", "director", "")
        assert _settle(controller)
        assert controller.error == ""
        assert controller.followedIds == [137427]
        assert controller.isFollowing(137427)
        card = controller.followed[0]
        assert card["roleLabel"] == "Yönetmen"
        assert card["progressText"] == "1/2 izlendi"
        assert card["lineKind"] == "new"
        assert card["line"] == "Yeni: Dune: Mesih, 18 Aralık 2026"
        assert [item["title"] for item in controller.news] == ["Dune: Mesih"]
        assert controller.news[0]["when"] == "18 Aralık 2026 çıkıyor"
        assert controller.news[0]["people"] == "Denis Villeneuve"

        calls = len(client.calls)
        controller.refresh()
        assert _settle(controller)
        assert len(client.calls) == calls  # nothing is due

        controller.openDetail(137427)
        detail = controller.detail
        assert detail["counts"] == {"all": 4, "unwatched": 1, "upcoming": 2}
        assert [row["title"] for row in detail["rows"]][-1] == "Dune"
        controller.setDetailFilter("upcoming")
        rows = controller.detail["rows"]
        assert [row["meta"] for row in rows] == [
            "18 Aralık 2026 çıkıyor", "Tarihi belli değil",
        ]
        assert not rows[0]["canCheck"] and rows[0]["canAdd"]

        controller.setDetailFilter("unwatched")
        controller.setWatched("movie", 693134, True)
        assert _wait_for(
            lambda: controller.detail.get("progressText") == "2/2 izlendi", 3000
        )
        assert controller.detail["rows"] == []
        assert controller.followed[0]["line"].startswith("Yeni:")

        controller.addToWatchlist("movie", 1170608)
        assert _wait_for(lambda: controller.news == [], 3000)
        assert controller.followed[0]["lineKind"] == "done"

        controller.unfollow(137427)
        assert _wait_for(lambda: controller.followedIds == [], 3000)
        assert controller.detail == {}
    finally:
        controller.close()
        engine.dispose()


def test_suggestions_and_errors(tmp_path):
    engine, factory = _seed(tmp_path)
    credits = {
        "cast": [{"id": 7, "name": "Florence Pugh", "order": 0}],
        "crew": [],
    }
    for tmdb_id, title in ((1, "Bir"), (2, "İki"), (3, "Üç")):
        _save(factory, tmdb_id, title, TrackingStatus.WATCHED, credits=credits)
    controller, _ = _controller(factory, store=Store(token=""))
    try:
        controller.refresh()
        assert _settle(controller)
        suggestion = controller.suggestions[0]
        assert suggestion["name"] == "Florence Pugh"
        assert suggestion["reason"] == "İzlediğin 3 yapımda var: Bir, İki, Üç"

        controller.follow(7, "Florence Pugh", "actor", "")
        assert _settle(controller)
        assert controller.error == ""  # no token: saved data only
        assert controller.suggestions == []
        assert controller.followed[0]["line"] == "Yapımları yükleniyor…"
        controller.refreshRemote()
        assert _settle(controller)
        assert controller.error.startswith("TMDb")
    finally:
        controller.close()

    controller, _ = _controller(factory, client=FakeClient(fail_on=7))
    try:
        controller.refresh()
        assert _settle(controller)
        assert controller.error.startswith("TMDb sunucusuna")
        assert controller.followed[0]["name"] == "Florence Pugh"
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


def test_people_page_in_the_shell(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    warnings = []

    def collect(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    previous = qInstallMessageHandler(collect)
    engine_db, factory = _seed(tmp_path)
    service = FollowedPeopleService(factory, language=lambda: "tr-TR")
    service.follow(137427, "Denis Villeneuve", "director")
    service.sync(FakeClient(), now=NOW)
    controller, _ = _controller(factory)
    try:
        application, engine, window = create_application(
            token_controller=TokenController(store=Store()),
            people_controller=controller,
        )
        QTest.keyClick(window, Qt.Key.Key_9, Qt.KeyboardModifier.ControlModifier)
        application.processEvents()
        assert window.property("currentIndex") == 9
        # The buttons are off while the page loads; a click then is lost.
        assert _settle(controller)
        grid = _items(window, "peopleGrid")[0]
        assert _wait_for(lambda: len(grid.childItems()) >= 2, 3000)
        card = [item for item in grid.childItems() if item.property("item")][0]
        assert _plain(card.property("item"))["name"] == "Denis Villeneuve"
        # Films stay behind the director's card: no news strip on the overview
        # and no film title on the card itself.
        assert _items(window, "peopleNewsCard") == []
        assert _items(window, "peopleNews") == []
        line = [item for item in _items(window, "personLine") if item.isVisible()]
        assert all("Dune" not in item.property("text") for item in line)
        assert _items(window, "peopleRow") == []
        _click(window, card)
        assert _wait_for(lambda: controller.detailId == 137427, 2000)
        assert _wait_for(lambda: len(_items(window, "peopleRow")) == 4, 3000)
        buttons = [
            item for item in _items(window, "peopleRowWatched") if item.isVisible()
        ]
        assert len(buttons) == 2
        unwatched = [item for item in buttons if item.property("text") == "İzledim"]
        assert len(unwatched) == 1
        _click(window, unwatched[0])
        assert _wait_for(
            lambda: controller.detail.get("progressText") == "2/2 izlendi", 3000
        )
        _click(window, _items(window, "peopleBack")[0])
        assert _wait_for(lambda: controller.detailId == 0, 2000)

        tabs = _items(window, "peopleTabs")[0]
        tabs.setProperty("currentIndex", 1)
        tabs.selected.emit(1)
        assert _wait_for(lambda: _items(window, "suggestionGrid")[0].isVisible(), 2000)
        window.close()
        application.processEvents()
        assert not [text for text in warnings if "tmdb.svg" not in text], warnings
    finally:
        qInstallMessageHandler(previous)
        set_locale("tr")
        engine_db.dispose()


def test_saved_show_is_not_marked_from_people(tmp_path):
    engine, factory = _seed(tmp_path)
    with factory.begin() as session:
        media = MediaRepository(session).upsert(10, MediaType.TV, "Bir Dizi")
        UserMediaRepository(session).set_status(media.id, TrackingStatus.WATCHING)
    controller, _ = _controller(factory)
    try:
        controller.follow(1190668, "Timothée Chalamet", "actor", "/tc.jpg")
        assert _settle(controller)
        controller.openDetail(1190668)
        show = [row for row in controller.detail["rows"] if row["kind"] == "tv"][0]
        assert show["saved"] and not show["canCheck"] and not show["canAdd"]
        controller.setWatched("tv", 10, True)
        assert _settle(controller)
        assert controller.error == "Diziler kendi sayfasından işaretlenir"
    finally:
        controller.close()
        engine.dispose()
