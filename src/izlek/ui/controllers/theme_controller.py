"""Persist and expose how the app looks: mode, colours, frames and background."""

import json
import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, QSettings, QSize, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QImage, QImageReader

from izlek.ui import appearance
from izlek.ui.appearance import PHOTO

_VALID = frozenset({"dark", "light"})
_PHOTO_SIDE = 1920
_LARGEST_RADIUS = 36


class ThemeController(QObject):
    """Turn the stored choices into the values that Theme.qml hands to the pages."""

    changed = Signal()
    photoFailed = Signal()

    def __init__(
        self,
        settings: QSettings | None = None,
        parent: QObject | None = None,
        folder: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._folder = folder
        mode = "dark"
        look: object = None
        if settings is not None:
            stored = settings.value("appearance/theme", "dark")
            if isinstance(stored, str) and stored in _VALID:
                mode = stored
            try:
                look = json.loads(str(settings.value("appearance/look", "null")))
            except ValueError:
                look = None
        self._mode = mode
        self._look = appearance.clean(look)
        if self._look["background"] == PHOTO and self._photo() is None:
            self._look["background"] = "none"
        self._colors: dict[str, str] = {}
        self._apply()

    def _photo(self) -> Path | None:
        found = sorted(self._folder.glob("photo-*.jpg")) if self._folder else []
        return found[-1] if found else None

    def _apply(self) -> None:
        self._colors = appearance.palette(self._look, self._mode)

    def _change(self, look: appearance.Look, mode: str | None = None) -> None:
        mode = mode or self._mode
        if look == self._look and mode == self._mode:
            return
        self._look, self._mode = look, mode
        self._apply()
        if self._settings is not None:
            self._settings.setValue("appearance/theme", mode)
            self._settings.setValue("appearance/look", json.dumps(look))
            self._settings.sync()
        self.changed.emit()

    def _source(self, background: str, colors: dict[str, str], mode: str) -> str:
        if background == "none":
            return ""
        if background == PHOTO:
            photo = self._photo()
            return f"image://appearance/{PHOTO}/{photo.name}" if photo else ""
        parts = [background, mode, *(colors[k][1:] for k in BackgroundInks)]
        return "image://appearance/" + "/".join(parts)

    @Property(str, notify=changed)
    def mode(self) -> str:
        return self._mode

    @Property(bool, notify=changed)
    def isLight(self) -> bool:
        return self._mode == "light"

    @Property("QVariantMap", notify=changed)
    def look(self) -> dict[str, Any]:
        return dict(self._look)

    @Property("QVariantMap", notify=changed)
    def tokens(self) -> dict[str, Any]:
        """What Theme.qml takes over."""
        data = appearance.options()
        round_ = data["corners"][self._look["corners"]]
        line = self._look["line"]
        backed = self._look["background"] != "none"
        return {
            **self._colors,
            "border": appearance.line_color(self._colors, line),
            "corners": round_,
            "largestRadius": _LARGEST_RADIUS,
            "lineWidth": data["lines"][line],
            "backed": backed,
            "veil": appearance.veil(self._look, self._mode),
            "panelOpacity": 1 - self._look["clear"] / 100 if backed else 1.0,
        }

    @Property(str, notify=changed)
    def backgroundSource(self) -> str:
        source = self._source(self._look["background"], self._colors, self._mode)
        if self._look["background"] == PHOTO and source:
            source += f"/{self._look['blur']}"
        return source

    @Property(str, notify=changed)
    def photoSource(self) -> str:
        return self._source(PHOTO, self._colors, self._mode)

    @Property(bool, notify=changed)
    def ownAccent(self) -> bool:
        return self._look["accent"].startswith("#")

    @Property("QVariantList", constant=True)
    def presets(self) -> list[dict[str, Any]]:
        """The ready-made looks, each with the colours for its small picture."""
        result = []
        for item in appearance.options()["presets"]:
            look, mode = appearance.clean(item["look"]), item.get("mode", "dark")
            colors = appearance.palette(look, mode)
            source = self._source(look["background"], colors, mode)
            result.append({"id": item["id"], "colors": colors, "source": source})
        return result

    @Property(str, notify=changed)
    def preset(self) -> str:
        """The ready-made look that is on, if any."""
        for item in appearance.options()["presets"]:
            if appearance.clean(item["look"]) == self._look and (
                item.get("mode", self._mode) == self._mode
            ):
                return item["id"]
        return ""

    @Property("QVariantList", notify=changed)
    def accents(self) -> list[dict[str, str]]:
        return [
            {"id": item["id"], "color": appearance.palette(
                {**self._look, "accent": item["id"]}, self._mode)["accent"]}
            for item in appearance.options()["accents"]
        ]

    @Property("QVariantList", notify=changed)
    def tones(self) -> list[dict[str, str]]:
        result = []
        for item in appearance.options()["tones"]:
            colors = appearance.palette({**self._look, "tone": item["id"]}, self._mode)
            result.append({"id": item["id"], "color": colors["background"],
                           "panel": colors["elevated"]})
        return result

    @Property("QVariantList", notify=changed)
    def backgrounds(self) -> list[dict[str, str]]:
        return [
            {"id": item["id"],
             "source": self._source(item["id"], self._colors, self._mode)}
            for item in appearance.options()["backgrounds"]
        ]

    @Property("QVariantList", constant=True)
    def cornerChoices(self) -> list[str]:
        return list(appearance.options()["corners"])

    @Property("QVariantList", constant=True)
    def lineChoices(self) -> list[str]:
        return list(appearance.options()["lines"])

    @Slot(str)
    def setMode(self, mode: str) -> None:
        if mode in _VALID:
            self._change(self._look, mode)

    @Slot(int)
    def setModeIndex(self, index: int) -> None:
        self.setMode("light" if index == 1 else "dark")

    @Slot(str, "QVariant")
    def choose(self, key: str, value: object) -> None:
        if key == "background" and value == PHOTO and self._photo() is None:
            return
        self._change(appearance.changed(self._look, key, value))

    @Slot(QColor)
    def chooseColor(self, color: QColor) -> None:
        self.choose("accent", color.name())

    @Slot(str)
    def choosePreset(self, name: str) -> None:
        for item in appearance.options()["presets"]:
            if item["id"] == name:
                self._change(appearance.clean(item["look"]), item.get("mode"))

    @Slot()
    def reset(self) -> None:
        self._change(appearance.clean(None))

    @Slot(QUrl)
    def setPhoto(self, url: QUrl) -> None:
        """Keep a smaller copy, so the picture may move or go later."""
        image = _read_photo(url.toLocalFile()) if url.isLocalFile() else QImage()
        if image.isNull() or self._folder is None:
            self.photoFailed.emit()
            return
        name = self._folder / f"photo-{time.time_ns()}.jpg"
        try:
            self._folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError:
            self.photoFailed.emit()
            return
        if not image.save(str(name), "JPG", 88):
            name.unlink(missing_ok=True)
            self.photoFailed.emit()
            return
        self._forget_photos(except_for=name)
        look = appearance.changed(self._look, "background", PHOTO)
        if look == self._look:
            self.changed.emit()
        else:
            self._change(look)

    @Slot()
    def removePhoto(self) -> None:
        self._forget_photos()
        if self._look["background"] == PHOTO:
            self._change({**self._look, "background": "none"})
        else:
            self.changed.emit()

    def _forget_photos(self, except_for: Path | None = None) -> None:
        for path in self._folder.glob("photo-*.jpg") if self._folder else ():
            if path != except_for:
                path.unlink(missing_ok=True)


BackgroundInks = ("background", "accent", "text")


def _read_photo(path: str) -> QImage:
    reader = QImageReader(path)
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and max(size.width(), size.height()) > _PHOTO_SIDE:
        reader.setScaledSize(
            size.scaled(
                QSize(_PHOTO_SIDE, _PHOTO_SIDE), Qt.AspectRatioMode.KeepAspectRatio
            )
        )
    image = reader.read()
    # A photo with see-through parts would turn black there.
    return image.convertToFormat(QImage.Format.Format_RGB32)
