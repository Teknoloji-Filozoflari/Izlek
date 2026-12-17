"""Render the SVG logo into the PNG sizes and Windows .ico the app ships.

The window and taskbar icon must not depend on Qt's SVG plugins being present
in a frozen bundle, and PyInstaller needs an .ico for ``izlek.exe``. Run this
after changing ``src/izlek/resources/icons/izlek.svg`` and commit the output.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ICON_DIR = PROJECT_ROOT / "src/izlek/resources/icons"
ICON_SOURCE = ICON_DIR / "izlek.svg"
PNG_DIR = ICON_DIR / "app"
ICO_PATH = ICON_DIR / "izlek.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def render_png(size: int) -> bytes:
    """Return the logo rendered at ``size`` pixels as PNG bytes."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(ICON_SOURCE))
    if not renderer.isValid():
        raise RuntimeError("İzlek SVG simgesi okunamadı.")
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data.data())


def pack_ico(images: dict[int, bytes]) -> bytes:
    """Pack PNG images into one .ico file (PNG-compressed entries, Vista+)."""
    sizes = sorted(images)
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = len(header) + 16 * len(sizes)
    entries = b""
    payload = b""
    for size in sizes:
        png = images[size]
        side = 0 if size >= 256 else size
        entries += struct.pack(
            "<BBBBHHII", side, side, 0, 0, 1, 32, len(png), offset + len(payload)
        )
        payload += png
    return header + entries + payload


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication

    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    PNG_DIR.mkdir(parents=True, exist_ok=True)
    images = {size: render_png(size) for size in SIZES}
    for size, png in images.items():
        (PNG_DIR / f"izlek-{size}.png").write_bytes(png)
    ICO_PATH.write_bytes(pack_ico(images))
    print(f"{len(images)} PNG ve {ICO_PATH.name} yazıldı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
