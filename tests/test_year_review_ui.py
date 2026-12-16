"""Year in review controller, its page and the share card in the shell."""

from datetime import UTC, date, datetime

from PySide6.QtCore import QPoint, QPointF, Qt, QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from izlek.app import create_application
from izlek.db.engine import create_session_factory, initialize_database
from izlek.i18n import set_locale
from izlek.security.token_store import StoredToken
from izlek.services.year_review import YearReviewService
from izlek.ui.controllers.token_controller import TokenController
from izlek.ui.controllers.year_review_controller import (
    YearReviewController,
    turkish_locative,
)
from test_awards_ui import _items, _wait_for
from test_tv_detail import FakeImages
from test_year_review import _movie, _show

TODAY = date(2026, 12, 15)


class Store:
    def load(self):
        return StoredToken("test-only", "keyring")


def _seed(tmp_path):
    engine = initialize_database(tmp_path / "ui.sqlite3")
    factory = create_session_factory(engine)
    with factory.begin() as session:
        _movie(
            session, 1, "Early", datetime(2026, 1, 3, 20), rating=9,
            genres=["Dram"], cast=["Ada"], directors=["Kim"], language="ko",
        )
        _movie(
            session, 2, "Late", datetime(2026, 12, 12, 21), rating=7,
            genres=["Dram"], cast=["Ada"], directors=["Kim"],
        )
        _show(
            session, 10, "The Long Show",
            [datetime(2026, 3, 8, 18, minute) for minute in range(0, 40, 10)],
            genres=["Komedi"],
        )
        _movie(session, 3, "Old", datetime(2025, 5, 1, 20))
    return engine, factory


def _controller(factory, tmp_path):
    QGuiApplication.instance() or QGuiApplication([])
    set_locale("tr")
    return YearReviewController(
        YearReviewService(factory, zone=UTC),
        images=FakeImages(),
        today=lambda: TODAY,
        pictures_dir=tmp_path / "Resimler",
    )


def test_turkish_year_endings():
    assert turkish_locative(2026) == "2026'da"
    assert turkish_locative(2025) == "2025'te"
    assert turkish_locative(2027) == "2027'de"
    assert turkish_locative(2030) == "2030'da"
    assert turkish_locative(2040) == "2040'ta"
    assert turkish_locative(2000) == "2000'de"


def test_controller_presents_the_year_and_switches(tmp_path):
    engine, factory = _seed(tmp_path)
    controller = _controller(factory, tmp_path)
    try:
        controller.refresh()
        assert _wait_for(lambda: not controller.busy and controller.year, 3000)
        assert controller.year == 2026
        assert controller.years == [
            {"year": 2026, "selected": True},
            {"year": 2025, "selected": False},
        ]
        review = controller.review
        assert review["title"] == "2026'da İzlek"
        assert review["hours"] == 7  # 200 film + 200 episode minutes
        assert review["hoursText"] == "7 saat izledin"
        assert review["daysText"].startswith("Yaklaşık 0 gün")
        assert review["peakText"] == "En yoğun ay: Mart, 3 saat"
        assert [m["label"] for m in review["months"]][:3] == ["Oca", "Şub", "Mar"]
        assert review["topShows"][0]["line"] == "4 bölüm · 3 saat"
        assert review["topShows"][0]["initials"] == "TL"
        assert review["films"] == [
            {"title": "Early", "score": "9/10"},
            {"title": "Late", "score": "7/10"},
        ]
        assert review["firstFilm"] == "Early, 3 Ocak"
        assert review["lastFilm"] == "Late, 12 Aralık"
        assert review["actor"] == "Ada · 2 yapım"
        assert review["director"] == "Kim · 2 film"
        labels = [record["label"] for record in review["records"]]
        assert labels == ["En uzun maraton", "Farklı dil"]
        assert review["records"][0]["note"] == "8 Mart, The Long Show"
        assert review["records"][1]["note"] == "En çok English, sonra 한국어"
        assert review["topFilm"] == "Early" and review["topGenre"] == "Dram"
        assert controller.banner["title"] == "2026 özetin hazır"
        assert controller.banner["detail"] == "7 saat, 2 film, 4 bölüm"

        controller.setYear(2025)
        assert _wait_for(lambda: controller.year == 2025 and not controller.busy, 3000)
        assert controller.review["title"] == "2025'te İzlek"
        assert controller.review["films"] == []
        assert controller.banner["title"] == "2026 özetin hazır"

        set_locale("en")
        controller.refresh_locale()
        assert controller.review["title"] == "Your 2025 on İzlek"
    finally:
        set_locale("tr")
        controller.close()
        engine.dispose()


def test_card_paths_and_messages(tmp_path):
    engine, factory = _seed(tmp_path)
    controller = _controller(factory, tmp_path)
    try:
        controller.refresh()
        assert _wait_for(lambda: controller.year == 2026, 3000)
        first = controller.nextCardPath("portrait")
        assert first.endswith("Resimler/izlek-2026.png")
        open(first, "wb").close()
        assert controller.nextCardPath("portrait").endswith("izlek-2026-2.png")
        assert controller.nextCardPath("story").endswith("izlek-2026-story.png")
        assert controller.cardSize("story") == {"width": 1080, "height": 1920}
        controller.cardWritten(first, False, True)
        assert controller.message == f"Kaydedildi: {first}"
        controller.cardWritten(first, False, False)
        assert controller.message == "Resim kaydedilemedi."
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


def test_year_review_page_in_the_shell(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    warnings = []

    def collect(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    previous = qInstallMessageHandler(collect)
    engine_db, factory = _seed(tmp_path)
    controller = _controller(factory, tmp_path)
    try:
        application, engine, window = create_application(
            token_controller=TokenController(store=Store()),
            year_review_controller=controller,
        )
        QTest.keyClick(window, Qt.Key.Key_5, Qt.KeyboardModifier.ControlModifier)
        application.processEvents()
        assert window.property("currentIndex") == 4
        assert _wait_for(
            lambda: _items(window, "yearReviewBanner")
            and _items(window, "yearReviewBanner")[0].isVisible(),
            3000,
        )
        _click(window, _items(window, "yearReviewOpen")[0])
        stack = window.findChild(QQuickItem, "contentStack")
        assert _wait_for(
            lambda: stack.property("currentItem").objectName() == "yearReviewPage",
            2000,
        )
        assert _wait_for(lambda: len(_items(window, "yearReviewShow")) == 1, 3000)
        title = _items(window, "yearReviewTitle")[0]
        assert title.property("text") == "2026'da İzlek"
        assert len(_items(window, "yearReviewRecord")) == 2

        _click(window, _items(window, "yearReviewShare")[0])
        assert _wait_for(lambda: _items(window, "yearReviewSave"), 2000)
        _click(window, _items(window, "yearReviewSave")[0])
        saved = tmp_path / "Resimler" / "izlek-2026.png"
        assert _wait_for(saved.exists, 3000)
        assert _wait_for(lambda: controller.message.startswith("Kaydedildi"), 3000)

        _click(window, _items(window, "yearReviewCopy")[0])
        assert _wait_for(lambda: controller.message == "Kart panoya kopyalandı.", 3000)
        assert not QGuiApplication.clipboard().image().isNull()

        QTest.keyClick(window, Qt.Key.Key_Escape)
        QTest.keyClick(window, Qt.Key.Key_Escape)
        application.processEvents()
        assert _wait_for(lambda: stack.property("depth") == 1, 2000)
        window.close()
        application.processEvents()
        assert not [text for text in warnings if "tmdb.svg" not in text], warnings
    finally:
        qInstallMessageHandler(previous)
        engine_db.dispose()
