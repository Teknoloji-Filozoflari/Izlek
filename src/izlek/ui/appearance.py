"""The colours, corners and backgrounds a user can choose.

The options are in ``resources/appearance/appearance.json``. The phone computes
the same colours in ``mobile/src/ui/appearance.ts``; both are checked against
``sync-spec/appearance.json``.
"""

import json
import math
import re
from functools import cache
from pathlib import Path
from typing import Any

FOLDER = Path(__file__).resolve().parents[1] / "resources/appearance"
PHOTO = "photo"
NEUTRAL_TEXT = ("text", "textSoft", "textMuted")
ACCENT_KEYS = ("accent", "accentText", "accentSurface")
READABLE = 4.5
RANGES = {"dim": (0, 90), "blur": (0, 30), "clear": (0, 50)}
_HEX = re.compile(r"#[0-9a-fA-F]{6}")

Look = dict[str, Any]
Rgb = tuple[float, float, float]


@cache
def options() -> dict[str, Any]:
    return json.loads((FOLDER / "appearance.json").read_text(encoding="utf-8"))


def clean(look: object) -> Look:
    """A complete look; whatever is unknown or out of range becomes the default."""
    data = options()
    known = {
        "accent": {item["id"] for item in data["accents"]},
        "tone": {item["id"] for item in data["tones"]},
        "background": {"none", PHOTO, *(item["id"] for item in data["backgrounds"])},
        "corners": set(data["corners"]),
        "line": set(data["lines"]),
    }
    result = dict(data["defaults"])
    for key, value in (look if isinstance(look, dict) else {}).items():
        if key in RANGES:
            if isinstance(value, int | float) and not isinstance(value, bool):
                low, high = RANGES[key]
                if math.isfinite(value):
                    result[key] = min(high, max(low, _round(value)))
        elif key in known and isinstance(value, str):
            if value in known[key]:
                result[key] = value
            elif key == "accent" and _HEX.fullmatch(value):
                result[key] = value.lower()
    return result


def _round(value: float) -> int:
    return math.floor(value + 0.5)


def _rgb(color: str) -> Rgb:
    red, green, blue = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    return red, green, blue


def _hex(rgb: Rgb) -> str:
    return "#" + "".join(f"{_round(255 * min(1, max(0, part))):02x}" for part in rgb)


def _linear(part: float) -> float:
    return part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4


def _gamma(part: float) -> float:
    if part <= 0.0031308:
        return 12.92 * part
    return 1.055 * part ** (1 / 2.4) - 0.055


def _oklch(color: str) -> tuple[float, float, float]:
    r, g, b = map(_linear, _rgb(color))
    long = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    middle = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    short = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    light = 0.2104542553 * long + 0.793617785 * middle - 0.0040720468 * short
    a = 1.9779984951 * long - 2.428592205 * middle + 0.4505937099 * short
    b = 0.0259040371 * long + 0.7827717662 * middle - 0.808675766 * short
    return light, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def _unclipped(light: float, chroma: float, hue: float) -> Rgb:
    a = chroma * math.cos(math.radians(hue))
    b = chroma * math.sin(math.radians(hue))
    long = (light + 0.3963377774 * a + 0.2158037573 * b) ** 3
    middle = (light - 0.1055613458 * a - 0.0638541728 * b) ** 3
    short = (light - 0.0894841775 * a - 1.291485548 * b) ** 3
    return (
        4.0767416621 * long - 3.3077115913 * middle + 0.2309699292 * short,
        -1.2684380046 * long + 2.6097574011 * middle - 0.3413193965 * short,
        -0.0041960863 * long - 0.7034186147 * middle + 1.707614701 * short,
    )


def _color(light: float, chroma: float, hue: float) -> str:
    """The nearest colour a screen can show, by giving up chroma only."""
    light = min(1.0, max(0.0, light))
    rgb = _unclipped(light, chroma, hue)
    while chroma > 0.002 and any(part < -0.001 or part > 1.001 for part in rgb):
        chroma -= 0.004
        rgb = _unclipped(light, chroma, hue)
    red, green, blue = (_gamma(min(1.0, max(0.0, part))) for part in rgb)
    return _hex((red, green, blue))


