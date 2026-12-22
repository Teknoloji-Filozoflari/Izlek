"""Nonblocking bridge from series and universe progress to the Series page."""

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from sqlalchemy.exc import SQLAlchemyError

from izlek.i18n import t
from izlek.security.token_store import TokenStore
from izlek.services.custom_lists import CustomListsService
from izlek.services.franchises import (
    ORDER_CUSTOM,
    ORDER_RELEASE,
    ORDER_STORY,
    STATE_ACTIVE,
    STATE_DONE,
    STATE_NEW,
    Franchise,
    FranchiseService,
    Overview,
    Part,
)
from izlek.services.image_service import ImageService
from izlek.tmdb.client import AuthenticationError, NetworkError, TmdbClient
from izlek.ui.controllers.messages import local_data_unavailable, network_unavailable

SERIES_FILTERS = ("active", "new", "done", "all")
_FILTER_STATE = {"active": STATE_ACTIVE, "new": STATE_NEW, "done": STATE_DONE}
_LOCAL_ERRORS = (OSError, ValueError, LookupError, SQLAlchemyError)


def date_text(value: date) -> str:
    return t(
        "franchises.date",
        day=value.day,
        month=t(f"awards.month.{value.month}"),
        year=value.year,
    )


def franchise_name(item: Franchise) -> str:
    if item.universe_id:
        key = f"franchises.universe.{item.universe_id}"
        name = t(key)
        if name != key:
            return name
    return item.name or item.universe_id


def next_line(item: Franchise, order: str = ORDER_RELEASE) -> str:
    part = item.next_part(order)
    if part is None:
        return t("franchises.all_watched")
    if part.upcoming:
        when = date_text(part.release) if part.release else t("franchises.soon")
        key = "new_coming" if item.state == STATE_DONE else "coming"
        return t(f"franchises.{key}", title=part.title, date=when)
    return t("franchises.next", title=part.title)


