"""Arch PKGBUILD must pin a real published tag archive checksum."""

import re
import tomllib
from pathlib import Path

from scripts.update_arch_pkgbuild import rewrite
from scripts.verify_arch_pkgbuild import assert_srcinfo_matches, parse_pkgbuild

ROOT = Path(__file__).resolve().parents[1]
PKGBUILD = ROOT / "packaging/arch/PKGBUILD"
SRCINFO = ROOT / "packaging/arch/.SRCINFO"
README = ROOT / "packaging/arch/README.md"


def test_pkgbuild_pins_published_tag_archive_checksum():
    pkg = parse_pkgbuild(PKGBUILD)
    released = tuple(int(part) for part in pkg["pkgver"].split("."))
    with (ROOT / "pyproject.toml").open("rb") as source:
        project = tomllib.load(source)["project"]["version"]
    # The PKGBUILD may only point at a tag that is already published.
    assert released <= tuple(int(part) for part in project.split("."))
    assert pkg["sha256"] != "skip"
    assert re.fullmatch(r"[0-9a-f]{64}", pkg["sha256"])
    assert pkg["source_url"].endswith(f"/archive/refs/tags/v{pkg['pkgver']}.tar.gz")
    assert_srcinfo_matches(pkg, SRCINFO)
    readme = README.read_text(encoding="utf-8")
    assert f"v{pkg['pkgver']}" in readme
    assert "SKIP" in readme  # documents that SKIP is not allowed
    assert "verify_arch_pkgbuild.py" in readme


def test_verify_arch_pkgbuild_offline_entrypoint():
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, "scripts/verify_arch_pkgbuild.py", "--offline"],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "PKGBUILD ok" in result.stdout


def test_update_script_moves_pkgbuild_and_srcinfo_to_new_tag():
    pkgbuild = PKGBUILD.read_text(encoding="utf-8")
    srcinfo = SRCINFO.read_text(encoding="utf-8")
    old = parse_pkgbuild(PKGBUILD)["pkgver"]
    digest = "a" * 64
    new_pkgbuild, new_srcinfo = rewrite(
        pkgbuild.replace("pkgrel=1", "pkgrel=3"), srcinfo, old, "9.8.7", digest
    )
    assert "pkgver=9.8.7" in new_pkgbuild
    assert "pkgrel=1" in new_pkgbuild
    assert f"sha256sums=('{digest}')" in new_pkgbuild
    assert "\tpkgver = 9.8.7" in new_srcinfo
    assert f"\tsha256sums = {digest}" in new_srcinfo
    assert "izlek-9.8.7.tar.gz::" in new_srcinfo
    assert "/v9.8.7.tar.gz" in new_srcinfo
    assert old not in new_srcinfo.split("source = ")[1].splitlines()[0]


def test_srcinfo_lists_every_pkgbuild_dependency():
    pkgbuild = PKGBUILD.read_text(encoding="utf-8")
    srcinfo = SRCINFO.read_text(encoding="utf-8")
    for kind in ("depends", "makedepends", "checkdepends"):
        block = re.search(rf"^{kind}=\((.*?)\)", pkgbuild, re.M | re.S).group(1)
        for name in re.findall(r"'([^']+)'", block):
            assert f"\t{kind} = {name}\n" in srcinfo, (kind, name)
