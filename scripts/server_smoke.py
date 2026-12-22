"""Try a freshly installed server with two İzlek libraries.

    python scripts/server_smoke.py <folder with .env> [address]

Needs the running containers of that folder; it restores a backup and changes
the password, so never point it at a server in use.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]

from izlek.sync.http import HttpTransport, ServerError, connect  # noqa: E402
from sync_support import Device  # noqa: E402


def compose(folder: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["docker", "compose", *arguments], cwd=folder, capture_output=True, text=True
    )
    if result.returncode:
        raise SystemExit(result.stdout + result.stderr)
    return result.stdout


def tool(folder: Path, *arguments: str) -> str:
    return compose(
        folder, "exec", "-T", "izlek", "python", "-m", "izlek_server", *arguments
    )


def refused(code: str, action, *arguments) -> None:
    try:
        action(*arguments)
    except ServerError as exc:
        assert exc.code == code, exc.code
    else:
        raise AssertionError(f"{code} bekleniyordu")


def main() -> None:
    folder = Path(sys.argv[1])
    settings = folder / ".env"
    address = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    password = re.search(r"^IZLEK_PASSWORD=(.+)$", settings.read_text(), re.M)[1]

    refused("password", connect, address, "yanlış parola", "Deneme")
    with tempfile.TemporaryDirectory() as work:
        links = [
            HttpTransport(address, connect(address, password, name))
            for name in ("Masaüstü", "Dizüstü")
        ]
        one, two = (
            Device(Path(work) / f"{index}.sqlite3", link)
            for index, link in enumerate(links)
        )
        one.title(603, name="Matrix")
        one.edit(603, personal_note="Çok iyi 🎬")
        one.episodes(1396, range(1, 1201))
        two.lists.create("Kış")
        for device in (one, two, one):
            device.sync()
        assert one.records() == two.records()
        assert two.row(603).personal_note == "Çok iyi 🎬"
        assert any(key.startswith("list:") for key in one.records())
        print("İki cihaz aynı:", len(one.records()), "kayıt")

        backup = tool(folder, "backup").strip()
        two.edit(603, personal_note="Yedekten sonra")
        two.sync()
        compose(folder, "restart", "izlek")
        compose(folder, "up", "-d", "--wait")
        one.sync()
        assert one.row(603).personal_note == "Yedekten sonra"
        print("Yeniden başlatma veriyi korudu")

        before = len(one.records())
        assert backup in tool(folder, "backups")
        tool(folder, "restore", backup)
        for device in (one, two, one):
            device.sync()
        assert one.records() == two.records()
        assert len(one.records()) == before
        print("Geri yükleme sonrası cihazlar birleşti")

        rows = links[0].devices()
        [other] = [row["id"] for row in rows if not row["current"]]
        links[0].remove_device(other)
        refused("signed_out", two.sync)
        print("Çıkarılan cihaz bağlanamıyor")

        settings.write_text(settings.read_text().replace(password, "yeni-parola-123"))
        compose(folder, "up", "-d", "--wait")
        refused("signed_out", one.sync)
        assert connect(address, "yeni-parola-123", "Masaüstü")
        print("Parola değişince eski anahtarlar geçersiz")


if __name__ == "__main__":
    main()
