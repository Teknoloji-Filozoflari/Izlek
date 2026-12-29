"""Paints the backgrounds that Main.qml and the settings page show."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQuick import QQuickImageProvider

from izlek.ui import appearance

_SMOOTH = Qt.TransformationMode.SmoothTransformation
_SMALL = 240
_CROP = Qt.AspectRatioMode.KeepAspectRatioByExpanding


class BackgroundProvider(QQuickImageProvider):
    """Serves ``image://appearance/…``; everything it needs is in the address.

    A drawing: ``<name>/<mode>/<background>/<accent>/<text>``.
    The user's photo: ``photo/<file>/<blur>``.
    Images must not ask for it with ``asynchronous: true``, see Main.qml.
    """

    def __init__(self, folder: Path) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._folder = folder

    def requestImage(self, name: str, size: QSize, wanted: QSize) -> QImage:
        what, *rest = name.split("/")
        if what == appearance.PHOTO:
            image = self._photo(*rest)
        else:
            small = 0 < wanted.width() <= _SMALL
            image = _drawing("small" if small else "wide", what, *rest)
        if wanted.width() > 0 and wanted.height() > 0 and not image.isNull():
            image = image.scaled(wanted, _CROP, _SMOOTH)
        return image

    def _photo(self, file: str, blur: str = "0") -> QImage:
        image = QImage(str(self._folder / Path(file).name))
        return _blurred(image, int(blur)) if int(blur) and not image.isNull() else image


def _blurred(image: QImage, blur: int) -> QImage:
    """Shrink and grow in small steps: cheap, and works without a graphics card."""
    full = image.size()
    sizes = [full]
    while sizes[-1].width() * (1 + blur * 0.6) > full.width():
        half = sizes[-1] / 1.5
        if min(half.width(), half.height()) < 4:
            break
        sizes.append(half)
    for size in (*sizes[1:], *sizes[-2::-1]):
        image = image.scaled(size, Qt.AspectRatioMode.IgnoreAspectRatio, _SMOOTH)
    return image


def _drawing(
    shape: str, name: str, mode: str, background: str, accent: str, text: str
) -> QImage:
    drawing = next(
        (item for item in appearance.options()["backgrounds"] if item["id"] == name),
        None,
    )
    if drawing is None:
        return QImage()
    colors = {"accent": f"#{accent}", "text": f"#{text}"}
    inks = appearance.inks(colors, mode)
    result = QImage()
    for ink in drawing["inks"]:
        mask = QImage(str(appearance.FOLDER / f"{name}-{ink}-{shape}.png"))
        mask = mask.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        if result.isNull():
            result = QImage(mask.size(), QImage.Format.Format_RGB32)
            result.fill(QColor(f"#{background}"))
        painter = QPainter(mask)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(mask.rect(), QColor(inks[ink]))
        painter.end()
        painter = QPainter(result)
        painter.drawImage(0, 0, mask)
        painter.end()
    return result
