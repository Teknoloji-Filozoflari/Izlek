"""Draw the backgrounds of the appearance settings.

Run with ``python scripts/make_backgrounds.py`` after changing a drawing, and
commit the files it writes to ``src/izlek/resources/appearance``.

A drawing has no colours of its own. Each colour in it is a mix of a few inks
over the page's background, and every step of drawing keeps that linear. So a
drawing splits into one mask per ink, which the apps fill with the colours of
the chosen look and lay on top of each other.
"""

import json
import math
import os
from collections.abc import Callable
from multiprocessing import Pool
from pathlib import Path
from random import Random

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    qRgba,
)

FOLDER = Path(__file__).resolve().parents[1] / "src/izlek/resources/appearance"
SIZES = {"wide": (1600, 1000), "tall": (900, 1600), "small": (240, 150)}
INKS = ("accent", "warm", "cool", "deep", "text", "glow")

Ink = dict[str, float]
PAPER: Ink = {}
ACCENT: Ink = {"accent": 1}
WARM: Ink = {"warm": 1}
COOL: Ink = {"cool": 1}
DEEP: Ink = {"deep": 1}
TEXT: Ink = {"text": 1}
GLOW: Ink = {"glow": 1}


def mix(first: Ink, second: Ink, share: float) -> Ink:
    return {
        ink: first.get(ink, 0) * (1 - share) + second.get(ink, 0) * share
        for ink in {*first, *second}
    }


class Sheet:
    """A canvas that shows how much of three inks is in every pixel."""

    def __init__(self, size: tuple[int, int], inks: tuple[str, ...]) -> None:
        self.w, self.h = size
        self.long = max(size)
        self.inks = inks
        self.image = QImage(self.w, self.h, QImage.Format.Format_RGBA64_Premultiplied)
        self.image.fill(QColor(0, 0, 0))
        self.painter = QPainter(self.image)
        self.painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    def color(self, ink: Ink, alpha: float = 1) -> QColor:
        parts = [min(1.0, max(0.0, ink.get(name, 0))) for name in self.inks]
        return QColor.fromRgbF(*parts, min(1.0, max(0.0, alpha)))

    def rect(self, x: float, y: float, w: float, h: float, brush: QBrush | QColor):
        self.painter.fillRect(QRectF(x, y, w, h), brush)

    def dot(self, x: float, y: float, radius: float, color: QColor) -> None:
        path = QPainterPath()
        path.addEllipse(QPointF(x, y), radius, radius)
        self.painter.fillPath(path, color)

    def fade(self, start, end, stops) -> QBrush:
        gradient = QLinearGradient(QPointF(*start), QPointF(*end))
        for at, ink, alpha in stops:
            gradient.setColorAt(at, self.color(ink, alpha))
        return QBrush(gradient)

    def sky(self, share: float) -> None:
        brush = self.fade(
            (0, 0), (0, self.h), [(0, mix(PAPER, ACCENT, share), 1), (1, PAPER, 1)]
        )
        self.rect(0, 0, self.w, self.h, brush)

    def glow(self, x: float, y: float, radius: float, ink: Ink, alpha: float) -> None:
        gradient = QRadialGradient(QPointF(x, y), radius)
        for at, part in ((0, 1), (0.45, 0.38), (1, 0)):
            gradient.setColorAt(at, self.color(ink, alpha * part))
        self.rect(x - radius, y - radius, 2 * radius, 2 * radius, QBrush(gradient))

    def stars(self, count: int, seed: int) -> None:
        random, unit = Random(seed).random, self.long / 1200
        for _ in range(count):
            size, light, x, y = random(), random(), random(), random()
            color = self.color(ACCENT if size > 0.8 else TEXT, 0.25 + light * 0.65)
            radius = max(0.45, (size**6 * 2.6 + 0.6) * unit)
            self.dot(x * self.w, y * self.h, radius, color)

    def land(self, heights: list[float], color: QColor) -> None:
        path = QPainterPath(QPointF(0, self.h))
        last = len(heights) - 1
        for index, height in enumerate(heights):
            path.lineTo(index / last * self.w, height * self.h)
        path.lineTo(self.w, self.h)
        self.painter.fillPath(path, color)


