"""Write the library's JSON export on its own and keep a few older copies.

Backups are the same İzlek JSON files the manual export writes, so they are
restored with the normal import. Only files named ``izlek-yedek-*.json`` are
ever deleted; anything else in the folder is left alone.
"""

from __future__ import annotations

import json
import os
import re
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from izlek.core.paths import app_paths
from izlek.services.transfer import TransferService, write_private_file

Interval = Literal["daily", "weekly"]

INTERVALS: dict[str, timedelta] = {
    "daily": timedelta(days=1),
    "weekly": timedelta(days=7),
}
KEEP_CHOICES = (5, 10, 30)
DEFAULT_KEEP = 10
PRE_IMPORT_KEEP = 3
FOLDER_NAME = "yedekler"

_REGULAR = re.compile(r"^izlek-yedek-(\d{8}-\d{6})(?:-\d+)?\.json$")
_PRE_IMPORT = re.compile(r"^izlek-yedek-iceaktarma-(\d{8}-\d{6})(?:-\d+)?\.json$")
# Fields that change on every export without the library changing.
_VOLATILE_FIELDS = ("exported_at", "app_version")


def default_folder() -> Path:
    return app_paths().data / FOLDER_NAME


@dataclass(frozen=True)
class BackupSettings:
    """What the user chose in Settings → Otomatik yedek."""

    enabled: bool = True
    interval: Interval = "daily"
    keep: int = DEFAULT_KEEP
    folder: Path | None = None

    @property
    def target(self) -> Path:
        return self.folder or default_folder()

    def normalized(self) -> BackupSettings:
        interval: Interval = "weekly" if self.interval == "weekly" else "daily"
        keep = self.keep if self.keep in KEEP_CHOICES else DEFAULT_KEEP
        return BackupSettings(self.enabled, interval, keep, self.folder)


@dataclass(frozen=True)
class BackupEntry:
    """One backup file in the folder."""

    path: Path
    saved_at: datetime
    pre_import: bool
    size: int
    titles: int | None = None
    lists: int | None = None


@dataclass(frozen=True)
class BackupResult:
    """``written`` for a new file, ``unchanged`` when the newest one was kept."""

    status: Literal["written", "unchanged"]
    entry: BackupEntry


class BackupError(OSError):
    """The backup folder could not be read or written."""


def _local_now() -> datetime:
    return datetime.now()


def _kind(path: Path) -> bool | None:
    """True for a pre-import backup, False for a regular one, None otherwise."""
    if _PRE_IMPORT.match(path.name):
        return True
    if _REGULAR.match(path.name):
        return False
    return None


def _comparable(payload: Any) -> Any:
    if isinstance(payload, dict):
        return {
            key: value for key, value in payload.items() if key not in _VOLATILE_FIELDS
        }
    return payload


def _counts(path: Path) -> tuple[int | None, int | None]:
    try:
        with path.open(encoding="utf-8") as stream:
            payload = json.load(stream)
    except (OSError, ValueError):
        return None, None
    if not isinstance(payload, dict):
        return None, None
    media = payload.get("media")
    lists = payload.get("lists")
    titles = (
        len(
            {
                (item.get("media_type"), item.get("tmdb_id"))
                for item in media
                if isinstance(item, dict)
            }
        )
        if isinstance(media, list)
        else None
    )
    return titles, len(lists) if isinstance(lists, list) else None


