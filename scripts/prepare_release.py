"""Turn verified CI artifacts into release assets with stable, version-free names.

Stable names let the README link to
``https://github.com/Teknoloji-Filozoflari/Izlek/releases/latest/download/<name>``
so a download button always fetches the newest version with one click.
"""

import argparse
import hashlib
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "https://github.com/Teknoloji-Filozoflari/Izlek"


@dataclass(frozen=True)
class Download:
    pattern: str
    stable_name: str
    platform: str
    audience: str


DOWNLOADS = (
    Download(
        "Izlek-{version}-windows-x64-setup.exe",
        "Izlek-Windows-x64-Setup.exe",
        "Windows 10 / 11",
        "Çoğu Windows bilgisayar (64 bit)",
    ),
    Download(
        "Izlek-{version}-macos-arm64.dmg",
        "Izlek-macOS-AppleSilicon.dmg",
        "macOS 12+ · Apple Silicon",
        "M1, M2, M3, M4 işlemcili Mac'ler",
    ),
    Download(
        "Izlek-{version}-macos-x86_64.dmg",
        "Izlek-macOS-Intel.dmg",
        "macOS 12+ · Intel",
        "Intel işlemcili eski Mac'ler",
    ),
    Download(
        "Izlek-{version}-x86_64.AppImage",
        "Izlek-Linux-x86_64.AppImage",
        "Linux · AppImage",
        "Kurulumsuz, çoğu dağıtım (glibc 2.35+)",
    ),
    Download(
        "izlek_{version}_amd64.deb",
        "Izlek-Linux-amd64.deb",
        "Ubuntu / Debian / Mint",
        "apt ile kurulum",
    ),
    Download(
        "izlek-{version}-1.*.x86_64.rpm",
        "Izlek-Linux-x86_64.rpm",
        "Fedora 43+",
        "dnf ile kurulum",
    ),
    Download(
        "Izlek-{version}-x86_64.flatpak",
        "Izlek-Linux-x86_64.flatpak",
        "Linux · Flatpak",
        "Mint, Fedora, openSUSE, elementary ve diğerleri",
    ),
)

# Attached only when the build had the permanent signing key; a phone refuses to
# update an app to one that was signed with another key.
ANDROID = Download(
    "izlek-{version}-android.apk",
    "Izlek-Android.apk",
    "Android 7+",
    "Telefon ve tablet",
)

# Checksum files produced next to installers by the build scripts.
VERIFIED_BY_SIDECAR = ("windows-x64-setup.exe", ".dmg", ".AppImage", ".flatpak")


def project_version() -> str:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as source:
        return tomllib.load(source)["project"]["version"]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_built(built: Path, pattern: str) -> Path:
    matches = sorted(built.glob(pattern))
    if len(matches) != 1:
        raise SystemExit(f"Beklenen tek dosya bulunamadı: {pattern} → {matches}")
    found = matches[0]
    sidecar = found.with_name(found.name + ".sha256")
    if found.name.endswith(VERIFIED_BY_SIDECAR) and sidecar.is_file():
        expected = sidecar.read_text(encoding="utf-8").split()[0]
        if expected != sha256(found):
            raise SystemExit(f"SHA-256 uyuşmuyor: {found.name}")
    return found


def size_label(path: Path) -> str:
    return f"{path.stat().st_size / 2**20:.0f} MB"


def downloads(built: Path, version: str) -> tuple[Download, ...]:
    """What this release offers; the phone app is optional but never outdated."""
    found = [path.name for path in built.glob("izlek-*-android.apk")]
    if not found:
        return DOWNLOADS
    if found != [ANDROID.pattern.format(version=version)]:
        raise SystemExit(f"Android sürümü {version} ile uyuşmuyor: {found}")
    return (ANDROID, *DOWNLOADS)


def download_table(
    tag: str, upload: Path, offered: tuple[Download, ...] = DOWNLOADS
) -> str:
    rows = [
        "## İndir",
        "",
        "| Sistem | Dosya | Kimin için | Boyut |",
        "| --- | --- | --- | --- |",
    ]
    for item in offered:
        url = f"{REPOSITORY}/releases/download/{tag}/{item.stable_name}"
        rows.append(
            f"| **{item.platform}** | [{item.stable_name}]({url}) | "
            f"{item.audience} | {size_label(upload / item.stable_name)} |"
        )
    rows += [
        "",
        "Paketler imzasızdır. İlk açılışta Windows SmartScreen'de "
        "**Ek bilgi → Yine de çalıştır**, macOS'ta **Sistem Ayarları → "
        "Gizlilik ve Güvenlik → Yine de Aç** seçilir. Linux AppImage için "
        "`chmod +x` yeterli; Flatpak için `flatpak install --user "
        "Izlek-Linux-x86_64.flatpak`. Arch ve NixOS kurulumu ve ayrıntılar: "
        f"[kurulum rehberi]({REPOSITORY}/blob/{tag}/docs/install.md).",
        "",
        "Doğrulama için `SHA256SUMS` dosyasını kullanabilirsin "
        "(`sha256sum -c SHA256SUMS --ignore-missing`).",
        "",
    ]
    return "\n".join(rows)


def prepare(tag: str, built: Path, out: Path, ref: str | None = None) -> Path:
    version = tag.removeprefix("v")
    if version != project_version():
        raise SystemExit(
            f"Tag {tag} ile pyproject sürümü {project_version()} uyuşmuyor."
        )
    notes = PROJECT_ROOT / f"docs/release-notes/{tag}.md"
    if not notes.is_file():
        raise SystemExit(f"Sürüm notu eksik: {notes.relative_to(PROJECT_ROOT)}")

    upload = out / "upload"
    shutil.rmtree(out, ignore_errors=True)
    upload.mkdir(parents=True)
    offered = downloads(built, version)
    for item in offered:
        source = find_built(built, item.pattern.format(version=version))
        shutil.copy2(source, upload / item.stable_name)

    source_archive = upload / f"Izlek-{version}-source.tar.gz"
    subprocess.run(
        [
            "git", "archive", "--format=tar.gz", f"--prefix=izlek-{version}/",
            f"--output={source_archive}", ref or tag,
        ],
        cwd=PROJECT_ROOT,
        check=True,
    )

    sums = [f"{sha256(path)}  {path.name}" for path in sorted(upload.iterdir())]
    (upload / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")

    table = download_table(tag, upload, offered)
    body = table + "\n" + notes.read_text(encoding="utf-8")
    (out / "RELEASE_NOTES.md").write_text(body, encoding="utf-8")
    for path in sorted(upload.iterdir()):
        print(f"{path.name}\t{size_label(path)}")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True, help="örnek: v1.2.0")
    parser.add_argument("--built", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--ref", help="kaynak arşivi için git ref (varsayılan: tag)")
    arguments = parser.parse_args()
    prepare(
        arguments.tag, arguments.built.resolve(), arguments.out.resolve(),
        arguments.ref,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
