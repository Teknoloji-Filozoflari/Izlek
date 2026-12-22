"""Settings → Sunucu and the decision when to synchronise."""

from __future__ import annotations

import logging
import queue
import sqlite3
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from PySide6.QtCore import Property, QObject, Qt, QTimer, Signal, Slot

from izlek.i18n import t
from izlek.security.token_store import TokenStore
from izlek.services.metadata_fill import MetadataFillService
from izlek.services.server_link import BackupFailedError, ServerLink
from izlek.sync.engine import MassDeletionError, SyncReport
from izlek.sync.http import ServerError
from izlek.tmdb.client import TmdbClient
from izlek.ui.controllers.backup_controller import describe_day

log = logging.getLogger(__name__)

TICK_MS = 2000
QUIET_SECONDS = 5
EVERY_SECONDS = 300
FOREGROUND_SECONDS = 30
RETRY_SECONDS = (60, 120, 240, 480, 900)
CLOSE_SECONDS = 3
# Trying again cannot help with these; the user has to do something first.
_STOPPING = ("signed_out", "password", "too_many")


class _Worker:
    """Run jobs one after another without holding up the end of the process.

    A request may hang for half a minute. Closing waits only briefly: every step
    of a synchronisation is one transaction, so being cut off is harmless.
    """

    def __init__(self, name: str) -> None:
        self._jobs: queue.SimpleQueue = queue.SimpleQueue()
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while (job := self._jobs.get()) is not None:
            try:
                job()
            except Exception:
                log.exception("Arka plan işi beklenmedik biçimde durdu")

    def submit(self, job: Callable[[], None]) -> None:
        self._jobs.put(job)

    def close(self, timeout: float) -> bool:
        """Return whether every queued job ended in time."""
        self._jobs.put(None)
        self._thread.join(timeout)
        return not self._thread.is_alive()


class _Watcher:
    """Notice commits by any part of the application, without waiting for locks."""

    def __init__(self, path: str) -> None:
        self._connection = sqlite3.connect(path, timeout=0)
        self._seen = self._version()

    def _version(self) -> int | None:
        try:
            return self._connection.execute("PRAGMA data_version").fetchone()[0]
        except sqlite3.Error:
            return None  # Being written right now; look again at the next tick.

    def changed(self) -> bool:
        version = self._version()
        if version is None or version == self._seen:
            return False
        self._seen = version
        return True

    def close(self) -> None:
        self._connection.close()


