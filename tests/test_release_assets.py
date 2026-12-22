"""Release asset naming, bundle trimming and macOS packaging checks."""

import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from scripts import build_macos, prepare_release

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _run_spec(monkeypatch, binaries, datas, platform="linux"):
    hooks = ModuleType("PyInstaller.utils.hooks")
    hooks.collect_submodules = lambda name: []
    hooks.copy_metadata = lambda name: []
    monkeypatch.setitem(sys.modules, "PyInstaller.utils.hooks", hooks)
    monkeypatch.setattr(sys, "platform", platform)
    captured = {}

    def analysis(scripts, **kwargs):
        captured["analysis"] = SimpleNamespace(
            pure=[], scripts=[], binaries=list(binaries), datas=list(datas)
        )
        captured["excludes"] = kwargs["excludes"]
        return captured["analysis"]

    spec = PROJECT_ROOT / "packaging/izlek.spec"
    runpy.run_path(str(spec), init_globals={
        "SPECPATH": str(spec.parent), "Analysis": analysis,
        "PYZ": lambda *args, **kwargs: None,
        "EXE": lambda *args, **kwargs: None,
        "COLLECT": lambda *args, **kwargs: "collected",
        "BUNDLE": lambda *args, **kwargs: captured.setdefault("bundle", kwargs),
    })
    return captured


def test_spec_drops_unused_qt_addons_but_keeps_quick_stack(monkeypatch):
    unused = [
        ("PySide6/Qt/lib/libQt6WebEngineCore.so.6", "", "BINARY"),
        ("PySide6/Qt6WebEngineCore.dll", "", "BINARY"),
        ("PySide6/Qt/lib/QtWebEngineCore.framework/QtWebEngineCore", "", "BINARY"),
        ("PySide6/Qt/lib/libQt63DCore.so.6", "", "BINARY"),
        ("PySide6/Qt/lib/libavcodec.so.61", "", "BINARY"),
        ("PySide6/Qt/qml/QtMultimedia/libquickmultimediaplugin.so", "", "BINARY"),
        ("PySide6/Qt/qml/QtQuick/Pdf/qmldir", "", "DATA"),
        ("PySide6/Qt/resources/qtwebengine_resources.pak", "", "DATA"),
    ]
    needed = [
        ("PySide6/Qt/lib/libQt6Core.so.6", "", "BINARY"),
        ("PySide6/Qt/lib/libQt6Quick.so.6", "", "BINARY"),
        ("PySide6/Qt/lib/libQt6QuickControls2.so.6", "", "BINARY"),
        ("PySide6/Qt/lib/libQt6QuickDialogs2.so.6", "", "BINARY"),
        ("PySide6/Qt/lib/libQt6Svg.so.6", "", "BINARY"),
        ("PySide6/Qt/plugins/platforms/libqoffscreen.so", "", "BINARY"),
        ("PySide6/Qt/qml/QtQuick/Controls/Basic/Button.qml", "", "DATA"),
        ("PySide6/Qt/qml/QtQuick/Dialogs/qmldir", "", "DATA"),
        ("izlek/ui/qml/Main.qml", "", "DATA"),
    ]
    captured = _run_spec(monkeypatch, unused + needed, [])
    assert captured["analysis"].binaries == needed
    assert "PySide6.QtWebEngineCore" in captured["excludes"]
    assert "bundle" not in captured


def test_spec_builds_macos_app_bundle(monkeypatch):
    monkeypatch.setenv("IZLEK_MACOS_ICON", "/tmp/izlek.icns")
    captured = _run_spec(monkeypatch, [], [], platform="darwin")
    bundle = captured["bundle"]
    assert bundle["name"] == "Izlek.app"
    assert bundle["icon"] == "/tmp/izlek.icns"
    assert bundle["info_plist"]["CFBundleDisplayName"] == "İzlek"


