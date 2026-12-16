"""Build, smoke-test and wrap the macOS app bundle into a drag-and-drop DMG.

The bundle is ad-hoc signed only. Without an Apple Developer ID and
notarization, macOS asks the user to confirm the first launch
(System Settings → Privacy & Security → Open Anyway).
"""

import argparse
import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = PROJECT_ROOT / "dist/macos"
WORK = PROJECT_ROOT / "build/macos"
SPEC = PROJECT_ROOT / "packaging/izlek.spec"
ICON_SOURCE = PROJECT_ROOT / "src/izlek/resources/icons/izlek.svg"
APP_NAME = "Izlek.app"
ARCHITECTURES = {"arm64": "arm64", "x86_64": "x86_64"}


def project_version() -> str:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as source:
        return tomllib.load(source)["project"]["version"]


def run(command: list[str], **kwargs) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, cwd=PROJECT_ROOT, check=True, timeout=900, **kwargs)


def dmg_name(version: str, machine: str) -> str:
    return f"Izlek-{version}-macos-{ARCHITECTURES[machine]}.dmg"


def render_icon(destination: Path) -> Path:
    """Render the SVG logo into every size an .icns needs, then pack it."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    _app = QGuiApplication.instance() or QGuiApplication([])
    renderer = QSvgRenderer(str(ICON_SOURCE))
    if not renderer.isValid():
        raise RuntimeError("İzlek SVG simgesi okunamadı.")
    iconset = destination.with_suffix(".iconset")
    shutil.rmtree(iconset, ignore_errors=True)
    iconset.mkdir(parents=True)
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            pixels = size * scale
            image = QImage(pixels, pixels, QImage.Format.Format_ARGB32)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            renderer.render(painter)
            painter.end()
            suffix = "@2x" if scale == 2 else ""
            image.save(str(iconset / f"icon_{size}x{size}{suffix}.png"))
    run(["iconutil", "-c", "icns", str(iconset), "-o", str(destination)])
    return destination


def validate_bundle(app: Path) -> Path:
    executable = app / "Contents/MacOS/izlek"
    required = [executable, app / "Contents/Info.plist"]
    missing = [str(path.relative_to(app)) for path in required if not path.exists()]
    if missing:
        raise RuntimeError("Eksik macOS paket dosyaları: " + ", ".join(missing))
    for name in ("Main.qml", "izlek.svg", "env.py"):
        if not any(app.rglob(name)):
            raise RuntimeError(f"macOS paketinde {name} bulunamadı.")
    if not any(app.rglob("libqcocoa.dylib")):
        raise RuntimeError("macOS Qt platform eklentisi libqcocoa.dylib bulunamadı.")
    if any(app.rglob("QtWebEngineCore*")):
        raise RuntimeError("Kullanılmayan QtWebEngine pakete girdi.")
    return executable


def smoke(executable: Path, user_root: Path) -> None:
    """Launch the bundled QML once with isolated user folders."""
    environment = os.environ | {
        "QT_QPA_PLATFORM": "offscreen",
        "QT_QUICK_BACKEND": "software",
        "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring",
        "XDG_CONFIG_HOME": str(user_root / "config"),
        "XDG_DATA_HOME": str(user_root / "data"),
        "XDG_CACHE_HOME": str(user_root / "cache"),
        "XDG_STATE_HOME": str(user_root / "state"),
    }
    run([str(executable), "--package-smoke-test"], env=environment)
    for name in ("data/izlek/izlek.sqlite3", "config/izlek/window.ini"):
        if not (user_root / name).is_file():
            raise RuntimeError("macOS açılış kontrolü dosya üretmedi: " + name)


def make_dmg(app: Path, destination: Path) -> Path:
    """Classic drag-to-Applications disk image, compressed for download."""
    with TemporaryDirectory(prefix="izlek-dmg-") as temporary:
        staging = Path(temporary) / "İzlek"
        staging.mkdir()
        run(["ditto", str(app), str(staging / APP_NAME)])
        (staging / "Applications").symlink_to("/Applications")
        destination.unlink(missing_ok=True)
        run(
            [
                "hdiutil", "create", "-volname", "İzlek", "-srcfolder",
                str(staging), "-fs", "HFS+", "-format", "UDZO",
                "-imagekey", "zlib-level=9", "-ov", str(destination),
            ]
        )
    run(["hdiutil", "verify", str(destination)])
    return destination


def build() -> Path:
    machine = platform.machine()
    if machine not in ARCHITECTURES:
        raise RuntimeError(f"Desteklenmeyen mimari: {machine}")
    WORK.mkdir(parents=True, exist_ok=True)
    icon = render_icon(WORK / "izlek.icns")
    run(
        [
            sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
            "--distpath", str(OUTPUT), "--workpath", str(WORK / "pyinstaller"),
            str(SPEC),
        ],
        env=os.environ | {"IZLEK_MACOS_ICON": str(icon)},
    )
    app = OUTPUT / APP_NAME
    executable = validate_bundle(app)
    # Ad-hoc signature: required for Apple Silicon to run the binaries at all.
    run(["codesign", "--force", "--deep", "--sign", "-", str(app)])
    run(["codesign", "--verify", "--deep", "--strict", str(app)])
    with TemporaryDirectory(prefix="izlek-macos-smoke-") as temporary:
        smoke(executable, Path(temporary))
    dmg = make_dmg(app, OUTPUT / dmg_name(project_version(), machine))
    digest = hashlib.sha256(dmg.read_bytes()).hexdigest()
    dmg.with_name(dmg.name + ".sha256").write_text(
        f"{digest}  {dmg.name}\n", encoding="utf-8"
    )
    return dmg


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    if sys.platform != "darwin":
        parser.error("macOS DMG yalnız macOS üzerinde üretilebilir.")
    dmg = build()
    print("macOS disk görüntüsü hazır:", dmg, f"({dmg.stat().st_size // 2**20} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
