"""Pages can be left out of the menu, and every page scrolls with our own bar."""

import re
from pathlib import Path

import PySide6
import pytest
from PySide6.QtCore import QObject, QPointF, QSettings, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

import izlek
from izlek.app import create_application
from izlek.i18n import set_locale
from izlek.security.token_store import StoredToken
from izlek.ui.controllers.sidebar_controller import OPTIONAL_PAGES, SidebarController
from izlek.ui.controllers.token_controller import TokenController
from test_global_search import find_visual, wait_for

QML = Path(izlek.__file__).parent / "ui" / "qml"


class _Store:
    def load(self):
        return StoredToken("test-only", "keyring")


def _settings(path):
    return QSettings(str(path / "window.ini"), QSettings.Format.IniFormat)


@pytest.mark.parametrize("pages", [["upcoming"], ["upcoming", "awards"]])
def test_hidden_pages_are_kept(tmp_path, pages):
    menu = SidebarController(_settings(tmp_path))
    assert menu.hidden == []
    for page in pages:
        menu.setShown(page, False)
    again = SidebarController(_settings(tmp_path))
    assert sorted(again.hidden) == sorted(pages)
    for page in pages:
        again.setShown(page, True)
    assert SidebarController(_settings(tmp_path)).hidden == []


def test_home_and_settings_cannot_be_hidden(tmp_path):
    settings = _settings(tmp_path)
    settings.setValue("ui/sidebar_hidden", "home settings nosuch upcoming")
    menu = SidebarController(settings)
    assert menu.hidden == ["upcoming"]
    menu.setShown("settings", False)
    assert menu.hidden == ["upcoming"]


def test_a_page_turned_off_in_settings_leaves_the_menu(tmp_path):
    application, engine, window = create_application(
        token_controller=TokenController(store=_Store()),
        sidebar_controller=SidebarController(_settings(tmp_path)),
    )
    try:
        window.navigate(5)
        content = window.contentItem()
        wait_for(application, lambda: find_visual(content, "menuPage_upcoming"))
        for page in OPTIONAL_PAGES:
            item = window.findChild(QQuickItem, "nav" + page.capitalize())
            row = find_visual(content, "menuPage_" + page)
            assert item.isVisible() and row.property("on") is True
            assert row.property("text") == item.property("label")
            row.clicked.emit()
            assert not item.isVisible() and row.property("on") is False
        assert window.findChild(QQuickItem, "navHome").isVisible()
        assert window.findChild(QQuickItem, "navSettings").isVisible()
        find_visual(content, "menuPage_upcoming").clicked.emit()
        assert window.findChild(QQuickItem, "navUpcoming").isVisible()
        window.navigate(3)
        assert window.property("currentIndex") == 3
    finally:
        window.close()
        application.processEvents()


def test_no_page_uses_the_bar_of_the_system():
    native = re.compile(r"(?<![\w.])Scroll(Bar|View|Indicator)\s*\{")
    found = [
        path.name
        for path in QML.rglob("*.qml")
        if native.search(path.read_text("utf-8"))
    ]
    assert found == []


def test_folded_menu_is_centred(tmp_path):
    application, engine, window = create_application(
        token_controller=TokenController(store=_Store()),
        sidebar_controller=SidebarController(_settings(tmp_path)),
    )
    try:
        application.processEvents()
        sidebar = window.findChild(QQuickItem, "sidebar")

        def middle(item):
            return item.mapToItem(sidebar, QPointF(item.width() / 2, 0)).x()

        names = ["home", *OPTIONAL_PAGES, "settings"]
        items = [
            window.findChild(QQuickItem, "nav" + name.capitalize()) for name in names
        ]
        for item in [*items, window.findChild(QQuickItem, "sidebarToggle")]:
            icon = find_visual(item, "navIcon")
            # Nothing but the paddings may place the row, or the two compete.
            row = item.property("contentItem")
            assert (row.x(), row.width()) == (item.property("leftPadding"), 48)
            assert middle(item) == pytest.approx(sidebar.width() / 2, abs=0.6)
            assert middle(icon) == pytest.approx(sidebar.width() / 2, abs=0.6)
        logo = window.findChild(QQuickItem, "sidebarLogo")
        assert middle(logo) == pytest.approx(sidebar.width() / 2, abs=0.6)
    finally:
        window.close()
        application.processEvents()


def test_system_drawn_controls_are_not_used():
    # Without their own drawing these turn white on Windows.
    native = re.compile(
        r"(?<![\w.])(CheckBox|Switch|ComboBox|ProgressBar|BusyIndicator|ToolTip)"
        r"(\s*\{|\.\w+:)"
    )
    found = [
        path.name
        for path in QML.rglob("*.qml")
        if native.search(path.read_text("utf-8"))
    ]
    assert found == []


def test_our_components_do_not_share_a_name_with_qt():
    # Qt's own SearchField once replaced ours, white, in the search window.
    controls = Path(PySide6.__file__).parent
    names = {path.stem for path in controls.rglob("QtQuick/Controls/**/*.qml")}
    assert not names & {path.stem for path in (QML / "components").glob("*.qml")}


def _shown(item, name):
    if item.objectName() == name and item.isVisible():
        yield item
    for child in item.childItems():
        yield from _shown(child, name)


def _middle(item):
    return item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()


def test_language_list_works_with_mouse_and_keyboard():
    application, engine, window = create_application(
        token_controller=TokenController(store=_Store())
    )
    try:
        window.resize(1280, 800)
        window.navigate(5)
        content = window.contentItem()
        wait_for(application, lambda: any(_shown(content, "languagePicker")))
        locale = engine.rootContext().contextProperty("i18n")

        def options():
            return list(_shown(content, "filterOptionLabel"))

        def click(item):
            QTest.mouseClick(
                window,
                Qt.MouseButton.LeftButton,
                Qt.KeyboardModifier.NoModifier,
                _middle(item),
            )

        def open_list():
            click(next(_shown(content, "languagePicker")))
            wait_for(application, lambda: len(options()) >= 8)

        open_list()
        QTest.keyClick(window, Qt.Key.Key_Down)
        QTest.keyClick(window, Qt.Key.Key_Return)
        wait_for(application, lambda: locale.locale == "en" and not options())
        open_list()
        QTest.keyClick(window, Qt.Key.Key_Escape)
        wait_for(application, lambda: not options())
        assert locale.locale == "en" and window.property("currentIndex") == 5
        open_list()
        click(next(item for item in options() if item.property("text") == "Türkçe"))
        wait_for(application, lambda: locale.locale == "tr" and not options())
    finally:
        set_locale("tr")
        window.close()
        application.processEvents()


def test_hint_shows_the_name_of_a_menu_item():
    application, engine, window = create_application(
        token_controller=TokenController(store=_Store())
    )
    try:
        application.processEvents()
        item = window.findChild(QQuickItem, "navUpcoming")

        def hint():
            return window.findChild(QObject, "hintPopup") or next(
                (
                    child.property("item")
                    for child in item.childItems()
                    if child.property("shown")
                ),
                None,
            )

        assert hint() is None
        QTest.mouseMove(window, _middle(item))
        wait_for(application, lambda: hint() and hint().property("opened"))
        assert hint().property("text") == item.property("label")
        assert hint().property("height") > 20
    finally:
        window.close()
        application.processEvents()
