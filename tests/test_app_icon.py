"""İzlek's logo reaches the window, the Windows taskbar and izlek.exe."""

import runpy
import struct
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

from scripts import render_app_icons

import izlek.app as app_module

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ICONS = PROJECT_ROOT / "src/izlek/resources/icons"


def _ico_sizes(data: bytes) -> list[int]:
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind) == (0, 1)
    sizes = []
    for index in range(count):
        width = struct.unpack_from("<B", data, 6 + 16 * index)[0]
        sizes.append(width or 256)
    return sorted(sizes)


def test_committed_icons_cover_taskbar_sizes():
    ico = (ICONS / "izlek.ico").read_bytes()
    assert _ico_sizes(ico) == list(render_app_icons.SIZES)
    for size in render_app_icons.SIZES:
        png = (ICONS / f"app/izlek-{size}.png").read_bytes()
        assert png.startswith(b"\x89PNG")
        width, height = struct.unpack(">II", png[16:24])
        assert (width, height) == (size, size)


def test_window_icon_uses_png_sizes_without_svg_plugin(monkeypatch):
    from PySide6.QtGui import QGuiApplication

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    _application = QGuiApplication.instance() or QGuiApplication([])
    icon = app_module.app_icon()
    assert not icon.isNull()
    sizes = {(size.width(), size.height()) for size in icon.availableSizes()}
    assert {(16, 16), (32, 32), (48, 48), (256, 256)} <= sizes


def test_windows_taskbar_identity_is_set_before_the_window(monkeypatch):
    calls = []
    shell32 = SimpleNamespace(SetCurrentProcessExplicitAppUserModelID=calls.append)
    fake_ctypes = ModuleType("ctypes")
    fake_ctypes.windll = SimpleNamespace(shell32=shell32)
    monkeypatch.setitem(sys.modules, "ctypes", fake_ctypes)
    monkeypatch.setattr(app_module, "sys", SimpleNamespace(platform="win32"))
    app_module._set_windows_app_user_model_id()
    assert calls == [app_module.WINDOWS_APP_USER_MODEL_ID]

    calls.clear()
    monkeypatch.setattr(app_module, "sys", SimpleNamespace(platform="linux"))
    app_module._set_windows_app_user_model_id()
    assert calls == []


def test_windows_exe_and_installer_use_the_logo(monkeypatch):
    hooks = ModuleType("PyInstaller.utils.hooks")
    hooks.collect_submodules = lambda name: []
    hooks.copy_metadata = lambda name: []
    monkeypatch.setitem(sys.modules, "PyInstaller.utils.hooks", hooks)
    monkeypatch.setattr(sys, "platform", "win32")
    captured = {}

    def exe(*_args, **kwargs):
        captured.update(kwargs)

    spec = PROJECT_ROOT / "packaging/izlek.spec"
    runpy.run_path(str(spec), init_globals={
        "SPECPATH": str(spec.parent),
        "Analysis": lambda *a, **k: SimpleNamespace(
            pure=[], scripts=[], binaries=[], datas=[]
        ),
        "PYZ": lambda *args, **kwargs: None,
        "EXE": exe,
        "COLLECT": lambda *args, **kwargs: None,
        "BUNDLE": lambda *args, **kwargs: None,
    })
    assert Path(captured["icon"]) == ICONS / "izlek.ico"
    installer = (PROJECT_ROOT / "packaging/windows/izlek.iss").read_text("utf-8")
    assert "SetupIconFile=..\\..\\src\\izlek\\resources\\icons\\izlek.ico" in installer
    assert f'AppUserModelID: "{app_module.WINDOWS_APP_USER_MODEL_ID}"' in installer
