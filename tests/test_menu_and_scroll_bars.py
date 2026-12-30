"""Pages can be left out of the menu, and every page scrolls with our own bar."""

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, QSettings
from PySide6.QtQuick import QQuickItem

import izlek
from izlek.app import create_application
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
            assert middle(item) == pytest.approx(sidebar.width() / 2, abs=0.6)
            assert middle(icon) == pytest.approx(sidebar.width() / 2, abs=0.6)
        logo = window.findChild(QQuickItem, "sidebarLogo")
        assert middle(logo) == pytest.approx(sidebar.width() / 2, abs=0.6)
    finally:
        window.close()
        application.processEvents()