def galaxy(s: Sheet) -> None:
    wide = s.w > s.h
    x, y = s.w * (0.4 if wide else 0.66), s.h * (0.09 if wide else 0.07)
    random = Random(7).random
    s.stars(240, 3)
    s.glow(x, y, s.long * 0.6, ACCENT, 0.34)
    s.glow(s.w * 0.15, s.h * 0.8, s.long * 0.5, WARM, 0.26)
    s.painter.save()
    s.painter.translate(x, y)
    s.painter.rotate(math.degrees(-0.42))
    s.painter.scale(1, 0.4)
    s.glow(0, 0, s.long * 0.44, mix(ACCENT, COOL, 0.5), 0.5)
    for index in range(5200):
        far = random()
        angle = index % 2 * math.pi + far * 5.6 + (random() - 0.5) * (1.15 - far * 0.5)
        radius = s.long * (0.02 + far * 0.48)
        hue = random() * 1.4 - 0.4
        tint = mix(ACCENT, WARM if hue > 0 else COOL, abs(hue))
        ink = mix(ACCENT, GLOW, 0.55) if random() > 0.35 else tint
        size = s.long / 1200 * (0.7 + random() * 1.7)
        s.rect(
            math.cos(angle) * radius, math.sin(angle) * radius, size, size * 1.9,
            s.color(ink, (1 - far * 0.75) * (0.25 + random() * 0.6)),
        )
    s.glow(0, 0, s.long * 0.13, GLOW, 0.95)
    s.painter.restore()


def stars(s: Sheet) -> None:
    s.sky(0.24)
    s.stars(420, 11)
    unit = s.long / 1200
    dipper = [(0.1, 0.2), (0.2, 0.12), (0.31, 0.22), (0.44, 0.17), (0.48, 0.34),
              (0.33, 0.4), (0.31, 0.22)]
    chain = [(0.66, 0.62), (0.75, 0.52), (0.86, 0.58), (0.93, 0.46)]
    for shape in (dipper, chain):
        points = [QPointF(x * s.w, y * s.h) for x, y in shape]
        s.painter.setPen(QPen(s.color(ACCENT, 0.5), 1.3 * unit))
        s.painter.drawPolyline(points)
        for point in points:
            s.glow(point.x(), point.y(), 16 * unit, ACCENT, 0.7)
            s.dot(point.x(), point.y(), 2.8 * unit, s.color(TEXT))


def aurora(s: Sheet) -> None:
    s.sky(0.1)
    s.stars(130, 5)
    for k, ink in enumerate((ACCENT, WARM, COOL)):
        for column in range(s.w):
            x = column / s.w
            low = s.h * (0.42 + k * 0.09 + 0.13 * math.sin(x * 5 + k * 1.7)
                         + 0.04 * math.sin(x * 17 + k))
            high = low - s.h * (0.34 + 0.12 * math.sin(x * 9 + k * 2))
            light = 0.3 + 0.12 * math.sin(x * 40 + k)
            stops = [(0, ink, 0), (0.8, ink, light), (1, ink, 0)]
            s.rect(column, high, 1, low - high, s.fade((0, high), (0, low), stops))
    for k in range(2):
        heights = [0.8 + k * 0.09 - 0.05 * math.sin(i / 40 * 7 + k * 3)
                   - 0.022 * math.sin(i / 40 * 23 + k) for i in range(41)]
        s.land(heights, s.color(mix(PAPER, DEEP, 0.55 if k else 0.25)))


def mountains(s: Sheet) -> None:
    s.sky(0.42)
    short = min(s.w, s.h)
    x, y = s.w * 0.7, s.h * 0.3
    s.glow(x, y, short * 0.6, ACCENT, 0.55)
    s.dot(x, y, short * 0.1, s.color(mix(ACCENT, GLOW, 0.5)))
    for k in range(5):
        random = Random(20 + k).random
        heights = [0.44 + k * 0.11 + (-0.09 if i % 2 else 0.03) * (1 - k * 0.13)
                   + (random() - 0.5) * 0.07 for i in range(15)]
        back, front = mix(PAPER, ACCENT, 0.42), mix(PAPER, DEEP, 0.6)
        s.land(heights, s.color(mix(back, front, k / 4)))


def waves(s: Sheet) -> None:
    s.sky(0.12)
    for k in range(7):
        heights = [0.22 + k * 0.115 + 0.07 * math.sin(i / 60 * 4.4 + k * 0.9)
                   + 0.025 * math.sin(i / 60 * 9 + k * 2) for i in range(61)]
        ink = mix(COOL, ACCENT, k / 2) if k < 2 else mix(ACCENT, WARM, (k - 2) / 4)
        s.land(heights, s.color(ink, 0.13 + k * 0.02))


