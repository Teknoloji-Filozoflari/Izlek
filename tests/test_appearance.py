"""Chosen colours, frames and backgrounds, and where they are kept."""

import json
import re
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QSettings, QSize, QUrl
from PySide6.QtGui import QColor, QImage
from PySide6.QtQuick import QQuickItem

from izlek.app import create_application
from izlek.security.token_store import StoredToken
from izlek.ui import appearance
from izlek.ui.background_provider import BackgroundProvider
from izlek.ui.controllers.theme_controller import ThemeController
from izlek.ui.controllers.token_controller import TokenController
from test_global_search import find_visual, wait_for

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "sync-spec/appearance.json").read_text(encoding="utf-8"))


class _Store:
    def load(self):
        return StoredToken("test-only", "keyring")


@pytest.fixture
def controller(tmp_path):
    def make():
        settings = QSettings(str(tmp_path / "window.ini"), QSettings.Format.IniFormat)
        return ThemeController(settings=settings, folder=tmp_path / "pictures")

    return make


def _photo(path: Path, size: QSize) -> QUrl:
    image = QImage(size, QImage.Format.Format_RGB32)
    image.fill(QColor("#c04020"))
    assert image.save(str(path))
    return QUrl.fromLocalFile(str(path))


def test_looks_have_the_colours_the_phone_computes():
    for case in SPEC["looks"]:
        look = appearance.clean(case["look"])
        colors = appearance.palette(look, case["mode"], case["app"])
        assert colors == case["colors"], case["look"]
        assert appearance.inks(colors, case["mode"]) == case["inks"]
        assert appearance.line_color(colors, look["line"]) == case["line"]
    for case in SPEC["clean"]:
        assert appearance.clean(case["given"]) == case["look"]


def test_default_look_is_what_the_theme_file_has():
    qml = (ROOT / "src/izlek/ui/qml/theme/Theme.qml").read_text(encoding="utf-8")
    found = re.findall(r'chosen\.(\w+) \|\| \(isLight \? "(.+?)" : "(.+?)"\)', qml)
    base = appearance.options()["base"]["desktop"]
    assert {key: light.lower() for key, light, _dark in found} == base["light"]
    assert {key: dark.lower() for key, _light, dark in found} == base["dark"]


def test_light_theme_has_every_line_icon():
    icons = ROOT / "src/izlek/resources/icons"
    lines = {
        path.name: path.read_text(encoding="utf-8").replace("#C7D1DD", "#3B4A5C")
        for path in icons.glob("*.svg")
        if "#C7D1DD" in path.read_text(encoding="utf-8")
    }
    assert lines == {
        path.name: path.read_text(encoding="utf-8")
        for path in (icons / "light").glob("*.svg")
    }


def test_every_choice_has_a_name_in_the_texts():
    texts = json.loads(
        (ROOT / "src/izlek/i18n/locales/tr.json").read_text(encoding="utf-8")
    )["appearance"]
    data = appearance.options()
    for kind in ("accent", "tone", "background", "preset"):
        for item in data[f"{kind}s"]:
            assert f"{kind}_{item['id']}" in texts
    for kind in ("corners", "line"):
        for item in data["lines" if kind == "line" else kind]:
            assert f"{kind}_{item}" in texts


def test_choices_are_kept_and_reset(controller):
    theme = controller()
    assert theme.preset == "today" and theme.backgroundSource == ""
    before = theme.tokens
    theme.choose("accent", "red")
    theme.choose("corners", "pill")
    theme.choose("dim", 250)
    theme.choose("accent", "no such colour")
    assert theme.look["accent"] == "teal"
    theme.chooseColor(QColor("#123456"))
    reopened = controller()
    assert reopened.look["accent"] == "#123456" and reopened.ownAccent
    assert reopened.look["dim"] == 90 and reopened.tokens["corners"] == 2.4
    reopened.reset()
    assert reopened.tokens == before
    assert controller().tokens == before


def test_a_background_shows_through_the_panels(controller):
    theme = controller()
    theme.choose("background", "waves")
    assert theme.look["clear"] == 20 and theme.tokens["panelOpacity"] == 0.8
    theme.choose("clear", 0)
    theme.choose("background", "film")
    assert theme.look["clear"] == 0
    theme.choose("background", "photo")
    assert theme.look["background"] == "film"


