"""Nonblocking local film and TV library bridge for QML."""

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from sqlalchemy.exc import SQLAlchemyError

from izlek.db.models import MediaType, TrackingStatus
from izlek.security.token_store import TokenStore
from izlek.services.favorites import FavoritesService
from izlek.services.image_service import ImageService
from izlek.services.library_common import SORT_CUSTOM, SORT_OPTIONS
from izlek.services.library_filters import LibraryFilters
from izlek.services.library_order import LibraryOrderService
from izlek.services.movie_library import MovieLibraryService
from izlek.services.personal_media import PersonalMediaService
from izlek.services.tv_library import TvLibraryService
from izlek.tmdb.client import TmdbClient
from izlek.ui.controllers.messages import local_data_unavailable


class LibraryController(QObject):
    """Keep database reads and poster cache work outside the UI thread."""

    changed = Signal()
    itemsChanged = Signal()
    posterAvailable = Signal(int, str)
    _loaded = Signal(int, object, object, object, object, str)
    _poster_ready = Signal(int, int, str)
    _favorite_saved = Signal(int, str)
    _order_saved = Signal(str)
    _batch_saved = Signal(int, str)
    bulkCompleted = Signal(int)
    libraryChanged = Signal()

    def __init__(
        self,
        service: MovieLibraryService | TvLibraryService,
        images: ImageService | None = None,
        store: TokenStore | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._images = images
        self._retired_images: list[ImageService] = []
        self._own_images = images is None
        self._store = store or TokenStore()
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._write_executor = ThreadPoolExecutor(max_workers=1)
        self._closed = False
        self._reordering = False
        self._generation = 0
        self._status = TrackingStatus.PLANNED
        self._sort_by = SORT_CUSTOM
        self._items: list[dict] = []
        self._favorites: list[dict] = []
        self._in_progress: list[dict] = []
        self._stats: dict[str, int] = {}
        self._poster_paths: dict[int, str] = {}
        self._poster_urls: dict[int, tuple[str, str]] = {}
        self._poster_requested: set[int] = set()
        self._poster_futures: set[Future] = set()
        self._load_future: Future | None = None
        self._busy = False
        self._error = ""
        self._filters = LibraryFilters()
        self._genres: list[str] = []
        self._lists: list[dict] = []
        self._batch_busy = False
        self._loaded.connect(self._apply_loaded)
        self._poster_ready.connect(self._apply_poster)
        self._favorite_saved.connect(self._apply_favorite_saved)
        self._order_saved.connect(self._apply_order_saved)
        self._batch_saved.connect(self._apply_batch_saved)

    @Property(bool, notify=changed)
    def filtersActive(self) -> bool:
        return self._filters.active

    @Property("QVariantMap", notify=changed)
    def filterValues(self) -> dict:
        return asdict(self._filters)

    @Property("QStringList", notify=changed)
    def genres(self) -> list[str]:
        return self._genres

    @Property("QVariantList", notify=changed)
    def availableLists(self) -> list[dict]:
        return self._lists

    @Property(bool, notify=changed)
    def batchBusy(self) -> bool:
        return self._batch_busy

    @Slot("QVariantMap")
    def applyFilters(self, values: dict) -> None:
        try:
            self._filters = LibraryFilters.parse(values)
        except (ValueError, TypeError):
            self._error = "Filtre aralıklarını kontrol edin."
            self.changed.emit()
            return
        self.refresh()

    @Slot("QVariantList", str, int)
    def batchApply(self, ids: list, action: str, list_id: int) -> None:
        if self._closed or self._batch_busy or self._busy or not ids:
            return
        try:
            selected = [int(item_id) for item_id in ids]
        except (TypeError, ValueError):
            return
        self._batch_busy = True
        self._error = ""
        self.changed.emit()
        self._write_executor.submit(self._save_batch, selected, action, list_id)

    def _save_batch(self, ids: list[int], action: str, list_id: int) -> None:
        try:
            kind = "movie" if isinstance(self._service, MovieLibraryService) else "tv"
            count = PersonalMediaService(self._service._sessions()).batch(
                kind, ids, action, list_id
            )
        except (OSError, ValueError, LookupError, SQLAlchemyError) as exc:
            message = (
                str(exc)
                if isinstance(exc, (ValueError, LookupError))
                else local_data_unavailable()
            )
            self._batch_saved.emit(0, message)
        else:
            self._batch_saved.emit(count, "")

    @Slot(int, str)
    def _apply_batch_saved(self, count: int, error: str) -> None:
        if self._closed:
            return
        self._batch_busy = False
        if error:
            self._error = error
            self.changed.emit()
        else:
            self.bulkCompleted.emit(count)
            self.libraryChanged.emit()
            self.refresh()

    @Property(bool, notify=changed)
    def reordering(self) -> bool:
        return self._reordering

    @Slot(int, int)
    def reorderMedia(self, source: int, target: int) -> None:
        if (
            self._closed
            or self._busy
            or self._reordering
            or source == target
            or self._filters.active
            or self._batch_busy
        ):
            return
        displayed = [item["tmdb_id"] for item in self._items]
        if source not in displayed or target not in displayed:
            return
        self._reordering = True
        self._error = ""
        self.changed.emit()
        self._write_executor.submit(self._save_order, source, target, displayed)

    def _save_order(self, source: int, target: int, displayed: list[int]) -> None:
        try:
            kind = (
                MediaType.MOVIE
                if isinstance(self._service, MovieLibraryService)
                else MediaType.TV
            )
            LibraryOrderService(self._service._sessions()).move(
                kind, source, target, displayed
            )
        except (OSError, ValueError, LookupError, SQLAlchemyError):
            self._order_saved.emit(local_data_unavailable())
        else:
            self._order_saved.emit("")

    @Slot(str)
    def _apply_order_saved(self, error: str) -> None:
        if self._closed:
            return
        self._reordering = False
        if error:
            self._error = error
            self.changed.emit()
        else:
            self._sort_by = SORT_CUSTOM
            self.refresh()

    @Property("QVariantList", notify=itemsChanged)
    def items(self) -> list[dict]:
        return self._items

    @Property("QVariantList", notify=itemsChanged)
    def favorites(self) -> list[dict]:
        return self._favorites

    @Property("QVariantList", notify=itemsChanged)
    def inProgress(self) -> list[dict]:
        """Movies marked İzleniyor, newest first, independent of grid filters."""
        return self._in_progress

    @Property("QVariantMap", notify=changed)
    def stats(self) -> dict[str, int]:
        return self._stats

    @Property(str, notify=changed)
    def status(self) -> str:
        return self._status.value

    @Property(str, notify=changed)
    def sortBy(self) -> str:
        return self._sort_by

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Slot(str)
    def setStatus(self, status: str) -> None:
        if status not in TrackingStatus._value2member_map_ or status == self._status:
            return
        self._status = TrackingStatus(status)
        self.refresh()

    @Slot(str)
    def setSort(self, sort_by: str) -> None:
        if sort_by not in SORT_OPTIONS or sort_by == self._sort_by:
            return
        self._sort_by = sort_by
        self.refresh()

    @Slot()
    def refresh(self) -> None:
        if self._closed:
            return
        self._generation += 1
        if self._load_future is not None:
            self._load_future.cancel()
        for future in tuple(self._poster_futures):
            future.cancel()
        self._poster_futures.clear()
        self._poster_requested.clear()
        generation = self._generation
        self._busy = True
        self._error = ""
        self.changed.emit()
        self._load_future = self._executor.submit(
            self._load, generation, self._status, self._sort_by, self._filters
        )

    @Slot(int, bool)
    def setFavorite(self, tmdb_id: int, favorite: bool) -> None:
        """Save a card action in the same local database as this library."""
        self._executor.submit(self._save_favorite, tmdb_id, favorite)

    def _save_favorite(self, tmdb_id: int, favorite: bool) -> None:
        try:
            kind = "movie" if isinstance(self._service, MovieLibraryService) else "tv"
            FavoritesService(self._service._sessions()).set_favorite(
                kind, tmdb_id, favorite
            )
        except (OSError, ValueError, LookupError, SQLAlchemyError):
            self._favorite_saved.emit(tmdb_id, local_data_unavailable())
        else:
            self._favorite_saved.emit(tmdb_id, "")

    @Slot(int, str)
    def _apply_favorite_saved(self, tmdb_id: int, error: str) -> None:
        if error:
            self._error = error
            self.changed.emit()
        else:
            self.refresh()

    def _load(
        self,
        generation: int,
        status: TrackingStatus,
        sort_by: str,
        filters: LibraryFilters,
    ) -> None:
        try:
            if self._images is None:
                self._reset_images()
            snapshot = self._service.snapshot(None, sort_by, filters=filters)
            options = {
                "genres": snapshot.genres,
                "lists": PersonalMediaService(self._service._sessions()).lists(),
                "in_progress": [
                    asdict(item) for item in getattr(snapshot, "in_progress", [])
                ],
            }
        except (OSError, ValueError, SQLAlchemyError):
            self._loaded.emit(generation, [], [], {}, {}, local_data_unavailable())
        else:
            self._loaded.emit(
                generation,
                [asdict(item) for item in snapshot.items],
                [asdict(item) for item in snapshot.favorites],
                snapshot.stats,
                options,
                "",
            )

    @Slot(int, object, object, object, object, str)
    def _apply_loaded(
        self,
        generation: int,
        items: list[dict],
        favorites: list[dict],
        stats: dict[str, int],
        options: dict,
        error: str,
    ) -> None:
        if generation != self._generation:
            return
        self._busy = False
        self._error = error
        if error:
            self.changed.emit()
            return

        def with_poster(item: dict) -> dict:
            path, url = self._poster_urls.get(item["tmdb_id"], ("", ""))
            return {
                **item,
                "poster": url if path == item["poster_path"] else "",
            }

        next_items = [with_poster(item) for item in items]
        next_favorites = [with_poster(item) for item in favorites]
        next_in_progress = [
            with_poster(item) for item in options.get("in_progress", [])
        ]
        model_changed = (
            next_items != self._items
            or next_favorites != self._favorites
            or next_in_progress != self._in_progress
        )
        self._items = next_items
        self._favorites = next_favorites
        self._in_progress = next_in_progress
        self._stats = stats
        self._genres = options.get("genres", [])
        self._lists = options.get("lists", [])
        self._poster_paths = {
            item["tmdb_id"]: item["poster_path"]
            for item in self._items + self._favorites + self._in_progress
        }
        self.changed.emit()
        if model_changed or any(not item["poster"] for item in self._items):
            self.itemsChanged.emit()

    def _reset_images(self) -> None:
        if self._own_images and self._images is not None:
            self._retired_images.append(self._images)
            self._images.close()
            self._images = None
        if self._own_images:
            try:
                stored = self._store.load()
            except (OSError, UnicodeError):
                stored = None
            self._images = ImageService(
                TmdbClient(token=stored.value if stored else None)
            )

    @Slot()
    def refresh_token(self) -> None:
        self._executor.submit(self._reset_images)
        self.refresh()

    @Slot()
    def cancelPending(self) -> None:
        """Cancel queued page work and invalidate late image/database results."""
        self._generation += 1
        if self._load_future is not None:
            self._load_future.cancel()
            self._load_future = None
        for future in tuple(self._poster_futures):
            future.cancel()
        self._poster_futures.clear()
        self._poster_requested.clear()
        self._busy = False
        self.changed.emit()

    @Slot(int)
    def requestPoster(self, tmdb_id: int) -> None:
        """Load only thumbnails requested by instantiated QML delegates."""
        if (
            self._images is None
            or tmdb_id in self._poster_requested
            or tmdb_id not in self._poster_paths
            or self._poster_urls.get(tmdb_id, (None, ""))[0]
            == self._poster_paths.get(tmdb_id)
        ):
            return
        self._poster_requested.add(tmdb_id)
        generation = self._generation
        assert self._images is not None
        future = self._images.poster(self._poster_paths[tmdb_id])
        self._poster_futures.add(future)

        def finished(done: Future) -> None:
            self._poster_futures.discard(done)
            if done.cancelled():
                return
            try:
                path = done.result()
            except (OSError, ValueError):
                return
            self._poster_ready.emit(
                generation, tmdb_id, QUrl.fromLocalFile(str(path)).toString()
            )

        future.add_done_callback(finished)

    @Slot(int, int, str)
    def _apply_poster(self, generation: int, tmdb_id: int, url: str) -> None:
        if generation != self._generation or tmdb_id not in self._poster_paths:
            return
        if not url.endswith("-placeholder.svg"):
            self._poster_urls[tmdb_id] = (self._poster_paths[tmdb_id], url)
        for item in self._items:
            if item["tmdb_id"] == tmdb_id:
                item["poster"] = url
                break
        for item in self._favorites:
            if item["tmdb_id"] == tmdb_id:
                item["poster"] = url
                break
        for item in self._in_progress:
            if item["tmdb_id"] == tmdb_id:
                item["poster"] = url
                break
        self.posterAvailable.emit(tmdb_id, url)

    def close(self) -> None:
        self._closed = True
        self.cancelPending()
        # Edits still waiting are saved before closing.
        self._executor.shutdown(wait=True)
        self._write_executor.shutdown(wait=True)
        if self._own_images and self._images is not None:
            self._images.close()
        for images in self._retired_images:
            images.close()
        self._retired_images.clear()
        self._service.close()