def curtain(s: Sheet) -> None:
    count = round(s.w / s.long * 22)
    width = s.w / count
    dark, light = mix(PAPER, ACCENT, 0.13), mix(PAPER, ACCENT, 0.52)
    folds = [(at / count + part / count, ink, 1) for at in range(count)
             for part, ink in ((0, dark), (0.42, light))]
    s.rect(0, 0, s.w, s.h, s.fade((0, 0), (width * count, 0), [*folds, (1, dark, 1)]))
    shadow = [(0, PAPER, 0.75), (0.3, PAPER, 0), (1, PAPER, 0.8)]
    s.rect(0, 0, s.w, s.h, s.fade((0, 0), (0, s.h), shadow))
    s.glow(s.w * 0.5, s.h * 0.45, s.long * 0.45, GLOW, 0.14)


def film(s: Sheet) -> None:
    s.rect(0, 0, s.w, s.h, s.color(mix(PAPER, ACCENT, 0.08)))
    b = s.long * 0.2
    s.painter.translate(s.w / 2, s.h / 2)
    s.painter.rotate(math.degrees(-0.35))
    hole = s.color(mix(PAPER, ACCENT, 0.22))
    for k in range(-3, 4):
        y = k * b * 1.4 - b / 2
        s.rect(-s.long, y, 2 * s.long, b, s.color(mix(PAPER, DEEP, 0.45)))
        for i in range(-24, 24):
            x = i * b * 0.23 + k * 17
            s.rect(x, y + b * 0.05, b * 0.11, b * 0.08, hole)
            s.rect(x, y + b * 0.87, b * 0.11, b * 0.08, hole)
        for i in range(-6, 7):
            x = i * b * 1.12 + k * b * 0.3
            stops = [(0, mix(PAPER, ACCENT, 0.5), 1), (1, mix(PAPER, WARM, 0.14), 1)]
            brush = s.fade((x, y), (x + b, y + b), stops)
            s.rect(x, y + b * 0.19, b * 1.02, b * 0.62, brush)


def dots(s: Sheet) -> None:
    step = s.long / 44
    for row in range(math.ceil(s.h / step)):
        for column in range(math.ceil(s.w / step)):
            x, y = (column + 0.5) * step, (row + 0.5) * step
            far = math.hypot(x - s.w * 0.8, y - s.h * 0.1) / s.long
            color = s.color(ACCENT, max(0.13, 0.85 - far * 1.15))
            s.dot(x, y, step * max(0.07, 0.27 - far * 0.28), color)


DRAWINGS: dict[str, Callable[[Sheet], None]] = {
    "galaxy": galaxy, "stars": stars, "aurora": aurora, "mountains": mountains,
    "waves": waves, "curtain": curtain, "film": film, "dots": dots,
}


def make(job: tuple[str, str]) -> tuple[str, list[str]]:
    """Write the masks of one drawing and tell which inks it needs."""
    name, shape = job
    width, height = SIZES[shape]
    shares: dict[str, memoryview] = {}
    for inks in (INKS[:3], INKS[3:]):
        sheet = Sheet(SIZES[shape], inks)
        DRAWINGS[name](sheet)
        sheet.painter.end()
        pixels = memoryview(sheet.image.constBits()).cast("H").tolist()
        for channel, ink in enumerate(inks):
            shares[ink] = pixels[channel::4]
    # From the top mask down: a mask only covers what those above it leave free.
    left = [65535] * (width * height)
    used = []
    for ink in reversed(INKS):
        share = shares[ink]
        if max(share) < 800:
            continue
        mask = bytes(
            min(255, (255 * part + (free >> 1)) // free) if free > 0 else 0
            for part, free in zip(share, left, strict=True)
        )
        left = [free - part for part, free in zip(share, left, strict=True)]
        image = QImage(mask, width, height, width, QImage.Format.Format_Indexed8)
        image.setColorTable([qRgba(255, 255, 255, alpha) for alpha in range(256)])
        path = FOLDER / f"{name}-{ink}-{shape}.png"
        image.convertToFormat(QImage.Format.Format_ARGB32).save(str(path), quality=0)
        used.append(ink)
    return name, used[::-1]


def main() -> None:
    for old in FOLDER.glob("*.png"):
        old.unlink()
    with Pool(os.cpu_count()) as pool:
        made = pool.map(make, [(n, s) for n in DRAWINGS for s in SIZES], chunksize=1)
    options = json.loads((FOLDER / "appearance.json").read_text(encoding="utf-8"))
    listed = {item["id"]: item["inks"] for item in options["backgrounds"]}
    for name, inks in made:
        if inks != listed.get(name):
            raise SystemExit(f"appearance.json: {name} needs {inks}")


if __name__ == "__main__":
    main()