def _mix(first: str, second: str, share: float) -> str:
    red, green, blue = (
        a + (b - a) * share for a, b in zip(_rgb(first), _rgb(second), strict=True)
    )
    return _hex((red, green, blue))


def _shift(color: str, degrees: float) -> str:
    light, chroma, hue = _oklch(color)
    return _color(light, chroma, hue + degrees)


def contrast(first: str, second: str) -> float:
    def luminance(color: str) -> float:
        r, g, b = map(_linear, _rgb(color))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    a, b = luminance(first), luminance(second)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def palette(look: Look, mode: str, app: str = "desktop") -> dict[str, str]:
    """Every colour a look changes. The default look returns the app's own colours."""
    data = options()
    base: dict[str, str] = data["base"][app][mode]
    dark = mode == "dark"
    colors = dict(base)
    tone = next(item for item in data["tones"] if item["id"] == look["tone"])
    if "hue" in tone:
        for key, value in base.items():
            if key in ACCENT_KEYS:
                continue
            light, chroma, _hue = _oklch(value)
            if key not in NEUTRAL_TEXT:
                light += tone["light"] if dark else 0
                chroma = chroma if dark else max(chroma, 0.012)
            colors[key] = _color(light, chroma * tone["chroma"], tone["hue"])
    accent = next((a for a in data["accents"] if a["id"] == look["accent"]), None)
    if accent is None or "hue" in accent:
        colors["accent"] = _readable(
            look["accent"] if accent is None
            else _color(accent[mode], accent["chroma"], accent["hue"]),
            colors, dark,
        )
        inks = ("#0c1018", "#ffffff")
        colors["accentText"] = max(inks, key=lambda i: contrast(colors["accent"], i))
    if "hue" in tone or accent is None or "hue" in accent:
        colors["accentSurface"] = _accent_surface(colors["accent"], colors, dark)
    if look["background"] != "none":
        # Quiet text also stands on the picture itself.
        colors["textMuted"] = colors["textSoft"]
        colors["textSoft"] = _mix(colors["textSoft"], colors["text"], 0.4)
    return colors


def veil(look: Look, mode: str) -> float:
    """How much of the background colour lies over the picture. Dark text needs
    more of it than light text does."""
    share = look["dim"] / 100
    return share if mode == "dark" else 0.35 + 0.65 * share


def _accent_surface(accent: str, colors: dict[str, str], dark: bool) -> str:
    return _mix(colors["surface"], accent, 0.17 if dark else 0.14)


def _readable(accent: str, colors: dict[str, str], dark: bool) -> str:
    """Accent coloured text has to be read on panels and on its own soft surface."""
    light, chroma, hue = _oklch(accent)
    while (light < 0.98 if dark else light > 0.05) and (
        contrast(accent, colors["elevated"]) < READABLE
        or contrast(accent, _accent_surface(accent, colors, dark)) < READABLE
    ):
        light += 0.01 if dark else -0.01
        accent = _color(light, chroma, hue)
    return accent


def inks(colors: dict[str, str], mode: str) -> dict[str, str]:
    """The colours of a drawn background; see ``scripts/make_backgrounds.py``."""
    dark, accent = mode == "dark", colors["accent"]
    return {
        "accent": accent,
        "warm": _shift(accent, 50),
        "cool": _shift(accent, -45),
        "deep": "#000000" if dark else _mix(accent, "#000000", 0.25),
        "text": colors["text"],
        "glow": "#ffffff" if dark else accent,
    }


def line_color(colors: dict[str, str], line: str) -> str:
    """The boldest frame also takes some of the accent."""
    if line != "bold":
        return colors["border"]
    return _mix(colors["border"], colors["accent"], 0.45)


def changed(look: Look, key: str, value: object) -> Look:
    """The look after one choice, adjusted so that the choice can be seen."""
    result = clean({**look, key: value})
    background = result["background"]
    if key == "background" and background != look["background"]:
        if look["background"] == "none" and result["clear"] == 0:
            result["clear"] = 20
        if background == PHOTO:
            result["dim"] = max(result["dim"], 45)
    return result
