"""Settings card and timers for automatic JSON backups."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QLocale,
    QObject,
    QSettings,
    QTimer,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QDesktopServices

from izlek.i18n import get_locale, t
from izlek.services.auto_backup import (
    DEFAULT_KEEP,
    KEEP_CHOICES,
    AutoBackupService,
    BackupEntry,
    BackupError,
    BackupResult,
    BackupSettings,
)

_ENABLED_KEY = "backup/enabled"
_INTERVAL_KEY = "backup/interval"
_KEEP_KEY = "backup/keep"
_FOLDER_KEY = "backup/folder"
LISTED_BACKUPS = 5
FIRST_CHECK_MS = 60_000
CHECK_EVERY_MS = 60 * 60 * 1000


def _as_bool(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() not in {"0", "false", "no", "off"}
    return default


def _read_settings(settings: QSettings | None) -> BackupSettings:
    if settings is None:
        return BackupSettings()
    enabled = _as_bool(settings.value(_ENABLED_KEY, True), True)
    interval = str(settings.value(_INTERVAL_KEY, "daily") or "daily")
    try:
        keep = int(settings.value(_KEEP_KEY, DEFAULT_KEEP))
    except (TypeError, ValueError):
        keep = DEFAULT_KEEP
    folder_value = str(settings.value(_FOLDER_KEY, "") or "").strip()
    folder = Path(folder_value) if folder_value else None
    if folder is not None and not folder.is_absolute():
        folder = None
    return BackupSettings(enabled, interval, keep, folder).normalized()  # type: ignore[arg-type]


def _locale() -> QLocale:
    return QLocale(get_locale())


def describe_day(moment: datetime, now: datetime) -> str:
    """'bugün 09:12', 'dün 21:40' or '14 Aralık 10:30' in the app's language."""
    clock = moment.strftime("%H:%M")
    days = (moment.date() - now.date()).days
    if days == 0:
        return t("backup.today_at", time=clock)
    if days == -1:
        return t("backup.yesterday_at", time=clock)
    locale = _locale()
    pattern = "d MMMM" if moment.year == now.year else "d MMMM yyyy"
    day = locale.toString(moment.date(), pattern)
    return t("backup.date_at", date=day, time=clock)


def describe_next(moment: datetime, now: datetime) -> str:
    days = (moment.date() - now.date()).days
    if moment <= now + timedelta(minutes=1):
        return t("backup.next_soon")
    if days == 0:
        return t("backup.next_today")
    if days == 1:
        return t("backup.next_tomorrow")
    pattern = "d MMMM" if moment.year == now.year else "d MMMM yyyy"
    return t("backup.next_on", date=_locale().toString(moment.date(), pattern))