def test_macos_dmg_names_match_release_patterns():
    for machine in ("arm64", "x86_64"):
        name = build_macos.dmg_name("9.9.9", machine)
        assert any(
            Path(name).match(item.pattern.format(version="9.9.9"))
            for item in prepare_release.DOWNLOADS
        )


def test_stable_names_are_unique_and_version_free():
    names = [item.stable_name for item in prepare_release.DOWNLOADS]
    assert len(names) == len(set(names))
    version = prepare_release.project_version()
    assert not any(version in name for name in names)


def _fake_builds(folder: Path, version: str) -> None:
    for item in prepare_release.DOWNLOADS:
        name = item.pattern.format(version=version).replace("*", "fc43")
        (folder / name).write_bytes(name.encode())


def test_prepare_release_renames_sums_and_writes_notes(tmp_path):
    version = prepare_release.project_version()
    tag = f"v{version}"
    if not (PROJECT_ROOT / f"docs/release-notes/{tag}.md").is_file():
        pytest.skip("sürüm notu yok")
    if shutil.which("git") is None or not (PROJECT_ROOT / ".git").exists():
        pytest.skip("kaynak arşivi için git deposu gerekir")
    built = tmp_path / "built"
    built.mkdir()
    _fake_builds(built, version)
    out = prepare_release.prepare(tag, built, tmp_path / "out", ref="HEAD")

    uploaded = sorted(path.name for path in (out / "upload").iterdir())
    for item in prepare_release.DOWNLOADS:
        assert item.stable_name in uploaded
    assert f"Izlek-{version}-source.tar.gz" in uploaded
    sums = (out / "upload/SHA256SUMS").read_text(encoding="utf-8")
    assert "Izlek-Windows-x64-Setup.exe" in sums
    check = subprocess.run(
        ["sha256sum", "--check", "SHA256SUMS"], cwd=out / "upload",
        capture_output=True, text=True,
    )
    assert check.returncode == 0, check.stdout + check.stderr
    notes = (out / "RELEASE_NOTES.md").read_text(encoding="utf-8")
    assert notes.startswith("## İndir")
    assert f"/releases/download/{tag}/Izlek-macOS-AppleSilicon.dmg" in notes


def test_android_is_offered_only_when_it_was_signed_for_this_version(tmp_path):
    assert prepare_release.downloads(tmp_path, "2.0.0") == prepare_release.DOWNLOADS
    apk = tmp_path / "izlek-2.0.0-android.apk"
    apk.write_bytes(b"apk")
    offered = prepare_release.downloads(tmp_path, "2.0.0")
    assert offered[0].stable_name == "Izlek-Android.apk"
    with pytest.raises(SystemExit, match="uyuşmuyor"):
        prepare_release.downloads(tmp_path, "2.0.1")


def test_android_version_is_written_the_same_everywhere():
    app = json.loads((PROJECT_ROOT / "mobile/app.json").read_text("utf-8"))["expo"]
    package = json.loads((PROJECT_ROOT / "mobile/package.json").read_text("utf-8"))
    assert app["version"] == package["version"]
    major, minor, patch = map(int, app["version"].split("."))
    # Android compares this number; it has to grow with every release.
    code = major * 10_000 + minor * 100 + patch
    assert app["android"]["versionCode"] == code
    assert app["android"]["allowBackup"] is False


def test_prepare_release_rejects_checksum_mismatch(tmp_path):
    version = prepare_release.project_version()
    built = tmp_path / "built"
    built.mkdir()
    _fake_builds(built, version)
    exe = f"Izlek-{version}-windows-x64-setup.exe"
    (built / f"{exe}.sha256").write_text(f"{'0' * 64}  {exe}\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="SHA-256"):
        prepare_release.find_built(built, exe)


def test_prepare_release_rejects_wrong_tag(tmp_path):
    with pytest.raises(SystemExit, match="uyuşmuyor"):
        prepare_release.prepare("v0.0.0", tmp_path, tmp_path / "out")
