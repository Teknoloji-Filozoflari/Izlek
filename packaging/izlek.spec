"""PyInstaller one-folder specification for Linux, Windows and macOS."""

import os
import re
import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata


PROJECT_ROOT = Path(SPECPATH).resolve().parent
SOURCE_ROOT = PROJECT_ROOT / "src"
PACKAGE_ROOT = SOURCE_ROOT / "izlek"
VERSION = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text("utf-8"))[
    "project"
]["version"]

# İzlek only uses QtCore, QtGui, QtWidgets, QtQml, QtSvg and QtQuick (Controls,
# Layouts, Dialogs, Templates). The full PySide6 wheel also ships the
# "Addons" (WebEngine, Multimedia/FFmpeg, 3D, PDF, Charts ...) and the QML
# hook would bundle them, roughly doubling every installer. Keep them out.
UNUSED_QT_MODULES = (
    "WebEngine", "WebChannel", "WebSockets", "WebView", "3D", "Quick3D",
    "Multimedia", "SpatialAudio", "Pdf", "Charts", "DataVisualization", "Graphs",
    "Scxml", "StateMachine", "RemoteObjects", "Sensors", "Positioning",
    "Location", "Bluetooth", "Nfc", "SerialPort", "SerialBus", "TextToSpeech",
    "VirtualKeyboard", "Designer", "Help", "UiTools", "HttpServer", "Lottie",
    "QuickTest", "Test",
)
_unused = "|".join(UNUSED_QT_MODULES)
UNUSED_PATTERNS = (
    re.compile(rf"(?:^|[/\\]|lib)Qt6?(?:{_unused})", re.IGNORECASE),
    re.compile(
        r"qml[/\\]QtQuick[/\\](?:Pdf|Scene2D|Scene3D|VirtualKeyboard)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|[/\\])(?:lib)?(?:avcodec|avformat|avutil|swresample|swscale)",
        re.IGNORECASE,
    ),
    re.compile(r"qtwebengine", re.IGNORECASE),
)


UNUSED_PYSIDE_MODULES = [
    "PySide6." + name
    for name in (
        "Qt3DAnimation", "Qt3DCore", "Qt3DExtras", "Qt3DInput", "Qt3DLogic",
        "Qt3DRender", "QtBluetooth", "QtCharts", "QtDataVisualization",
        "QtDesigner", "QtGraphs", "QtGraphsWidgets", "QtHelp", "QtHttpServer",
        "QtLocation", "QtMultimedia", "QtMultimediaWidgets", "QtNfc", "QtPdf",
        "QtPdfWidgets", "QtPositioning", "QtQuick3D", "QtQuickTest",
        "QtRemoteObjects", "QtScxml", "QtSensors", "QtSerialBus", "QtSerialPort",
        "QtSpatialAudio", "QtStateMachine", "QtTest", "QtTextToSpeech",
        "QtUiTools", "QtWebChannel", "QtWebEngineCore", "QtWebEngineQuick",
        "QtWebEngineWidgets", "QtWebSockets", "QtWebView",
    )
]


def is_unused_qt(destination: str) -> bool:
    return any(pattern.search(destination) for pattern in UNUSED_PATTERNS)


datas = copy_metadata("izlek")
datas += [
    (str(PACKAGE_ROOT / "ui/qml"), "izlek/ui/qml"),
    (str(PACKAGE_ROOT / "resources"), "izlek/resources"),
    (str(PACKAGE_ROOT / "i18n/locales"), "izlek/i18n/locales"),
]
for migration in (PACKAGE_ROOT / "db/migrations").rglob("*.py"):
    destination = migration.parent.relative_to(SOURCE_ROOT)
    datas.append((str(migration), str(destination)))

hiddenimports = collect_submodules("keyring.backends")
hiddenimports += collect_submodules("sqlalchemy.dialects.sqlite")
hiddenimports += ["PySide6.QtSvg", "izlek.app"]

analysis = Analysis(
    [str(PACKAGE_ROOT / "__main__.py")],
    pathex=[str(SOURCE_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=UNUSED_PYSIDE_MODULES,
    noarchive=False,
    optimize=0,
)
analysis.binaries = [item for item in analysis.binaries if not is_unused_qt(item[0])]
analysis.datas = [item for item in analysis.datas if not is_unused_qt(item[0])]
pyz = PYZ(analysis.pure)

executable = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="izlek",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    # Without an icon Windows shows PyInstaller's default on izlek.exe, its
    # shortcuts and the taskbar. scripts/render_app_icons.py makes this file.
    icon=(
        str(PACKAGE_ROOT / "resources/icons/izlek.ico")
        if sys.platform == "win32"
        else None
    ),
)

bundle = COLLECT(
    executable,
    analysis.binaries,
    analysis.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="izlek",
)

if sys.platform == "darwin":
    # scripts/build_macos.py renders the SVG logo into an .icns first.
    app = BUNDLE(
        bundle,
        name="Izlek.app",
        icon=os.environ.get("IZLEK_MACOS_ICON") or None,
        bundle_identifier="io.github.teknolojifilozoflari.izlek",
        version=VERSION,
        info_plist={
            "CFBundleName": "İzlek",
            "CFBundleDisplayName": "İzlek",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSApplicationCategoryType": "public.app-category.entertainment",
            "LSMinimumSystemVersion": "12.0",
            "NSHighResolutionCapable": True,
            "NSHumanReadableCopyright": "GPL-3.0-or-later",
        },
    )