class BackupController(QObject):
    """Expose backup choices to QML and run backups off the UI thread."""

    changed = Signal()
    restoreRequested = Signal(str)
    _finished = Signal(int, object, str)

    def __init__(
        self,
        service: AutoBackupService | None = None,
        *,
        settings: QSettings | None = None,
        clock=None,
        start_timers: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service or AutoBackupService()
        self._settings = settings
        self._clock = clock or datetime.now
        self._choice = _read_settings(settings)
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._generation = 0
        self._busy = False
        self._feedback = ""
        self._feedback_kind = "neutral"
        self._status = ""
        self._rows: list[dict] = []
        self._closed = False
        self._finished.connect(self._apply_finished)
        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_EVERY_MS)
        self._timer.timeout.connect(self.checkDue)
        if start_timers:
            QTimer.singleShot(FIRST_CHECK_MS, self, self.checkDue)
            self._timer.start()
        self.refresh()

    # Properties --------------------------------------------------------------

    @Property(bool, notify=changed)
    def enabled(self) -> bool:
        return self._choice.enabled

    @Property(str, notify=changed)
    def interval(self) -> str:
        return self._choice.interval

    @Property(int, notify=changed)
    def keep(self) -> int:
        return self._choice.keep

    @Property("QVariantList", constant=True)
    def keepChoices(self) -> list[int]:
        return list(KEEP_CHOICES)

    @Property(str, notify=changed)
    def folder(self) -> str:
        return str(self._choice.target)

    @Property(bool, notify=changed)
    def customFolder(self) -> bool:
        return self._choice.folder is not None

    @Property(str, notify=changed)
    def statusText(self) -> str:
        return self._status

    @Property("QVariantList", notify=changed)
    def backups(self) -> list[dict]:
        return self._rows

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property(str, notify=changed)
    def feedback(self) -> str:
        return self._feedback

    @Property(str, notify=changed)
    def feedbackKind(self) -> str:
        return self._feedback_kind

    @property
    def current_settings(self) -> BackupSettings:
        return self._choice

    # Choices -----------------------------------------------------------------

    def _store(self, key: str, value: object) -> None:
        if self._settings is not None:
            self._settings.setValue(key, value)
            self._settings.sync()

    @Slot(bool)
    def setEnabled(self, value: bool) -> None:
        if value == self._choice.enabled:
            return
        self._choice = BackupSettings(
            value, self._choice.interval, self._choice.keep, self._choice.folder
        )
        self._store(_ENABLED_KEY, value)
        self.refresh()
        if value:
            self.checkDue()

    @Slot(str)
    def setInterval(self, value: str) -> None:
        if value not in ("daily", "weekly") or value == self._choice.interval:
            return
        self._choice = BackupSettings(
            self._choice.enabled, value, self._choice.keep, self._choice.folder
        )
        self._store(_INTERVAL_KEY, value)
        self.refresh()

    @Slot(int)
    def setKeep(self, value: int) -> None:
        if value not in KEEP_CHOICES or value == self._choice.keep:
            return
        self._choice = BackupSettings(
            self._choice.enabled, self._choice.interval, value, self._choice.folder
        )
        self._store(_KEEP_KEY, value)
        self.refresh()

    @Slot(str)
    def setFolder(self, location: str) -> None:
        url = QUrl(location)
        path = url.toLocalFile() if url.isLocalFile() else location
        if not path.strip():
            return
        folder = Path(path)
        if not folder.is_absolute():
            return
        self._choice = BackupSettings(
            self._choice.enabled, self._choice.interval, self._choice.keep, folder
        )
        self._store(_FOLDER_KEY, str(folder))
        self.refresh()

    @Slot()
    def useDefaultFolder(self) -> None:
        if self._choice.folder is None:
            return
        self._choice = BackupSettings(
            self._choice.enabled, self._choice.interval, self._choice.keep, None
        )
        if self._settings is not None:
            self._settings.remove(_FOLDER_KEY)
            self._settings.sync()
        self.refresh()

    @Slot(result=bool)
    def openFolder(self) -> bool:
        folder = self._choice.target
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            self._set_feedback(t("backup.folder_failed"), "danger")
            return False
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    @Slot(str)
    def restore(self, location: str) -> None:
        """Hand a backup file to the normal import preview."""
        url = QUrl(location)
        path = Path(url.toLocalFile() if url.isLocalFile() else location)
        if path.parent != self._choice.target or not path.is_file():
            return
        self.restoreRequested.emit(QUrl.fromLocalFile(str(path)).toString())

    # Work --------------------------------------------------------------------

    def _set_feedback(self, text: str, kind: str) -> None:
        self._feedback = text
        self._feedback_kind = kind
        self.changed.emit()

    def _row(self, entry: BackupEntry, now: datetime) -> dict:
        parts = []
        if entry.titles is not None:
            parts.append(t("backup.titles", count=entry.titles))
        if entry.lists is not None:
            parts.append(t("backup.lists", count=entry.lists))
        parts.append(_locale().formattedDataSize(entry.size))
        return {
            "url": QUrl.fromLocalFile(str(entry.path)).toString(),
            "name": entry.path.name,
            "when": describe_day(entry.saved_at, now),
            "tag": t("backup.pre_import_tag") if entry.pre_import else "",
            "detail": " · ".join(parts),
        }

    @Slot()
    def refresh(self) -> None:
        now = self._clock()
        try:
            entries = self._service.entries(
                self._choice.target, limit=LISTED_BACKUPS
            )
            last = self._service.last_backup(self._choice)
            upcoming = self._service.next_backup(self._choice)
        except BackupError:
            entries, last, upcoming = [], None, None
        self._rows = [self._row(entry, now) for entry in entries]
        if not self._choice.enabled:
            self._status = t("backup.off")
        elif last is None:
            self._status = t("backup.none_yet")
        else:
            self._status = t(
                "backup.status",
                last=describe_day(last, now),
                next=describe_next(upcoming or now, now),
            )
        self.changed.emit()

    def _submit(self, action: str) -> None:
        if self._busy or self._closed:
            return
        self._generation += 1
        self._busy = True
        self._feedback = ""
        self._feedback_kind = "neutral"
        self.changed.emit()
        self._executor.submit(self._work, self._generation, action, self._choice)

    @Slot()
    def backupNow(self) -> None:
        self._submit("now")

    @Slot()
    def checkDue(self) -> None:
        if not self._choice.enabled or self._busy:
            return
        try:
            due = self._service.is_due(self._choice)
        except BackupError:
            due = False
        if due:
            self._submit("due")

    def _work(self, generation: int, action: str, choice: BackupSettings) -> None:
        try:
            if action == "now":
                result = self._service.backup(choice)
            else:
                result = self._service.backup_if_due(choice)
        except (BackupError, OSError):
            self._finished.emit(generation, None, "failed")
        except Exception:  # noqa: BLE001 - a failed backup must not crash the app
            self._finished.emit(generation, None, "failed")
        else:
            self._finished.emit(generation, result, action)

    @Slot(int, object, str)
    def _apply_finished(
        self, generation: int, result: BackupResult | None, action: str
    ) -> None:
        if generation != self._generation:
            return
        self._busy = False
        if action == "failed":
            self._feedback = t("backup.failed")
            self._feedback_kind = "danger"
        elif action == "now" and result is not None:
            self._feedback = t(
                "backup.done" if result.status == "written" else "backup.unchanged"
            )
            self._feedback_kind = "success"
        self.refresh()

    def backup_before_import(self) -> bool:
        """Run in the import worker; True when a pre-import copy exists."""
        result = self._service.backup_before_import(self._choice)
        return result is not None

    def backup_before_sync(self) -> None:
        """Copy the library before it is joined with a server, or raise."""
        self._service.backup(self._choice, pre_import=True)

    def close(self) -> None:
        self._closed = True
        self._timer.stop()
        self._generation += 1
        self._executor.shutdown(wait=True, cancel_futures=True)
        self._service.close()
