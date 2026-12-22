"""Pair the phone's synchronisation with the real server and the desktop.

    python scripts/phone_smoke.py [seed]

Needs Node 22.18+ and the ``izlek_server`` package. Two phones and one desktop
make random edits, also at the same time, and must end up with equal libraries.
"""

from __future__ import annotations

import json
import random
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "server")]

import uvicorn  # noqa: E402

from izlek.db.models import TrackingStatus  # noqa: E402
from izlek.repositories.local import UserMediaRepository  # noqa: E402
from izlek.services.transfer import TransferService  # noqa: E402
from izlek.sync.http import HttpTransport, connect  # noqa: E402
from izlek_server.app import create_app  # noqa: E402
from izlek_server.store import Store  # noqa: E402
from sync_support import Device  # noqa: E402

PASSWORD = "deneme-parolasi"
ROUNDS = 25


class Phone:
    def __init__(self, path: Path) -> None:
        self.process = subprocess.Popen(
            ["node", "--no-warnings", str(ROOT / "mobile/tests/phone.ts"), str(path)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
        )

    def ask(self, *command) -> dict:
        self.process.stdin.write(json.dumps(command) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline())

    def __call__(self, *command):
        answer = self.ask(*command)
        assert "error" not in answer, (command, answer)
        return answer["ok"]

    def sync(self):
        return self("sync")

    def records(self):
        return self("records")

    def close(self) -> None:
        self.process.stdin.close()
        self.process.wait(timeout=10)


class Desktop(Device):
    def __call__(self, action: str, *arguments) -> None:
        """The same edits the phone makes, written as the desktop does."""
        name, *rest = arguments
        if action == "setEpisode":
            season, episode, watched = rest
            self.episodes(name, [episode], watched, season=season)
            return
        kind, _, number = name.partition(":")
        if action == "setStatus":
            media_id = self.title(int(number), kind)
            with self.factory.begin() as session:
                UserMediaRepository(session).set_status(
                    media_id, TrackingStatus(rest[0]) if rest[0] else None
                )
            return
        field = {"setFavorite": "favorite",
                 "setRating": "personal_rating", "setNote": "personal_note"}[action]
        self.edit(int(number), kind, **{field: rest[0]})


def serve(folder: Path) -> tuple[uvicorn.Server, threading.Thread, str]:
    store = Store(folder / "server.sqlite3")
    store.apply_password(PASSWORD)
    server = uvicorn.Server(uvicorn.Config(
        create_app(store, PASSWORD), host="127.0.0.1", port=0, log_level="warning"
    ))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    return server, thread, f"http://127.0.0.1:{port}"


def edit(chance: random.Random, device) -> None:
    title = f"{chance.choice(['movie', 'tv'])}:{chance.randint(1, 6)}"
    action = chance.choice(
        ["setStatus", "setFavorite", "setRating", "setNote", "setEpisode"]
    )
    if action == "setEpisode":
        device(action, chance.randint(1, 4), chance.randint(0, 2),
               chance.randint(1, 5), chance.random() < 0.7)
        return
    value = {
        "setStatus": lambda: chance.choice([None, "PLANNED", "WATCHING", "WATCHED"]),
        "setFavorite": lambda: chance.random() < 0.6,
        "setRating": lambda: chance.choice([None, *range(1, 11)]),
        "setNote": lambda: chance.choice(["", "iyi 🎬", "İzle\nyine", '"x"']),
    }[action]()
    device(action, title, value)


def settle(devices, *, keep: str) -> None:
    """Synchronise until quiet, then answer the open questions."""
    for _ in range(2):
        for device in devices:
            device.sync()
    for device in devices:
        if isinstance(device, Phone):
            device("resolve", keep)
        else:
            for item in device.sync_engine.conflicts():
                device.sync_engine.resolve(item.key, item.field, keep)
        device.sync()
    for _ in range(2):
        for device in devices:
            device.sync()


def main() -> None:
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else int(time.time())
    print("Tohum:", seed)
    chance = random.Random(seed)
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work)
        server, thread, address = serve(folder)
        phones = [Phone(folder / "one.db"), Phone(folder / "two.db")]
        try:
            assert phones[0].ask("connect", address, "yanlış", "T") == {
                "error": "password"
            }
            for phone in phones:
                phone("connect", address, PASSWORD, "Telefon")
            desktop = Desktop(
                folder / "desktop.sqlite3",
                HttpTransport(address, connect(address, PASSWORD, "Masaüstü")),
            )
            devices = [*phones, desktop]
            lists = [phones[0]("createList", "Yaz")]
            desktop.lists.create("YAZ")
            for number in range(ROUNDS):
                for device in devices:
                    for _ in range(chance.randint(0, 6)):
                        edit(chance, device)
                if number % 5 == 0:
                    lists.append(phones[1]("createList", f"Liste {number}"))
                    phones[1]("setInList", lists[-1], f"movie:{number + 1}", True)
                    phones[1]("setInList", lists[-1], "tv:3", True)
                    phones[1]("moveInList", lists[-1], "tv:3", -1)
                chance.shuffle(devices)
                settle(devices, keep=chance.choice(["local", "server"]))
                first, *others = (device.records() for device in devices)
                for other in others:
                    different = {
                        key: (first.get(key), other.get(key))
                        for key in first.keys() | other.keys()
                        if first.get(key) != other.get(key)
                    }
                    assert not different, (number, different)
            print("Üç cihaz aynı:", len(first), "kayıt")

            # The phone's file on a new desktop, and the desktop's on a new phone.
            path = folder / "telefon.json"
            path.write_text(phones[0]("export"), encoding="utf-8")
            fresh = Device(folder / "fresh.sqlite3", None)
            TransferService(fresh.factory).import_file(path)
            path = folder / "masaustu.json"
            TransferService(desktop.factory).export_file(path)
            new_phone = Phone(folder / "three.db")
            phones.append(new_phone)
            new_phone("import", path.read_text(encoding="utf-8"))

            def comparable(records):
                """Lists get a new identity in a file, so compare their contents."""
                plain = {k: v for k, v in records.items() if "list" not in k}
                return plain, sorted(
                    json.dumps(value, sort_keys=True)
                    for key, value in records.items() if key.startswith("list:")
                )

            expected = comparable(desktop.records())
            for name, device in (("masaüstü", fresh), ("telefon", new_phone)):
                plain, own_lists = comparable(device.records())
                different = {
                    key: (expected[0].get(key), plain.get(key))
                    for key in expected[0].keys() | plain.keys()
                    if expected[0].get(key) != plain.get(key)
                }
                assert not different, (name, different)
                assert own_lists == expected[1], name
            print("Yedekler iki yönde de tam")
        finally:
            for phone in phones:
                phone.close()
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