class SyncController(QObject):
    """Keep the library in step with the user's own server."""

    changed = Signal()
    # Records arrived; pages read the library again.
    dataChanged = Signal()
    titlesChanged = Signal(list)
    linkedChanged = Signal()
    _finished = Signal(str, object, object)
    _filling = Signal(int, int)

    def __init__(
        self,
        backup: Callable[[], object] = lambda: None,
        *,
        link: ServerLink | None = None,
        fill: MetadataFillService | None = None,
        token_store: TokenStore | None = None,
        client_factory: Callable[[str], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], datetime] = datetime.now,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._link = link or ServerLink(backup)
        self._fill = fill or MetadataFillService()
        self._token_store = token_store
        self._client_factory = client_factory or (
            lambda token: TmdbClient(token=token)
        )
        self._clock = clock
        self._now = now
        self._worker: _Worker | None = None
        self._fill_worker: _Worker | None = None
        self._watcher: _Watcher | None = None
        self._closed = False
        self._job = ""
        self._address = ""
        self._linked = False
        self._held = False
        self._error = ""
        self._deletion: MassDeletionError | None = None
        self._waiting = 0
        self._open_conflicts = 0
        self._last_success: datetime | None = None
        self._conflicts: list[dict] = []
        self._devices: list[dict] = []
        self._fill_state = (0, 0)
        self._fill_running = False
        self._failures = 0
        self._next_at = 0.0
        self._last_try = float("-inf")
        self._dirty_at: float | None = None
        self._finished.connect(self._apply_finished)
        self._filling.connect(self._apply_filling)
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self.tick)

    # Properties --------------------------------------------------------------

    @Property(bool, notify=changed)
    def linked(self) -> bool:
        return self._linked

    @Property(str, notify=changed)
    def address(self) -> str:
        return self._address

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._job not in ("", "check")

    @Property(bool, notify=changed)
    def needsPassword(self) -> bool:
        """The server removed this device or its password changed."""
        return self._linked and self._error in _STOPPING

    @Property(bool, notify=changed)
    def connecting(self) -> bool:
        return self._job == "connect"

    @Property(str, notify=changed)
    def statusKind(self) -> str:
        """ok, busy, offline or attention."""
        if self._job == "sync":
            return "busy"
        if self._deletion is not None or self._error not in ("", "unreachable"):
            return "attention"
        return "offline" if self._error else "ok"

    @Property(str, notify=changed)
    def statusText(self) -> str:
        kind = self.statusKind
        if kind == "busy":
            return t("server.syncing")
        if kind == "offline":
            return t("server.offline_waiting" if self._waiting else "server.offline")
        return t("server.attention" if kind == "attention" else "server.connected")

    @Property(str, notify=changed)
    def lastSync(self) -> str:
        if self._last_success is None:
            return t("server.never")
        moment = self._last_success.replace(tzinfo=UTC).astimezone()
        when = describe_day(moment.replace(tzinfo=None), self._now())
        return t("server.last_sync", when=when)

    def _is_held(self) -> bool:
        return self._held

    def _hold(self, held: bool) -> None:
        self._held = held

    # A note is being written. Receiving another one for the same title now would
    # let saving overwrite it unseen; afterwards the two meet as a conflict.
    held = Property(bool, _is_held, _hold, notify=changed)

    @Property(str, notify=changed)
    def errorText(self) -> str:
        return t(f"server.error.{self._error}") if self._error else ""

    @Property(str, notify=changed)
    def deletionText(self) -> str:
        if self._deletion is None:
            return ""
        key = "delete_on_server" if self._deletion.on_server else "delete_here"
        return t(
            f"server.{key}", count=self._deletion.count, total=self._deletion.total
        )

    @Property(int, notify=changed)
    def conflictCount(self) -> int:
        return self._open_conflicts

    @Property(str, notify=changed)
    def conflictText(self) -> str:
        return t("server.conflicts_waiting", count=self._open_conflicts)

    @Property("QVariantList", notify=changed)
    def conflicts(self) -> list[dict]:
        return self._conflicts

    @Property("QVariantList", notify=changed)
    def devices(self) -> list[dict]:
        return self._devices

    @Property(str, notify=changed)
    def fillText(self) -> str:
        done, total = self._fill_state
        return t("server.filling", done=done, total=total) if total else ""

    # Jobs --------------------------------------------------------------------

    def start(self) -> None:
        """Read the saved link in the background and synchronise if there is one."""
        self._submit("load", self._load)

    def _submit(self, name: str, work: Callable[[], object]) -> bool:
        # A check is short and silent: what the user asks for waits behind it.
        if self._closed or self._job not in ("", "check"):
            return False
        if self._worker is None:
            self._worker = _Worker("izlek-sync")
        self._job = name
        if name != "check":
            self.changed.emit()

        def job() -> None:
            result: object = None
            error: Exception | None = None
            try:
                result = work()
            except Exception as exc:  # noqa: BLE001 - reported on the card
                error = exc
            if not self._closed:
                self._finished.emit(name, result, error)

        self._worker.submit(job)
        return True

    def _load(self) -> dict:
        address = self._link.load()
        if not address:
            return {"address": ""}
        return {
            "address": address,
            "database": self._link.database(),
            "last_success": self._link.last_success(),
            "waiting": self._link.waiting(),
            "conflicts": self._link.conflicts(),
        }

    def _connect(self, address: str, password: str) -> dict:
        self._link.connect(address, password)
        return self._load()

    def _sync(self, allow_mass_delete: bool) -> tuple[SyncReport, datetime | None]:
        report = self._link.sync(allow_mass_delete=allow_mass_delete)
        return report, self._link.last_success()

    # Slots -------------------------------------------------------------------

    @Slot(str, str)
    def connectTo(self, address: str, password: str) -> None:
        if not address.strip() or not password:
            return
        self._error = ""
        self._submit("connect", lambda: self._connect(address, password.strip()))

    @Slot()
    def syncNow(self) -> None:
        self._start_sync(False)

    @Slot()
    def approveDeletion(self) -> None:
        if self._deletion is not None:
            self._start_sync(True)

    def _start_sync(self, allow_mass_delete: bool) -> None:
        if self._linked and self._submit(
            "sync", lambda: self._sync(allow_mass_delete)
        ):
            self._last_try = self._clock()

    @Slot()
    def loadConflicts(self) -> None:
        self._submit("conflicts", self._link.conflicts)

    @Slot(str, str, str)
    def resolve(self, key: str, field: str, keep: str) -> None:
        def work() -> list:
            self._link.resolve(key, field, keep)
            return self._link.conflicts()

        if self._submit("resolve", work):
            self._next_at = self._clock()

    @Slot()
    def loadDevices(self) -> None:
        self._submit("devices", self._link.devices)

    @Slot(str)
    def removeDevice(self, device_id: str) -> None:
        def work() -> list:
            self._link.remove_device(device_id)
            return self._link.devices()

        self._submit("devices", work)

    @Slot()
    def disconnectServer(self) -> None:
        self._submit("disconnect", self._link.disconnect)

    @Slot(Qt.ApplicationState)
    def applicationStateChanged(self, state: Qt.ApplicationState) -> None:
        if (
            state == Qt.ApplicationState.ApplicationActive
            and self._automatic()
            and self._clock() - self._last_try >= FOREGROUND_SECONDS
        ):
            self.syncNow()

    # Timing ------------------------------------------------------------------

    def _automatic(self) -> bool:
        return (
            self._linked
            and not self._held
            and self._deletion is None
            and self._error not in _STOPPING
        )

    @Slot()
    def tick(self) -> None:
        now = self._clock()
        if self._watcher is not None and self._watcher.changed():
            self._dirty_at = now
        if self._job or not self._linked:
            return
        if self._dirty_at is not None and now - self._dirty_at >= QUIET_SECONDS:
            if self._submit("check", self._link.waiting):
                self._dirty_at = None
        elif self._automatic() and now >= self._next_at:
            self.syncNow()

    # Results -----------------------------------------------------------------

    @Slot(str, object, object)
    def _apply_finished(self, name: str, result: Any, error: Exception | None) -> None:
        if self._closed:
            return
        if name == self._job:
            self._job = ""
        if error is not None:
            self._failed(name, error)
        elif name in ("load", "connect"):
            self._apply_link(result)
        elif name == "sync":
            self._apply_sync(*result)
        elif name == "check":
            if result == self._waiting and not result:
                return  # Nothing personal changed; leave the page alone.
            self._waiting = result
            if result and self._automatic() and not self._failures:
                self.syncNow()
        elif name in ("conflicts", "resolve"):
            self._show_conflicts(result)
            if name == "resolve":
                self.dataChanged.emit()
        elif name == "devices":
            self._devices = [self._device(row) for row in result]
        elif name == "disconnect":
            self._unlink()
        self.changed.emit()

    def _apply_link(self, state: dict) -> None:
        self._address = state["address"]
        if not self._address:
            return
        self._error = ""
        self._deletion = None
        self._devices = []
        self._failures = 0
        self._last_success = state["last_success"]
        self._waiting = state["waiting"]
        self._show_conflicts(state["conflicts"])
        if self._watcher is None:
            self._watcher = _Watcher(state["database"])
        self._linked = True
        self._timer.start()
        self.linkedChanged.emit()
        self.syncNow()

    def _apply_sync(self, report: SyncReport, last_success: datetime | None) -> None:
        self._error = ""
        self._deletion = None
        self._failures = 0
        self._last_success = last_success
        self._open_conflicts = report.conflicts
        self._waiting = 0
        self._next_at = self._clock() + (EVERY_SECONDS if report.finished else 0)
        if report.received:
            self.dataChanged.emit()
            self.titlesChanged.emit(sorted(report.titles))
        self.fillMetadata()

    def _failed(self, name: str, error: Exception) -> None:
        if isinstance(error, MassDeletionError):
            self._error = ""
            self._deletion = error
            return
        if isinstance(error, ServerError):
            self._error = error.code
        elif isinstance(error, BackupFailedError):
            if error.undone:
                self._unlink()
            self._error = "backup"
        else:
            # The message may quote a record, so only its kind is logged.
            log.warning("Eşitleme işi '%s' başarısız: %s", name, type(error).__name__)
            self._error = "local"
        if name == "sync":
            delay = RETRY_SECONDS[min(self._failures, len(RETRY_SECONDS) - 1)]
            self._failures += 1
            self._next_at = self._clock() + delay

    def _unlink(self) -> None:
        self._timer.stop()
        if self._watcher is not None:
            self._watcher.close()
            self._watcher = None
        self._linked = False
        self._address = ""
        self._error = ""
        self._deletion = None
        self._waiting = self._open_conflicts = self._failures = 0
        self._last_success = None
        self._conflicts = []
        self._devices = []
        self.linkedChanged.emit()

    def _show_conflicts(self, items: list) -> None:
        self._open_conflicts = len(items)
        self._conflicts = [
            {
                "key": item.key,
                "field": item.field,
                "title": item.title,
                "local": self._value(item.field, item.local),
                "server": self._value(item.field, item.server),
            }
            for item in items
        ]

    @staticmethod
    def _value(field: str, value: int | str | None) -> str:
        if value in (None, ""):
            return t("server.empty")
        return f"{value} / 10" if field == "rating" else str(value)

    def _device(self, row: dict) -> dict:
        try:
            seen = datetime.fromisoformat(row["last_seen_at"]).astimezone()
            when = describe_day(seen.replace(tzinfo=None), self._now())
        except ValueError:
            when = ""
        return {
            "id": row["id"],
            "name": row["name"],
            "current": bool(row["current"]),
            "seen": t("server.last_seen", when=when) if when else "",
        }

    # Names and posters -------------------------------------------------------

    @Slot()
    def fillMetadata(self) -> None:
        """Complete titles that came from another device, one run at a time."""
        if self._closed or not self._linked or self._fill_running:
            return
        if self._fill_worker is None:
            self._fill_worker = _Worker("izlek-metadata")
        self._fill_running = True
        self._fill_worker.submit(self._run_fill)

    def _run_fill(self) -> None:
        completed = 0
        try:
            due = self._fill.due()
            stored = (self._token_store or TokenStore()).load() if due else None
            if stored is not None:
                completed = self._fill.run(
                    self._client_factory(stored.value),
                    should_stop=lambda: self._closed or not self._linked,
                    progress=self._report_fill,
                )
        except Exception as exc:  # noqa: BLE001 - tried again after the next sync
            log.warning("Başlık bilgileri tamamlanamadı: %s", type(exc).__name__)
        finally:
            # A negative count ends the run on the interface side.
            self._report_fill(-1, completed)

    def _report_fill(self, done: int, total: int) -> None:
        if not self._closed:
            self._filling.emit(done, total)

    @Slot(int, int)
    def _apply_filling(self, done: int, total: int) -> None:
        before = self._fill_state
        if done < 0:
            self._fill_running = False
            self._fill_state = (0, 0)
            refresh = total > 0
        else:
            self._fill_state = (done, total)
            refresh = done // 100 != before[0] // 100
        if refresh:
            self.dataChanged.emit()
        if self._fill_state != before:
            self.changed.emit()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        if self._watcher is not None:
            self._watcher.close()
        deadline = time.monotonic() + CLOSE_SECONDS
        for worker, service in (
            (self._worker, self._link), (self._fill_worker, self._fill),
        ):
            left = max(0.0, deadline - time.monotonic())
            if worker is None or worker.close(left):
                service.close()
