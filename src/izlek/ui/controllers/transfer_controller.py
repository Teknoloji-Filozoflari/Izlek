"""Asynchronous import/export workflow for the Settings page."""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication
from sqlalchemy.exc import SQLAlchemyError

from izlek.i18n import t
from izlek.security.token_store import TokenStore
from izlek.services.imdb_import import ImdbOptions, tmdb_resolver_factory
from izlek.services.transfer import (
    TransferCancelled,
    TransferError,
    TransferService,
)
from izlek.ui.controllers.messages import file_operation_failed


def _stored_token(store: TokenStore) -> str | None:
    try:
        stored = store.load()
    except (OSError, UnicodeError):
        return None
    return stored.value if stored else None


def _default_service(store: TokenStore | None = None) -> TransferService:
    tokens = store or TokenStore()
    return TransferService(
        imdb_resolver_factory=tmdb_resolver_factory(lambda: _stored_token(tokens))
    )


def _local_path(value: str) -> Path:
    url = QUrl(value)
    path = url.toLocalFile() if url.isLocalFile() else value
    if not path.strip():
        raise TransferError("Dosya konumu seçilmedi")
    return Path(path)


class TransferController(QObject):
    """Validate, preview and transfer local data outside the UI thread."""

    changed = Signal()
    dataImported = Signal()
    progressChanged = Signal()
    _finished = Signal(int, str, object, str)
    _progressed = Signal(int, int, int)

    def __init__(
        self,
        service: TransferService | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service or _default_service()
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._generation = 0
        self._busy = False
        self._feedback = ""
        self._feedback_kind = "neutral"
        self._preview: dict = {}
        self._import_path: Path | None = None
        self._before_import: Callable[[], bool] | None = None
        self._progress_done = 0
        self._progress_total = 0
        self._cancel = threading.Event()
        self._imdb_destination = "planned"
        self._imdb_list_name = ""
        self._finished.connect(self._apply_finished)
        self._progressed.connect(self._apply_progress)

    def set_before_import(self, hook: Callable[[], bool] | None) -> None:
        """Run ``hook`` in the worker before each import (automatic backup).

        It returns True when a copy was kept; an exception stops the import.
        """
        self._before_import = hook

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property(str, notify=changed)
    def feedback(self) -> str:
        return self._feedback

    @Property(str, notify=changed)
    def feedbackKind(self) -> str:
        return self._feedback_kind

    @Property("QVariantMap", notify=changed)
    def preview(self) -> dict:
        return self._preview

    @Property(int, notify=progressChanged)
    def progressDone(self) -> int:
        return self._progress_done

    @Property(int, notify=progressChanged)
    def progressTotal(self) -> int:
        return self._progress_total

    @Property(str, notify=changed)
    def imdbDestination(self) -> str:
        return self._imdb_destination

    @Property(str, notify=changed)
    def imdbListName(self) -> str:
        return self._imdb_list_name

    @Slot(str)
    def setImdbDestination(self, value: str) -> None:
        if value not in ("planned", "list") or value == self._imdb_destination:
            return
        self._imdb_destination = value
        self.changed.emit()

    @Slot(str)
    def setImdbListName(self, value: str) -> None:
        cleaned = value.strip()[:200]
        if cleaned == self._imdb_list_name:
            return
        self._imdb_list_name = cleaned
        self.changed.emit()

    @Slot()
    def cancel(self) -> None:
        """Stop a running IMDb matching step; finished lookups stay cached."""
        if self._busy:
            self._cancel.set()

    @Slot()
    def clearPreview(self) -> None:
        if self._busy:
            return
        self._preview = {}
        self._import_path = None
        self._feedback = ""
        self._feedback_kind = "neutral"
        self.changed.emit()

    @Slot(result=bool)
    def copyUnmatched(self) -> bool:
        titles = self._preview.get("unmatched_titles") or []
        clipboard = QGuiApplication.clipboard()
        if not titles or clipboard is None:
            return False
        clipboard.setText("\n".join(str(title) for title in titles))
        return True

    def _imdb_options(self) -> ImdbOptions:
        return ImdbOptions(
            destination="list" if self._imdb_destination == "list" else "planned",
            list_name=self._imdb_list_name or None,
        )

    def _set_progress(self, done: int, total: int) -> None:
        if (done, total) == (self._progress_done, self._progress_total):
            return
        self._progress_done = done
        self._progress_total = total
        self.progressChanged.emit()

    @Slot(int, int, int)
    def _apply_progress(self, generation: int, done: int, total: int) -> None:
        if generation == self._generation and self._busy:
            self._set_progress(done, total)

    def _submit(self, action: str, path: Path) -> None:
        if self._busy:
            return
        self._generation += 1
        generation = self._generation
        self._busy = True
        self._feedback = ""
        self._feedback_kind = "neutral"
        self._cancel.clear()
        self._set_progress(0, 0)
        self.changed.emit()
        self._executor.submit(self._work, generation, action, path)

    @Slot(str)
    def exportTo(self, location: str) -> None:
        try:
            path = _local_path(location)
        except TransferError as exc:
            self._feedback = str(exc)
            self._feedback_kind = "danger"
            self.changed.emit()
            return
        self._submit("export", path)

    @Slot(str)
    def previewImport(self, location: str) -> None:
        if self._busy:
            return
        try:
            path = _local_path(location)
        except TransferError as exc:
            self._feedback = str(exc)
            self._feedback_kind = "danger"
            self.changed.emit()
            return
        self._preview = {}
        self._import_path = path
        self._imdb_destination = "planned"
        self._imdb_list_name = ""
        self._submit("preview", path)

    @Slot()
    def importSelected(self) -> None:
        if self._import_path is None or not self._preview:
            self._feedback = t("transfer.need_file")
            self._feedback_kind = "danger"
            self.changed.emit()
            return
        self._submit("import", self._import_path)

    def _work(self, generation: int, action: str, path: Path) -> None:
        def progress(done: int, total: int) -> None:
            self._progressed.emit(generation, done, total)

        long_step = {
            "imdb_options": self._imdb_options(),
            "progress": progress,
            "cancelled": self._cancel.is_set,
        }
        try:
            if action == "export":
                result = self._service.export_file(path)
            elif action == "preview":
                result = self._service.preview_file(path, **long_step)
            else:
                backed_up = False
                if self._before_import is not None:
                    try:
                        backed_up = bool(self._before_import())
                    except Exception:  # noqa: BLE001 - never import without it
                        raise TransferError(t("backup.pre_import_failed")) from None
                result = {
                    **self._service.import_file(path, **long_step),
                    "backed_up": backed_up,
                }
        except TransferCancelled:
            self._finished.emit(generation, action, {}, "cancelled")
        except TransferError as exc:
            self._finished.emit(generation, action, {}, str(exc))
        except (OSError, SQLAlchemyError, ValueError, KeyError, OverflowError):
            self._finished.emit(generation, action, {}, file_operation_failed())
        else:
            self._finished.emit(generation, action, result, "")

    @Slot(int, str, object, str)
    def _apply_finished(
        self, generation: int, action: str, result: dict, error: str
    ) -> None:
        if generation != self._generation:
            return
        self._busy = False
        self._set_progress(0, 0)
        if error == "cancelled":
            self._feedback = t("transfer.imdb_cancelled")
            self._feedback_kind = "neutral"
            if action == "preview":
                self._preview = {}
                self._import_path = None
            self.changed.emit()
            return
        if error:
            self._feedback = error
            self._feedback_kind = "danger"
            if action == "preview":
                self._preview = {}
                self._import_path = None
            self.changed.emit()
            return
        if action == "preview":
            self._preview = result
            self._feedback = t("transfer.validated")
        elif action == "export":
            self._feedback = t("transfer.exported")
        else:
            skipped = int(result.get("metadata_skipped") or 0)
            if "imdb_titles" in result:
                unmatched = int(result.get("imdb_unmatched") or 0)
                self._feedback = (
                    t(
                        "transfer.imdb_imported_with_unmatched",
                        count=result["imdb_titles"],
                        unmatched=unmatched,
                    )
                    if unmatched
                    else t("transfer.imdb_imported", count=result["imdb_titles"])
                )
            elif skipped:
                self._feedback = t("transfer.imported_with_skip", count=skipped)
            else:
                self._feedback = t("transfer.imported")
            if result.get("backed_up"):
                self._feedback += " " + t("backup.pre_import_done")
            self._preview = {}
            self._import_path = None
            self.dataImported.emit()
        self._feedback_kind = "success"
        self.changed.emit()

    def close(self) -> None:
        self._cancel.set()
        self._generation += 1
        self._executor.shutdown(wait=True, cancel_futures=True)
        self._service.close()