class FranchisesController(QObject):
    """Show saved progress at once, then fill missing TMDb data in the background."""

    changed = Signal()
    overviewChanged = Signal()
    detailChanged = Signal()
    listsChanged = Signal()
    _loaded = Signal(int, object, str)
    _refreshing = Signal(int, bool)
    _image_ready = Signal(int, str, str)

    def __init__(
        self,
        service: FranchiseService | None = None,
        store: TokenStore | None = None,
        images: ImageService | None = None,
        client_factory=None,
        lists: CustomListsService | None = None,
        today=None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service or FranchiseService()
        self._lists = lists
        self._store = store or TokenStore()
        self._images = images
        self._own_images = images is None
        self._retired_images: list[ImageService] = []
        self._client_factory = client_factory or (
            lambda token: TmdbClient(token=token)
        )
        self._today = today or date.today
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._future: Future | None = None
        self._image_futures: set[Future] = set()
        self._generation = 0
        self._closed = False
        self._overview = Overview((), ())
        self._custom_lists: list[dict] = []
        self._posters: dict[str, str] = {}
        self._filter = "active"
        self._detail_key = ""
        self._order = ORDER_RELEASE
        self._hide_watched = False
        self._busy = False
        self._refreshing_now = False
        self._error = ""
        self._loaded.connect(self._apply_loaded)
        self._refreshing.connect(self._apply_refreshing)
        self._image_ready.connect(self._apply_image)

    # Properties ----------------------------------------------------------

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property(bool, notify=changed)
    def refreshing(self) -> bool:
        return self._refreshing_now

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(str, notify=changed)
    def seriesFilter(self) -> str:
        return self._filter

    @Property(int, notify=overviewChanged)
    def pendingMovies(self) -> int:
        return self._overview.pending_movies

    @Property(str, notify=overviewChanged)
    def pendingText(self) -> str:
        count = self._overview.pending_movies
        return t("franchises.pending", count=count) if count else ""

    @Property("QVariantMap", notify=overviewChanged)
    def filterCounts(self) -> dict:
        counts = {name: 0 for name in SERIES_FILTERS}
        for item in self._overview.series:
            counts["all"] += 1
            for name, state in _FILTER_STATE.items():
                if item.state == state:
                    counts[name] += 1
        return counts

    @Property("QVariantList", notify=overviewChanged)
    def series(self) -> list[dict]:
        wanted = _FILTER_STATE.get(self._filter)
        return [
            self._card(item)
            for item in self._overview.series
            if wanted is None or item.state == wanted
        ]

    @Property("QVariantList", notify=overviewChanged)
    def universes(self) -> list[dict]:
        return [self._card(item) for item in self._overview.universes]

    @Property("QVariantList", notify=overviewChanged)
    def customLists(self) -> list[dict]:
        return self._custom_lists

    @Property(str, notify=detailChanged)
    def detailKey(self) -> str:
        return self._detail_key

    @Property("QVariantMap", notify=detailChanged)
    def detail(self) -> dict:
        item = self._find(self._detail_key)
        if item is None:
            return {}
        order = self._effective_order(item)
        parts = item.ordered(order)
        upcoming = item.next_part(order)
        rows = [
            self._row(index, part, part is upcoming)
            for index, part in enumerate(parts, start=1)
            if not (self._hide_watched and part.watched)
        ]
        orders = []
        if item.story is not None:
            orders = [
                {"value": ORDER_RELEASE, "label": t("franchises.order.release")},
                {"value": ORDER_STORY, "label": t("franchises.order.story")},
            ]
        note = ""
        if item.group == "custom":
            note = t("franchises.custom_note")
        elif order == ORDER_STORY and item.approximate:
            note = t("franchises.story_note")
        return {
            **self._card(item),
            "order": order,
            "orders": orders,
            "hideWatched": self._hide_watched,
            "note": note,
            "rows": rows,
        }

    # Presentation ----------------------------------------------------------

    def _find(self, key: str) -> Franchise | None:
        for item in (*self._overview.series, *self._overview.universes):
            if item.key == key:
                return item
        return None

    def _effective_order(self, item: Franchise) -> str:
        if item.group == "custom":
            return ORDER_CUSTOM
        if self._order == ORDER_STORY and item.story is not None:
            return ORDER_STORY
        return ORDER_RELEASE

    def _poster(self, path: str | None) -> str:
        return self._posters.get(path or "", "")

    def _card(self, item: Franchise) -> dict:
        total = item.total
        watched = item.watched_count
        upcoming = item.next_part()
        released = item.released or item.parts
        return {
            "key": item.key,
            "group": item.group,
            "name": franchise_name(item),
            "count": len(item.parts),
            "watched": watched,
            "total": total,
            "progress": watched / total if total else 0.0,
            "progressText": t("franchises.progress", watched=watched, total=total),
            "countText": t("franchises.count", count=len(item.parts)),
            "state": item.state,
            "upcomingCount": len(item.upcoming),
            "nextLine": next_line(item),
            "nextId": upcoming.tmdb_id if upcoming else 0,
            "nextKind": upcoming.kind if upcoming else "",
            "posters": [self._poster(part.poster_path) for part in released[:5]],
            "approximate": item.approximate,
        }

    def _row(self, index: int, part: Part, is_next: bool) -> dict:
        if part.upcoming:
            when = date_text(part.release) if part.release else t("franchises.soon")
            meta = t("franchises.row_coming", date=when)
        else:
            meta = str(part.year or "")
        kind_label = t(
            "franchises.kind.movie" if part.kind == "movie" else "franchises.kind.tv"
        )
        return {
            "index": index,
            "kind": part.kind,
            "kindLabel": kind_label,
            "tmdbId": part.tmdb_id,
            "title": part.title,
            "meta": meta,
            "poster": self._poster(part.poster_path),
            "posterPath": part.poster_path or "",
            "releaseDate": part.release.isoformat() if part.release else "",
            "watched": part.watched,
            "upcoming": part.upcoming,
            "isNext": is_next,
            "resolved": part.resolved,
            "canCheck": part.kind == "movie" and part.resolved and not part.upcoming,
        }

    # Slots -----------------------------------------------------------------

    @Slot()
    def refresh(self) -> None:
        """Show saved data now; ask TMDb only for what is missing or old."""
        self._start(force=False)

    @Slot()
    def reload(self) -> None:
        self._start(force=False, remote=False)

    @Slot()
    def refreshRemote(self) -> None:
        self._start(force=True)

    @Slot(str)
    def setSeriesFilter(self, value: str) -> None:
        if value not in SERIES_FILTERS or value == self._filter:
            return
        self._filter = value
        self.changed.emit()
        self.overviewChanged.emit()

    @Slot(str)
    def openDetail(self, key: str) -> None:
        self._detail_key = key
        self._hide_watched = False
        self.detailChanged.emit()
        self._request_posters(self._generation)

    @Slot()
    def closeDetail(self) -> None:
        self._detail_key = ""
        self.detailChanged.emit()

    @Slot(str)
    def setOrder(self, value: str) -> None:
        if value not in (ORDER_RELEASE, ORDER_STORY) or value == self._order:
            return
        self._order = value
        self.detailChanged.emit()

    @Slot(bool)
    def setHideWatched(self, value: bool) -> None:
        if value == self._hide_watched:
            return
        self._hide_watched = value
        self.detailChanged.emit()

    @Slot(str, int, bool)
    def setWatched(self, kind: str, tmdb_id: int, watched: bool) -> None:
        fallback = {}
        item = self._find(self._detail_key)
        if item is not None:
            for part in item.parts:
                if part.kind == kind and part.tmdb_id == tmdb_id:
                    fallback = {
                        "title": part.title,
                        "poster_path": part.poster_path,
                        "release_date": (
                            part.release.isoformat() if part.release else ""
                        ),
                    }
        self._write(
            lambda: self._service.set_watched(kind, tmdb_id, watched, fallback)
        )

    @Slot(str)
    def createUniverse(self, name: str) -> None:
        def work() -> None:
            if self._lists is None:
                self._lists = CustomListsService(self._service._sessions())
            list_id = self._lists.create(name)
            self._service.set_universe(list_id, True)
            self.listsChanged.emit()

        self._write(work)

    @Slot(int, bool)
    def setListUniverse(self, list_id: int, flag: bool) -> None:
        self._write(lambda: self._service.set_universe(list_id, flag))

    @Slot()
    def refresh_token(self) -> None:
        self._executor.submit(self._reset_images)

    @Slot()
    def refresh_locale(self) -> None:
        """New titles come with the next visit; show saved ones in the new language."""
        self.changed.emit()
        self._start(force=False, remote=False)

    @Slot()
    def cancelPending(self) -> None:
        self._generation += 1
        self._cancel_futures()
        self._busy = False
        self._refreshing_now = False
        self.changed.emit()

    # Work ------------------------------------------------------------------

    def _write(self, action) -> None:
        if self._closed:
            return
        self._generation += 1
        generation = self._generation
        self._error = ""
        self._busy = True
        self.changed.emit()

        def work() -> None:
            try:
                action()
            except ValueError as exc:
                message = str(exc) or local_data_unavailable()
                self._loaded.emit(generation, None, message)
                return
            except _LOCAL_ERRORS:
                self._loaded.emit(generation, None, local_data_unavailable())
                return
            self._read_and_emit(generation, "done")

        # Not kept in _future: refreshing or leaving must not drop what the user did.
        self._executor.submit(work)

    def _start(self, *, force: bool, remote: bool = True) -> None:
        if self._closed:
            return
        self._generation += 1
        self._cancel_futures()
        generation = self._generation
        self._busy = True
        self._error = ""
        self.changed.emit()
        self._future = self._executor.submit(self._work, generation, force, remote)

    def _cancel_futures(self) -> None:
        if self._future is not None:
            self._future.cancel()
            self._future = None
        for future in tuple(self._image_futures):
            future.cancel()
        self._image_futures.clear()

    def _token(self) -> str | None:
        try:
            stored = self._store.load()
        except (OSError, UnicodeError):
            stored = None
        return stored.value if stored else None

    def _reset_images(self) -> None:
        if not self._own_images:
            return
        if self._images is not None:
            self._retired_images.append(self._images)
            self._images.close()
        self._images = ImageService(TmdbClient(token=self._token()))

    def _read(self) -> tuple[Overview, list[dict]]:
        return (
            self._service.overview(today=self._today()),
            self._service.custom_lists(),
        )

    def _read_and_emit(self, generation: int, status: str) -> bool:
        try:
            data = self._read()
        except _LOCAL_ERRORS:
            self._loaded.emit(generation, None, local_data_unavailable())
            return False
        self._loaded.emit(generation, data, status)
        return True

    def _work(self, generation: int, force: bool, remote: bool) -> None:
        due = remote and (force or self._service.needs_sync())
        if not self._read_and_emit(generation, "" if due else "done"):
            return
        if self._images is None:
            self._reset_images()
        if not due:
            return
        token = self._token()
        if not token:
            status = t("errors.token_missing") if force else "done"
            self._loaded.emit(generation, None, status)
            return
        self._refreshing.emit(generation, True)
        status = "done"
        try:
            self._service.sync(
                self._client_factory(token),
                force=force,
                should_stop=lambda: generation != self._generation or self._closed,
            )
        except NetworkError:
            status = network_unavailable()
        except AuthenticationError:
            status = t("franchises.token_invalid")
        except _LOCAL_ERRORS:
            status = local_data_unavailable()
        self._read_and_emit(generation, status)

    @Slot(int, bool)
    def _apply_refreshing(self, generation: int, value: bool) -> None:
        if generation != self._generation:
            return
        self._refreshing_now = value
        self.changed.emit()

    @Slot(int, object, str)
    def _apply_loaded(self, generation: int, data, status: str) -> None:
        """``status`` is "" while more work follows, "done" when finished,
        otherwise an error message that ends the work."""
        if generation != self._generation:
            return
        if status:
            self._busy = False
            self._refreshing_now = False
            self._error = "" if status == "done" else status
        if data is not None:
            self._overview, self._custom_lists = data
            if self._detail_key and self._find(self._detail_key) is None:
                self._detail_key = ""
            self.overviewChanged.emit()
            self.detailChanged.emit()
            self._request_posters(generation)
        self.changed.emit()

    def _wanted_posters(self) -> set[str]:
        wanted: set[str] = set()
        for item in (*self._overview.series, *self._overview.universes):
            released = item.released or item.parts
            wanted.update(part.poster_path for part in released[:5] if part.poster_path)
        detail = self._find(self._detail_key)
        if detail is not None:
            wanted.update(part.poster_path for part in detail.parts if part.poster_path)
        return {path for path in wanted if path not in self._posters}

    def _request_posters(self, generation: int) -> None:
        if self._images is None:
            return
        for path in self._wanted_posters():
            future = self._images.poster(path)
            self._image_futures.add(future)
            future.add_done_callback(
                lambda done, p=path: self._image_done(done, generation, p)
            )

    def _image_done(self, future: Future, generation: int, path: str) -> None:
        self._image_futures.discard(future)
        if future.cancelled():
            return
        try:
            result = future.result()
        except (OSError, ValueError):
            return
        self._image_ready.emit(
            generation, path, QUrl.fromLocalFile(str(result)).toString()
        )

    @Slot(int, str, str)
    def _apply_image(self, generation: int, path: str, url: str) -> None:
        if self._closed or url.endswith("-placeholder.svg"):
            return
        self._posters[path] = url
        self.overviewChanged.emit()
        self.detailChanged.emit()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.cancelPending()
        # Edits still waiting are saved before closing.
        self._executor.shutdown(wait=True)
        if self._own_images and self._images is not None:
            self._images.close()
        for images in self._retired_images:
            images.close()
        self._retired_images.clear()
        if self._lists is not None:
            self._lists.close()
        self._service.close()
