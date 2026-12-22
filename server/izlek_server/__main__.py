"""Command line: serve, backup, backups, restore and healthcheck."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
import urllib.request
from pathlib import Path

from izlek_server.app import create_app
from izlek_server.store import (
    DATABASE_NAME,
    Store,
    backup_if_due,
    backups,
    restore,
    write_backup,
)

PORT = 8095
log = logging.getLogger("izlek-server")


def _daily_copies(data: Path, stop: threading.Event) -> None:
    while True:
        try:
            if backup_if_due(data) is not None:
                log.info("Günlük yedek yazıldı.")
        except Exception as exc:
            log.error("Yedek yazılamadı: %s", exc)
        if stop.wait(3600):
            return


def _serve(data: Path) -> int:
    import uvicorn

    store = Store(data / DATABASE_NAME)
    password = os.environ.get("IZLEK_PASSWORD", "").strip()
    try:
        app = create_app(
            store, password, trust_proxy=os.environ.get("IZLEK_TRUST_PROXY") == "1"
        )
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if store.apply_password(password):
        log.warning("Parola değişti; bütün cihazlar yeniden bağlanmalı.")
    stop = threading.Event()
    worker = threading.Thread(target=_daily_copies, args=(data, stop), daemon=True)
    worker.start()
    try:
        uvicorn.run(
            app, host="0.0.0.0", port=PORT, access_log=False, proxy_headers=False,
            server_header=False,
        )
    finally:
        stop.set()
        worker.join(timeout=10)
        store.close()
    return 0


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(prog="izlek-server")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="sunucuyu çalıştır")
    commands.add_parser("backup", help="şimdi yedek al")
    commands.add_parser("backups", help="yedekleri listele")
    commands.add_parser("restore", help="yedeği geri yükle").add_argument("name")
    commands.add_parser("healthcheck", help="çalışıyor mu")
    options = parser.parse_args()
    data = Path(os.environ.get("IZLEK_DATA", "/data"))
    if options.command == "serve":
        return _serve(data)
    if options.command == "healthcheck":
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{PORT}/api/health", timeout=4
            ) as answer:
                return 0 if answer.status == 200 else 1
        except OSError:
            return 1
    if options.command == "backups":
        for item in backups(data):
            print(item.name)
        return 0
    if not (data / DATABASE_NAME).is_file():
        print("Sunucu verisi bulunamadı.", file=sys.stderr)
        return 1
    if options.command == "backup":
        print(write_backup(data).name)
        return 0
    try:
        restore(data, options.name)
    except FileNotFoundError:
        print("Bu adla bir yedek yok; 'backups' ile listele.", file=sys.stderr)
        return 1
    print("Geri yüklendi. Cihazlar bir sonraki eşitlemede yeniden birleşecek.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