class AutoBackupService:
    """Decide when a backup is due, write it and prune old copies."""

    def __init__(
        self,
        transfer: TransferService | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._transfer = transfer or TransferService()
        self._clock = clock or _local_now
        self._lock = threading.Lock()

    # Listing -----------------------------------------------------------------

    def _files(self, folder: Path) -> list[tuple[Path, bool, os.stat_result]]:
        if not folder.is_dir():
            return []
        found = []
        try:
            for path in folder.iterdir():
                kind = _kind(path)
                if kind is None or path.is_symlink() or not path.is_file():
                    continue
                found.append((path, kind, path.stat()))
        except OSError as exc:
            raise BackupError(str(exc)) from None
        found.sort(key=lambda item: (item[2].st_mtime, item[0].name), reverse=True)
        return found

    def entries(
        self, folder: Path, *, limit: int | None = None, with_counts: bool = True
    ) -> list[BackupEntry]:
        """Backups newest first; counts are read for the first ``limit`` only."""
        rows = []
        for index, (path, pre_import, stat) in enumerate(self._files(folder)):
            if limit is not None and index >= limit:
                break
            titles, lists = _counts(path) if with_counts else (None, None)
            rows.append(
                BackupEntry(
                    path=path,
                    saved_at=datetime.fromtimestamp(stat.st_mtime),
                    pre_import=pre_import,
                    size=stat.st_size,
                    titles=titles,
                    lists=lists,
                )
            )
        return rows

    def last_backup(self, settings: BackupSettings) -> datetime | None:
        for _path, pre_import, stat in self._files(settings.target):
            if not pre_import:
                return datetime.fromtimestamp(stat.st_mtime)
        return None

    def next_backup(self, settings: BackupSettings) -> datetime | None:
        settings = settings.normalized()
        if not settings.enabled:
            return None
        last = self.last_backup(settings)
        if last is None:
            return self._clock()
        return last + INTERVALS[settings.interval]

    def is_due(self, settings: BackupSettings) -> bool:
        upcoming = self.next_backup(settings)
        return upcoming is not None and upcoming <= self._clock()

    # Writing -----------------------------------------------------------------

    def _name(self, folder: Path, pre_import: bool, now: datetime) -> Path:
        stem = "izlek-yedek-iceaktarma-" if pre_import else "izlek-yedek-"
        stem += now.strftime("%Y%m%d-%H%M%S")
        target = folder / f"{stem}.json"
        counter = 2
        while target.exists():
            target = folder / f"{stem}-{counter}.json"
            counter += 1
        return target

    def backup(
        self, settings: BackupSettings, *, pre_import: bool = False
    ) -> BackupResult:
        """Write a backup, or refresh the newest one when nothing changed."""
        settings = settings.normalized()
        folder = settings.target
        with self._lock:
            now = self._clock()
            document = self._transfer.build_export()
            payload = document.model_dump(mode="json")
            try:
                folder.mkdir(parents=True, exist_ok=True)
                same_kind = [
                    path
                    for path, kind, _ in self._files(folder)
                    if kind == pre_import
                ]
                newest = same_kind[0] if same_kind else None
                if newest is not None and self._same(newest, payload):
                    stamp = now.timestamp()
                    os.utime(newest, (stamp, stamp))
                    status: Literal["written", "unchanged"] = "unchanged"
                    target = newest
                else:
                    target = self._name(folder, pre_import, now)
                    content = (
                        json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
                    )
                    write_private_file(target, content)
                    status = "written"
                self._prune(folder, settings.keep)
                stat = target.stat()
            except OSError as exc:
                raise BackupError(str(exc)) from None
        summary = self._transfer.summary(document)
        return BackupResult(
            status,
            BackupEntry(
                path=target,
                saved_at=datetime.fromtimestamp(stat.st_mtime),
                pre_import=pre_import,
                size=stat.st_size,
                titles=int(summary["media"]),
                lists=int(summary["lists"]),
            ),
        )

    def backup_if_due(self, settings: BackupSettings) -> BackupResult | None:
        if not self.is_due(settings):
            return None
        return self.backup(settings)

    def backup_before_import(self, settings: BackupSettings) -> BackupResult | None:
        """Keep a separate copy right before an import; off with auto backup."""
        if not settings.enabled:
            return None
        return self.backup(settings, pre_import=True)

    @staticmethod
    def _same(path: Path, payload: dict) -> bool:
        try:
            with path.open(encoding="utf-8") as stream:
                previous = json.load(stream)
        except (OSError, ValueError):
            return False
        return _comparable(previous) == _comparable(payload)

    def _prune(self, folder: Path, keep: int) -> None:
        regular_seen = 0
        pre_import_seen = 0
        for path, pre_import, _ in self._files(folder):
            if pre_import:
                pre_import_seen += 1
                if pre_import_seen > PRE_IMPORT_KEEP:
                    path.unlink(missing_ok=True)
            else:
                regular_seen += 1
                if regular_seen > keep:
                    path.unlink(missing_ok=True)

    def close(self) -> None:
        self._transfer.close()
