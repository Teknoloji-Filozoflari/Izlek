"""Versioned records, devices and daily copies in one SQLite file.

The server never interprets a record: it stores a value only when the device
knew the current version, and devices merge whatever differs.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

MAX_CHANGES = 500
MAX_RECORD_BYTES = 1024 * 1024
PAGE_RECORDS = 1000
PAGE_BYTES = 4 * 1024 * 1024
KEEP_BACKUPS = 14
BACKUP_INTERVAL = timedelta(days=1)
DATABASE_NAME = "izlek-server.sqlite3"
BACKUP_FOLDER = "yedekler"

_NUMBER = r"[1-9]\d{0,17}"
_UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_KEY = re.compile(
    rf"title:(?:movie|tv):{_NUMBER}"
    rf"|episode:{_NUMBER}:\d{{1,6}}:\d{{1,6}}"
    rf"|(?:list|tag):{_UUID}"
    rf"|person:{_NUMBER}"
    r"|order:(?:movie|tv|lists)",
    re.ASCII,
)
_BACKUP_NAME = re.compile(r"izlek-server-\d{8}-\d{6}\.sqlite3")
_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS record (
    key TEXT PRIMARY KEY, value TEXT, version INTEGER NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS device (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL, last_seen_at TEXT NOT NULL
);
"""


class InvalidChange(ValueError):
    """The device sent something this server does not store."""


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _integer(value: Any) -> bool:
    return type(value) is int and 0 <= value < 2**63


