#!/usr/bin/env python3
"""Regenerate python3-deps.json for the Flatpak build.

PySide6 is provided by io.qt.PySide.BaseApp, so it is left out. Every other
runtime dependency in pyproject.toml is resolved to binary wheels for the
Python version of the KDE runtime, for x86_64 and aarch64, and written as
flatpak-builder ``file`` sources with their PyPI URL and SHA-256.

Usage:  python3 packaging/flatpak/generate_python_deps.py [--python 3.13]
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).with_name("python3-deps.json")
PROVIDED_BY_BASEAPP = {"pyside6", "shiboken6"}
# setuptools builds İzlek itself inside the sandbox (no network there).
BUILD_ONLY = ["setuptools>=69"]
ARCHES = {
    arch: [f"manylinux_2_28_{arch}", f"manylinux_2_17_{arch}", f"manylinux2014_{arch}"]
    for arch in ("x86_64", "aarch64")
}


def requirements() -> list[str]:
    with (ROOT / "pyproject.toml").open("rb") as source:
        deps = tomllib.load(source)["project"]["dependencies"]
    keep = [
        dep for dep in deps
        if re.split(r"[<>=!~ \[;]", dep, maxsplit=1)[0].lower()
        not in PROVIDED_BY_BASEAPP
    ]
    return keep + BUILD_ONLY


def download(reqs: list[str], arch: str, python: str, dest: Path) -> list[Path]:
    platforms = [arg for tag in ARCHES[arch] for arg in ("--platform", tag)]
    abi = "cp" + python.replace(".", "")
    subprocess.run(
        [
            sys.executable, "-m", "pip", "download", "--quiet",
            "--only-binary=:all:", "--python-version", python,
            "--implementation", "cp", "--abi", abi, "--abi", "abi3", "--abi", "none",
            *platforms, "--dest", str(dest), *reqs,
        ],
        check=True,
    )
    return sorted(dest.glob("*.whl"))


def pypi_url(wheel: str) -> tuple[str, str]:
    name, version = wheel.split("-")[:2]
    with urllib.request.urlopen(  # noqa: S310
        f"https://pypi.org/pypi/{name}/{version}/json", timeout=60
    ) as response:
        files = json.load(response)["urls"]
    for item in files:
        if item["filename"] == wheel:
            return item["url"], item["digests"]["sha256"]
    raise SystemExit(f"{wheel} PyPI'de bulunamadı")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--python", default="3.13", help="KDE runtime'ın Python sürümü"
    )
    args = parser.parse_args(argv)
    reqs = requirements()

    by_arch: dict[str, set[str]] = {}
    with tempfile.TemporaryDirectory() as tmp:
        for arch in ARCHES:
            dest = Path(tmp) / arch
            dest.mkdir()
            wheels = download(reqs, arch, args.python, dest)
            by_arch[arch] = {wheel.name for wheel in wheels}

    names: set[str] = set()
    sources = []
    for wheel in sorted(set().union(*by_arch.values())):
        arches = [arch for arch, wheels in by_arch.items() if wheel in wheels]
        url, digest = pypi_url(wheel)
        source = {"type": "file", "url": url, "sha256": digest}
        if len(arches) != len(ARCHES):
            source["only-arches"] = arches
        sources.append(source)
        names.add(wheel.split("-")[0].replace("_", "-").lower())

    module = {
        "name": "python3-deps",
        "buildsystem": "simple",
        "build-commands": [
            "pip3 install --verbose --no-index --find-links=\"file://${PWD}\" "
            "--prefix=${FLATPAK_DEST} --no-build-isolation "
            + " ".join(sorted(names))
        ],
        "sources": sources,
    }
    OUTPUT.write_text(json.dumps(module, indent=2) + "\n", encoding="utf-8")
    print(f"{OUTPUT.relative_to(ROOT)}: {len(sources)} wheel dosyası")
    return 0


if __name__ == "__main__":
    sys.exit(main())
