#!/usr/bin/env python3
"""Point packaging/arch at a published release tag.

Downloads the GitHub tag archive for ``v<version>``, writes its SHA-256 into
PKGBUILD and .SRCINFO, and resets ``pkgrel`` to 1. With ``--out DIR`` the
updated PKGBUILD and .SRCINFO are written there (for release assets) and the
files in the repository are left untouched.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.verify_arch_pkgbuild import (  # noqa: E402
    PKGBUILD,
    SRCINFO,
    assert_srcinfo_matches,
    download_sha256,
    parse_pkgbuild,
)

_VERSION = re.compile(r"^\d+\.\d+\.\d+$")


def rewrite(pkgbuild: str, srcinfo: str, old: str, new: str, digest: str):
    """Return PKGBUILD and .SRCINFO text moved from ``old`` to ``new``."""
    pkgbuild = re.sub(r"^pkgver=.*$", f"pkgver={new}", pkgbuild, flags=re.M)
    pkgbuild = re.sub(r"^pkgrel=.*$", "pkgrel=1", pkgbuild, flags=re.M)
    pkgbuild = re.sub(
        r"^sha256sums=.*$", f"sha256sums=('{digest}')", pkgbuild, flags=re.M
    )
    srcinfo = re.sub(r"^\tpkgver = .*$", f"\tpkgver = {new}", srcinfo, flags=re.M)
    srcinfo = re.sub(r"^\tpkgrel = .*$", "\tpkgrel = 1", srcinfo, flags=re.M)
    srcinfo = re.sub(
        r"^\tsha256sums = .*$", f"\tsha256sums = {digest}", srcinfo, flags=re.M
    )
    srcinfo = re.sub(
        r"^\tsource = .*$",
        lambda match: match.group(0).replace(old, new),
        srcinfo,
        flags=re.M,
    )
    return pkgbuild, srcinfo



def write_checked(out: Path, pkgbuild: str, srcinfo: str) -> None:
    """Check the new files in a scratch folder, then replace the old ones.

    A failed check leaves ``out`` untouched.
    """
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        staged = Path(scratch)
        (staged / "PKGBUILD").write_text(pkgbuild, encoding="utf-8")
        (staged / ".SRCINFO").write_text(srcinfo, encoding="utf-8")
        assert_srcinfo_matches(parse_pkgbuild(staged / "PKGBUILD"), staged / ".SRCINFO")
        os.replace(staged / "PKGBUILD", out / "PKGBUILD")
        os.replace(staged / ".SRCINFO", out / ".SRCINFO")

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="örnek: 1.4.0 (v öneki olmadan)")
    parser.add_argument("--out", type=Path, help="dosyaları bu klasöre yaz")
    args = parser.parse_args(argv)
    version = args.version.removeprefix("v")
    if not _VERSION.match(version):
        raise SystemExit(f"Geçersiz sürüm: {args.version}")

    current = parse_pkgbuild()
    url = f"{current['url']}/archive/refs/tags/v{version}.tar.gz"
    digest = download_sha256(url)
    pkgbuild, srcinfo = rewrite(
        PKGBUILD.read_text(encoding="utf-8"),
        SRCINFO.read_text(encoding="utf-8"),
        current["pkgver"],
        version,
        digest,
    )

    out = args.out.resolve() if args.out else PKGBUILD.parent
    write_checked(out, pkgbuild, srcinfo)
    print(f"PKGBUILD → v{version} sha256={digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
