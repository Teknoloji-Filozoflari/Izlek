"""Poster updates must not rebuild poster grids or move the user's scroll."""

from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from izlek.ui.controllers.locale_controller import LocaleController

PLACEHOLDER = (
    Path(__file__).resolve().parents[1]
    / "src/izlek/resources/images/poster-placeholder.svg"
).as_uri()

QML = b"""
import QtQuick
import QtQuick.Controls
import "components"
ApplicationWindow {
    visible: true
    width: 1180
    height: 620
    property alias grid: mediaGrid
    property alias strip: mediaStrip
    QtObject {
        id: actions
        property var states: ({})
        function add(media) {}
    }
    Column {
        anchors.fill: parent
        MediaGrid {
            id: mediaGrid
            objectName: "stableGrid"
            width: parent.width
            height: 420
            quickLibraryController: actions
            items: source.items
        }
        HorizontalMediaStrip {
            id: mediaStrip
            objectName: "stableStrip"
            width: parent.width
            items: source.items
        }
    }
}
"""


def _items(count, posters=None, offset=0):
    posters = posters or {}
    return [
        {
            "id": offset + index,
            "mediaType": "movie",
            "title": f"Film {offset + index}",
            "year": "2026",
            "score": 7.0,
            "poster": posters.get(offset + index, ""),
        }
        for index in range(1, count + 1)
    ]


def _cards(item, found=None):
    found = [] if found is None else found
    if item.objectName() == "quickLibraryAdd":
        found.append(item.parentItem())
    for child in item.childItems():
        _cards(child, found)
    return found


def _named(item, name, found=None):
    found = [] if found is None else found
    if item.objectName() == name:
        found.append(item)
    for child in item.childItems():
        _named(child, name, found)
    return found


def _titles(view):
    return sorted(
        {
            label.property("text")
            for card in _cards(view)
            if card.isVisible()
            for label in _named(card, "cardTitle")
        }
    )


class _Source(QObject):
    itemsChanged = Signal()

    def __init__(self):
        super().__init__()
        self._items = []

    def _get_items(self):
        return self._items

    items = Property("QVariantList", _get_items, notify=itemsChanged)

    def set_items(self, value):
        self._items = value
        self.itemsChanged.emit()


def _load(app):
    engine = QQmlApplicationEngine()
    locale = LocaleController(parent=engine)
    source = _Source()
    engine.rootContext().setContextProperty("i18n", locale)
    engine.rootContext().setContextProperty("source", source)
    qml = Path(__file__).resolve().parents[1] / "src/izlek/ui/qml/StabilityTest.qml"
    engine.loadData(QML, QUrl.fromLocalFile(str(qml)))
    assert engine.rootObjects()
    return engine, source, engine.rootObjects()[0]


def test_poster_arrivals_keep_cards_and_scroll_position():
    app = QGuiApplication.instance() or QGuiApplication([])
    engine, source, window = _load(app)
    try:
        grid = window.findChild(QQuickItem, "stableGrid")
        strip = window.findChild(QQuickItem, "stableStrip")
        source.set_items(_items(20))
        QTest.qWait(50)
        grid.setProperty("contentY", grid.property("contentHeight") / 3)
        strip.setProperty("contentX", strip.property("contentWidth") / 3)
        QTest.qWait(50)
        grid_y = grid.property("contentY")
        strip_x = strip.property("contentX")
        assert grid_y > 0 and strip_x > 0
        cards = _cards(grid)
        for number, card in enumerate(cards, start=1):
            card.setProperty("stabilityMarker", number)
        visible_titles = _titles(grid)

        posters = {}
        for item_id in range(1, 21):
            posters[item_id] = PLACEHOLDER
            source.set_items(_items(20, posters))
            app.processEvents()
            QTest.qWait(5)

        assert grid.property("contentY") == grid_y
        assert strip.property("contentX") == strip_x
        # The same card objects are still on screen, now with their posters.
        assert sorted(
            card.property("stabilityMarker") for card in _cards(grid)
        ) == list(range(1, len(cards) + 1))
        assert _titles(grid) == visible_titles
        for card in _cards(grid):
            assert str(card.property("posterSource").toString()) == PLACEHOLDER
    finally:
        engine.deleteLater()
        app.processEvents()


def test_new_page_starts_at_the_top():
    app = QGuiApplication.instance() or QGuiApplication([])
    engine, source, window = _load(app)
    try:
        grid = window.findChild(QQuickItem, "stableGrid")
        source.set_items(_items(20))
        QTest.qWait(50)
        grid.setProperty("contentY", grid.property("contentHeight") / 2)
        QTest.qWait(20)
        assert grid.property("contentY") > 0
        # Same length, different titles: the next Discover page.
        source.set_items(_items(20, offset=100))
        QTest.qWait(50)
        assert grid.property("contentY") == 0
        assert "Film 101" in _titles(grid)
    finally:
        engine.deleteLater()
        app.processEvents()


def test_dismissing_a_card_keeps_the_scroll_position():
    app = QGuiApplication.instance() or QGuiApplication([])
    engine, source, window = _load(app)
    try:
        grid = window.findChild(QQuickItem, "stableGrid")
        items = _items(40)
        source.set_items(items)
        QTest.qWait(50)
        columns = grid.property("columns")
        grid.setProperty("contentY", 2 * grid.property("cellHeight"))
        QTest.qWait(50)
        position = grid.property("contentY")
        assert position > 0
        dismissed = items[2 * columns + 1]
        # "Bir daha önerme" drops one visible title from the page.
        source.set_items([item for item in items if item is not dismissed])
        QTest.qWait(50)
        assert grid.property("contentY") == position
        assert dismissed["title"] not in _titles(grid)
        assert items[2 * columns + 2]["title"] in _titles(grid)
    finally:
        engine.deleteLater()
        app.processEvents()


def _settle(grid):
    for _ in range(200):
        QTest.qWait(10)
        if not grid.property("moving"):
            break
    QTest.qWait(300)  # the settle animation after the flick


def test_scrolling_stops_on_whole_rows_or_at_the_end():
    app = QGuiApplication.instance() or QGuiApplication([])
    engine, source, window = _load(app)
    try:
        grid = window.findChild(QQuickItem, "stableGrid")
        source.set_items(_items(40))
        QTest.qWait(50)
        cell = grid.property("cellHeight")
        end = grid.property("contentHeight") - grid.property("height")
        assert end % cell > 1  # the view does not hold a whole number of rows
        grid.flick(0, -900)
        _settle(grid)
        position = grid.property("contentY")
        # Mid-list: no half row at the top.
        assert 0 < position < end
        assert abs(position / cell - round(position / cell)) < 0.01
        grid.flick(0, -9000)
        _settle(grid)
        # At the end the last row sits at the bottom edge: nothing is cut
        # and no empty band is left below it.
        assert abs(grid.property("contentY") - end) < 0.5
        assert grid.property("bottomMargin") == 0
    finally:
        engine.deleteLater()
        app.processEvents()