def test_dark_text_gets_a_lighter_picture(controller):
    theme = controller()
    theme.choosePreset("day")
    assert theme.look["dim"] == 20
    assert theme.tokens["veil"] == pytest.approx(0.48)
    theme.setMode("dark")
    assert theme.tokens["veil"] == pytest.approx(0.2)


def test_ready_made_looks_are_recognised(controller):
    theme = controller()
    for item in theme.presets:
        theme.choosePreset(item["id"])
        assert theme.preset == item["id"]
    theme.choosePreset("day")
    assert theme.isLight
    theme.choose("line", "bold")
    assert theme.preset == ""


def test_damaged_settings_fall_back(tmp_path, controller):
    settings = QSettings(str(tmp_path / "window.ini"), QSettings.Format.IniFormat)
    settings.setValue("appearance/look", "{broken")
    settings.sync()
    assert controller().preset == "today"


def test_photo_is_copied_replaced_and_removed(tmp_path, controller):
    theme, failed = controller(), []
    theme.photoFailed.connect(lambda: failed.append(1))
    original = tmp_path / "large.png"
    theme.setPhoto(_photo(original, QSize(4000, 1000)))
    folder = tmp_path / "pictures"
    (first,) = folder.iterdir()
    assert QImage(str(first)).size() == QSize(1920, 480)
    assert theme.look["background"] == "photo" and theme.look["dim"] == 45
    original.unlink()
    theme.setPhoto(_photo(tmp_path / "second.jpg", QSize(300, 600)))
    (second,) = folder.iterdir()
    assert second != first
    (tmp_path / "note.png").write_text("not a picture")
    theme.setPhoto(QUrl.fromLocalFile(str(tmp_path / "note.png")))
    assert failed == [1] and list(folder.iterdir()) == [second]
    second.unlink()
    assert controller().look["background"] == "none"
    theme.setPhoto(_photo(tmp_path / "third.jpg", QSize(300, 600)))
    theme.removePhoto()
    assert not list(folder.iterdir()) and theme.look["background"] == "none"


def test_backgrounds_are_painted_in_the_chosen_colours(tmp_path, controller):
    theme, provider = controller(), BackgroundProvider(tmp_path / "pictures")

    def image(source: str, *size: int) -> QImage:
        name = source.removeprefix("image://appearance/")
        return provider.requestImage(name, QSize(), QSize(*size))

    for item in theme.backgrounds:
        painted = image(item["source"], 80, 50)
        assert painted.size() == QSize(80, 50), item["id"]
    theme.choosePreset("cinema")
    middle = image(theme.backgroundSource, 80, 50).pixelColor(40, 25)
    assert middle.red() > middle.green() + 20
    theme.setPhoto(_photo(tmp_path / "a.png", QSize(640, 400)))
    theme.choose("blur", 30)
    assert image(theme.backgroundSource).size() == QSize(640, 400)
    assert image("nosuch/dark/000000/000000/000000").isNull()


def test_settings_page_changes_the_whole_window():
    application, engine, window = create_application(
        token_controller=TokenController(store=_Store())
    )
    try:
        window.resize(1280, 800)
        window.navigate(5)
        content = window.contentItem()
        wait_for(application, lambda: find_visual(content, "preset_cinema"))
        theme = engine.rootContext().contextProperty("themeController")
        page = window.findChild(QQuickItem, "settingsPage")
        backdrop = window.findChild(QQuickItem, "windowBackground")
        opaque = page.property("color")
        assert opaque == QColor("#0c1018") and not backdrop.isVisible()
        for name in ("preset_cinema", "accent_blue", "tone_ocean", "background_stars"):
            find_visual(content, name).clicked.emit()
        assert theme.look["accent"] == "blue" and theme.look["tone"] == "ocean"
        assert theme.look["background"] == "stars"
        assert backdrop.property("sourceSize") == QSize(1600, 1000)
        assert backdrop.isVisible() and page.property("color").alpha() == 0
        corners = window.findChild(QObject, "cornersControl")
        assert corners.property("currentIndex") == 0
        find_visual(content, "resetAppearanceButton").clicked.emit()
        assert page.property("color") == opaque and not backdrop.isVisible()
        assert corners.property("currentIndex") == 1
    finally:
        window.close()
        application.processEvents()