def _open(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(
        path, timeout=30, isolation_level=None, check_same_thread=False
    )
    connection.row_factory = sqlite3.Row
    return connection


def _set_meta(connection: sqlite3.Connection, name: str, value: str) -> None:
    connection.execute(
        "INSERT INTO meta VALUES (?, ?) "
        "ON CONFLICT(name) DO UPDATE SET value = excluded.value",
        (name, value),
    )


def _meta(connection: sqlite3.Connection, name: str) -> str | None:
    row = connection.execute(
        "SELECT value FROM meta WHERE name = ?", (name,)
    ).fetchone()
    return row["value"] if row else None


def _sequence(connection: sqlite3.Connection) -> int:
    return connection.execute(
        "SELECT coalesce(max(version), 0) FROM record"
    ).fetchone()[0]


class Store:
    """All access goes through one connection; writers take turns."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        # Created before SQLite opens it, so it is never readable by others.
        os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
        self._lock = threading.Lock()
        self._connection = _open(path)
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.executescript(_SCHEMA)
        with self._write() as connection:
            if _meta(connection, "library_id") is None:
                _set_meta(connection, "library_id", str(uuid4()))

    def close(self) -> None:
        self._connection.close()

    @contextmanager
    def _write(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
            self._connection.execute("COMMIT")

    def ping(self) -> None:
        with self._lock:
            self._connection.execute("SELECT 1 FROM meta").fetchone()

    # Records -----------------------------------------------------------------

    @staticmethod
    def _checked(changes: Any) -> list[tuple[str, str | None, int]]:
        if not isinstance(changes, list) or len(changes) > MAX_CHANGES:
            raise InvalidChange(f"Bir istekte en çok {MAX_CHANGES} kayıt olabilir.")
        result = []
        for change in changes:
            if not isinstance(change, dict):
                raise InvalidChange("Değişiklik okunamadı.")
            key, value = change.get("key"), change.get("value")
            if not isinstance(key, str) or not _KEY.fullmatch(key):
                raise InvalidChange("Bilinmeyen kayıt türü.")
            if value is not None and not isinstance(value, dict):
                raise InvalidChange("Kayıt değeri okunamadı.")
            if not _integer(change.get("base_version")):
                raise InvalidChange("Kayıt sürümü okunamadı.")
            # Sorted, so the same value is recognised however it was written.
            text = (
                None
                if value is None
                else json.dumps(value, ensure_ascii=False, sort_keys=True)
            )
            try:
                size = len(text.encode()) if text is not None else 0
            except UnicodeEncodeError:
                raise InvalidChange("Kayıt metni okunamadı.") from None
            if size > MAX_RECORD_BYTES:
                raise InvalidChange("Kayıt çok büyük.")
            result.append((key, text, change["base_version"]))
        if len({key for key, _, _ in result}) != len(result):
            raise InvalidChange("Aynı kayıt bir istekte iki kez gönderildi.")
        return result

    def exchange(self, library_id: Any, cursor: Any, changes: Any) -> dict[str, Any]:
        """Store ``changes``, or with none return what is new after ``cursor``."""
        checked = self._checked(changes)
        if not _integer(cursor):
            raise InvalidChange("Sıra numarası okunamadı.")
        with self._write() as connection:
            current = _meta(connection, "library_id")
            sequence = _sequence(connection)
            if library_id == current and cursor > sequence:
                # The device saw writes this file does not have: an older copy
                # was put in place by hand. A new identity makes devices rejoin.
                current = str(uuid4())
                _set_meta(connection, "library_id", current)
            answer = {
                "library_id": current,
                "cursor": 0,
                "accepted": {},
                "records": [],
                "more": False,
            }
            if library_id != current:
                return answer
            answer["cursor"] = cursor
            if checked:
                for key, text, base_version in checked:
                    row = connection.execute(
                        "SELECT value, version FROM record WHERE key = ?", (key,)
                    ).fetchone()
                    version = row["version"] if row else 0
                    if row and row["value"] == text:
                        answer["accepted"][key] = version
                    elif version == base_version:
                        sequence += 1
                        connection.execute(
                            "INSERT INTO record VALUES (?, ?, ?) ON CONFLICT(key) "
                            "DO UPDATE SET value = excluded.value, "
                            "version = excluded.version",
                            (key, text, sequence),
                        )
                        answer["accepted"][key] = sequence
                return answer
            size = 0
            for row in connection.execute(
                "SELECT key, value, version FROM record WHERE version > ? "
                "ORDER BY version LIMIT ?",
                (cursor, PAGE_RECORDS + 1),
            ).fetchall():
                size += len(row["value"] or "")
                full = len(answer["records"]) == PAGE_RECORDS or size > PAGE_BYTES
                if full and answer["records"]:
                    answer["more"] = True
                    break
                answer["records"].append(
                    {
                        "key": row["key"],
                        "value": json.loads(row["value"]) if row["value"] else None,
                        "version": row["version"],
                    }
                )
                answer["cursor"] = row["version"]
            return answer

    # Devices -----------------------------------------------------------------

    def apply_password(self, password: str) -> bool:
        """Remember the password; a changed one disconnects every device."""
        with self._write() as connection:
            salt = _meta(connection, "password_salt") or secrets.token_hex(16)
            digest = hashlib.scrypt(
                password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1
            ).hex()
            known = _meta(connection, "password_hash")
            changed = known is not None and not hmac.compare_digest(known, digest)
            if changed:
                connection.execute("DELETE FROM device")
            _set_meta(connection, "password_salt", salt)
            _set_meta(connection, "password_hash", digest)
            return changed

    def add_device(self, name: str) -> str:
        """Return the new device's key; only its digest is kept."""
        token = secrets.token_urlsafe(32)
        now = _now()
        with self._write() as connection:
            connection.execute(
                "INSERT INTO device VALUES (?, ?, ?, ?, ?)",
                (str(uuid4()), name, _digest(token), now, now),
            )
        return token

    def device_for(self, token: str) -> str | None:
        with self._write() as connection:
            row = connection.execute(
                "SELECT id, last_seen_at FROM device WHERE token_hash = ?",
                (_digest(token),),
            ).fetchone()
            if row is None:
                return None
            now = _now()
            if row["last_seen_at"][:16] != now[:16]:
                connection.execute(
                    "UPDATE device SET last_seen_at = ? WHERE id = ?", (now, row["id"])
                )
            return row["id"]

    def devices(self) -> list[dict[str, str]]:
        with self._lock:
            return [
                dict(row)
                for row in self._connection.execute(
                    "SELECT id, name, created_at, last_seen_at FROM device "
                    "ORDER BY created_at, id"
                )
            ]

    def remove_device(self, device_id: str) -> bool:
        with self._write() as connection:
            return (
                connection.execute(
                    "DELETE FROM device WHERE id = ?", (device_id,)
                ).rowcount
                > 0
            )


# Copies ----------------------------------------------------------------------


def backups(data: Path) -> list[Path]:
    """Return the copies in ``data``, newest first."""
    folder = data / BACKUP_FOLDER
    if not folder.is_dir():
        return []
    return sorted(
        (item for item in folder.iterdir() if _BACKUP_NAME.fullmatch(item.name)),
        reverse=True,
    )


def _state(path: Path) -> tuple[str | None, int]:
    with closing(_open(path)) as connection:
        return _meta(connection, "library_id"), _sequence(connection)


def _copy(source: Path, target: Path) -> None:
    """Copy a live database consistently, never leaving a half-written file."""
    partial = target.with_suffix(".yarim")
    partial.unlink(missing_ok=True)
    os.close(os.open(partial, os.O_CREAT | os.O_RDWR, 0o600))
    with closing(_open(source)) as origin, closing(_open(partial)) as copy:
        origin.backup(copy)
        copy.execute("PRAGMA journal_mode=DELETE")
    os.replace(partial, target)


def write_backup(data: Path, *, now: datetime | None = None) -> Path:
    moment = now or datetime.now(UTC)
    folder = data / BACKUP_FOLDER
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / f"izlek-server-{moment:%Y%m%d-%H%M%S}.sqlite3"
    _copy(data / DATABASE_NAME, target)
    for old in backups(data)[KEEP_BACKUPS:]:
        old.unlink()
    return target


def backup_if_due(data: Path, *, now: datetime | None = None) -> Path | None:
    """Write a daily copy unless the newest one already holds the same records."""
    moment = now or datetime.now(UTC)
    existing = backups(data)
    if existing:
        stamp = existing[0].stem.removeprefix("izlek-server-")
        written = datetime.strptime(stamp, "%Y%m%d-%H%M%S").replace(tzinfo=UTC)
        if moment - written < BACKUP_INTERVAL:
            return None
        if _state(existing[0]) == _state(data / DATABASE_NAME):
            return None
    return write_backup(data, now=moment)


def restore(data: Path, name: str) -> None:
    """Put a copy back while keeping today's password and devices.

    The library gets a new identity, so every device joins its own records with
    the restored ones instead of deleting what the copy lacks.
    """
    if not _BACKUP_NAME.fullmatch(name):
        raise FileNotFoundError(name)
    source = data / BACKUP_FOLDER / name
    if not source.is_file():
        raise FileNotFoundError(name)
    live = data / DATABASE_NAME
    prepared = data / "geri-yukleme.sqlite3"
    # Read first: the safety copy below may push this one out of the folder.
    _copy(source, prepared)
    try:
        with closing(_open(prepared)) as copy:
            if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("Yedek dosyası bozuk.")
            with closing(_open(live)) as current:
                devices = [
                    tuple(row) for row in current.execute("SELECT * FROM device")
                ]
                secrets_now = {
                    item: _meta(current, item)
                    for item in ("password_salt", "password_hash")
                }
            copy.execute("BEGIN")
            copy.execute("DELETE FROM device")
            copy.executemany("INSERT INTO device VALUES (?, ?, ?, ?, ?)", devices)
            for item, value in secrets_now.items():
                if value is not None:
                    _set_meta(copy, item, value)
            _set_meta(copy, "library_id", str(uuid4()))
            copy.execute("COMMIT")
        write_backup(data)
        with closing(_open(prepared)) as copy, closing(_open(live)) as target:
            copy.backup(target)
    finally:
        prepared.unlink(missing_ok=True)
