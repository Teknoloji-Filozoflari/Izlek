"""Flatpak, AppStream and Nix packaging stay in step with the project."""

import json
import re
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

from izlek.app import desktop_file_name

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "io.github.Teknoloji_Filozoflari.Izlek"
METAINFO = ROOT / f"packaging/linux/{APP_ID}.metainfo.xml"
FLATPAK = ROOT / "packaging/flatpak"


def _project() -> dict:
    with (ROOT / "pyproject.toml").open("rb") as source:
        return tomllib.load(source)["project"]


def _name(requirement: str) -> str:
    return re.split(r"[<>=!~ \[;]", requirement, maxsplit=1)[0].lower()


def test_metainfo_matches_app_id_and_lists_current_release():
    root = ET.parse(METAINFO).getroot()
    assert root.get("type") == "desktop-application"
    assert root.findtext("id") == APP_ID
    assert root.findtext("launchable") == "izlek.desktop"
    assert root.findtext("project_license") == _project()["license"]
    versions = [release.get("version") for release in root.iter("release")]
    assert _project()["version"] in versions
    for image in root.iter("image"):
        relative = image.text.split("/main/", 1)[1]
        assert (ROOT / relative).is_file(), relative


def test_flatpak_manifest_uses_app_id_and_generated_deps():
    manifest = (FLATPAK / f"{APP_ID}.yml").read_text(encoding="utf-8")
    assert f"id: {APP_ID}" in manifest
    assert "base: io.qt.PySide.BaseApp" in manifest
    assert "python3-deps.json" in manifest
    assert "--share=network" in manifest
    assert "--talk-name=org.freedesktop.secrets" in manifest
    runtime = re.search(r"runtime-version: '([\d.]+)'", manifest).group(1)
    base = re.search(r"base-version: '([\d.]+)'", manifest).group(1)
    assert runtime == base


def test_flatpak_python_deps_cover_runtime_dependencies():
    module = json.loads((FLATPAK / "python3-deps.json").read_text("utf-8"))
    wheels = [source["url"].rsplit("/", 1)[1] for source in module["sources"]]
    shipped = {wheel.split("-")[0].replace("_", "-").lower() for wheel in wheels}
    for requirement in _project()["dependencies"]:
        name = _name(requirement)
        if name == "pyside6":
            assert "pyside6" not in shipped  # provided by the BaseApp
        else:
            assert name.replace("_", "-") in shipped, name
    for source in module["sources"]:
        assert source["url"].startswith("https://files.pythonhosted.org/")
        assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
        # A source without only-arches is pure Python and serves every arch.
        assert set(source.get("only-arches", [])) <= {"x86_64", "aarch64"}
    for arch in ("x86_64", "aarch64"):
        native = [
            source
            for source in module["sources"]
            if arch in source.get("only-arches", [])
        ]
        assert any("pydantic_core" in source["url"] for source in native), arch


def test_desktop_file_name_follows_flatpak_id():
    assert desktop_file_name({}) == "izlek"
    assert desktop_file_name({"FLATPAK_ID": APP_ID}) == APP_ID


def test_nix_package_installs_icons_and_metainfo():
    nix = (ROOT / "packaging/nix/package.nix").read_text(encoding="utf-8")
    assert "icons/app/izlek-*.png" in nix
    assert f"{APP_ID}.metainfo.xml" in nix


def test_privileged_flatpak_build_skips_pull_requests_from_forks():
    workflow = (ROOT / ".github/workflows/flatpak.yml").read_text(encoding="utf-8")
    assert "--privileged" in workflow
    assert (
        "github.event.pull_request.head.repo.full_name == github.repository" in workflow
    )
