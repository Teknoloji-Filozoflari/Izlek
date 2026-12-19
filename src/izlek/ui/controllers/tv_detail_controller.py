"""Nonblocking TV detail and episode progress bridge for QML."""

from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices
from sqlalchemy.exc import SQLAlchemyError

from izlek.i18n import t
from izlek.metadata.registry import MetadataClientRegistry
from izlek.metadata.settings import MetadataSettings
from izlek.security.token_store import TokenStore
from izlek.services.image_service import ImageService
from izlek.services.tv_detail import USER_STATE_KEYS, TvDetailService
from izlek.tmdb.client import NetworkError, TmdbClient, TMDbError
from izlek.ui.controllers.episode_models import (
    EpisodeFilterModel,
    EpisodeListModel,
    summarize,
)
from izlek.ui.controllers.messages import metadata_expired, network_unavailable


def _url(path: Path) -> str:
    return QUrl.fromLocalFile(str(path)).toString()


ALL_SEASONS = -2
# Other pages re-read the library after episode marks. Waiting for a short
# pause lets several quick marks cost one refresh instead of one per click.
_LIBRARY_REFRESH_DELAY_MS = 700
_ERRORS = (TMDbError, OSError, ValueError, LookupError, KeyError, SQLAlchemyError)


def _split(detail: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    user = {key: detail[key] for key in USER_STATE_KEYS if key in detail}
    rest = {key: value for key, value in detail.items() if key not in USER_STATE_KEYS}
    return rest, user


class TvDetailController(QObject):
    """Expose TV detail and local progress while keeping I/O off the UI thread.

    Episode marks update one row of :attr:`episodeModel` at once and save in
    the background, so several episodes can be marked in a row without waiting.
    Show details (cast, images, providers) and the user's own state (progress,
    status, lists) have separate change signals: a mark never rebuilds the
    rest of the page.
    """

    changed = Signal()
    detailChanged = Signal()
    userStateChanged = Signal()
    episodesChanged = Signal()
    libraryChanged = Signal()
    _loaded = Signal(int, object, str)
    _seasonLoaded = Signal(int, int, object, str)
    _saved = Signal(int, int, object, str)
    _episodeSaved = Signal(int, int, object, object, bool)
    _imageReady = Signal(int, int, str, int, str)

    def __init__(
        self,
        service: TvDetailService | None = None,
        images: ImageService | None = None,
        store: TokenStore | None = None,
        metadata_settings: MetadataSettings | None = None,
        metadata_registry: MetadataClientRegistry | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._store = store or TokenStore()
        self._metadata_settings = metadata_settings or MetadataSettings()
        self._metadata_registry = metadata_registry
        self._service = service or TvDetailService(
            TmdbClient(),
            watch_region=lambda: self._metadata_settings.watch_provider_region,
            metadata_registry=self._metadata_registry,
        )
        self._images = images
        self._retired_images: list[ImageService] = []
        self._own_images = images is None
        self._executor = ThreadPoolExecutor(max_workers=2)
        self._write_executor = ThreadPoolExecutor(max_workers=1)
        self._closed = False
        self._futures: set[Future] = set()
        self._generation = 0
        self._season_generation = 0
        self._detail: dict[str, Any] = {}
        self._model = EpisodeListModel(self)
        self._filter = EpisodeFilterModel(self._model, self)
        self._summary: dict[str, Any] = summarize([])
        self._season_cache: dict[int, list[dict[str, Any]]] = {}
        # The user's latest marks on this page, laid over any list read from
        # the database while their save may still be on its way.
        self._local_marks: dict[tuple[int, int, str], bool] = {}
        self._state_version = 0
        self._write_serial = 0
        self._latest_state_serial = 0
        self._pending_writes = 0
        self._selected_season = -1
        self._showing_all = False
        self._busy = False
        self._season_busy = False
        self._saving = False
        self._error = ""
        self._season_error = ""
        self._feedback = ""
        self._library_timer = QTimer(self)
        self._library_timer.setSingleShot(True)
        self._library_timer.setInterval(_LIBRARY_REFRESH_DELAY_MS)
        self._library_timer.timeout.connect(self._library_refresh_due)
        self._loaded.connect(self._apply_loaded)
        self._seasonLoaded.connect(self._apply_season)
        self._saved.connect(self._apply_saved)
        self._episodeSaved.connect(self._apply_episode_saved)
        self._imageReady.connect(self._apply_image)
        if service is None:
            self.refresh_token()

    @Property("QVariantMap", notify=detailChanged)
    def detail(self) -> dict[str, Any]:
        return self._detail

    @Property("QVariantMap", notify=userStateChanged)
    def userState(self) -> dict[str, Any]:
        detail = self._detail
        return {key: detail[key] for key in USER_STATE_KEYS if key in detail}

    @Property("QVariantList", notify=episodesChanged)
    def episodes(self) -> list[dict[str, Any]]:
        return self._model.items()

    @Property(QObject, constant=True)
    def episodeModel(self) -> QObject:
        return self._filter

    @Property("QVariantMap", notify=episodesChanged)
    def episodeSummary(self) -> dict[str, Any]:
        return self._summary

    @Property(int, notify=changed)
    def selectedSeason(self) -> int:
        return self._selected_season

    @Property(bool, notify=changed)
    def showingAllSeasons(self) -> bool:
        return self._showing_all

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property(bool, notify=changed)
    def seasonBusy(self) -> bool:
        return self._season_busy

    @Property(bool, notify=changed)
    def saving(self) -> bool:
        return self._saving

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(str, notify=changed)
    def seasonError(self) -> str:
        return self._season_error

    @Property(str, notify=changed)
    def feedback(self) -> str:
        return self._feedback

    @Slot()
    def refresh_token(self) -> None:
        try:
            stored = self._store.load()
        except (OSError, UnicodeError):
            stored = None
        if self._own_images and self._images is not None:
            old = self._images
            self._retired_images.append(old)
            self._submit_future(old.close)
            self._images = None
        self._service.client = TmdbClient(token=stored.value if stored else None)

    # -- state helpers -------------------------------------------------------

    def _set_detail(self, detail: dict[str, Any]) -> None:
        """Replace the detail, signalling only the half that really changed."""
        old_rest, old_user = _split(self._detail)
        new_rest, new_user = _split(detail)
        self._detail = detail
        if new_rest != old_rest:
            self.detailChanged.emit()
        if new_user != old_user:
            self.userStateChanged.emit()

    def _merge_user_state(self, state: dict[str, Any] | None) -> None:
        if state and self._detail:
            self._set_detail({**self._detail, **state})

    def _view_key(self) -> int:
        return ALL_SEASONS if self._showing_all else self._selected_season

    def _episodes_updated(self) -> None:
        self._summary = summarize(self._model.items())
        self.episodesChanged.emit()

    def _overlay(self, episodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self._local_marks:
            return episodes
        result = []
        for item in episodes:
            season = item.get("season", self._selected_season)
            number = item.get("number")
            changes = {
                field: value
                for (mark_season, mark_number, field), value in (
                    self._local_marks.items()
                )
                if mark_season == season and mark_number == number
            }
            result.append({**item, **changes} if changes else item)
        return result

    def _store_episodes(self, key: int, episodes: list[dict[str, Any]]) -> None:
        episodes = self._overlay(episodes)
        self._season_cache[key] = episodes
        if key == self._view_key():
            self._model.set_items(episodes)
            self._episodes_updated()

    def _apply_mark(self, season: int, number: int, field: str, value: bool) -> None:
        for entries in self._season_cache.values():
            for position, item in enumerate(entries):
                if (
                    item.get("season", season) == season
                    and item.get("number") == number
                ):
                    entries[position] = {**item, field: value}
        if self._model.update_item(season, number, **{field: value}):
            self._episodes_updated()

    def _adjust_counts(self, season: int, delta: int) -> None:
        if not self._detail:
            return
        seasons = [
            {**entry, "watchedCount": max(0, entry.get("watchedCount", 0) + delta)}
            if entry.get("number") == season
            else entry
            for entry in self._detail.get("seasons", [])
        ]
        state: dict[str, Any] = {"seasons": seasons}
        if season > 0:
            for key in ("watchedRegularEpisodeCount", "watchedEpisodeCount"):
                state[key] = max(0, int(self._detail.get(key, 0) or 0) + delta)
        self._merge_user_state(state)

    def _schedule_library_refresh(self) -> None:
        self._library_timer.start()

    @Slot()
    def _library_refresh_due(self) -> None:
        if self._closed:
            return
        if self._pending_writes > 0:
            self._library_timer.start()
            return
        self.libraryChanged.emit()

    def _flush_library_refresh(self) -> None:
        if self._library_timer.isActive():
            self._library_timer.stop()
            self.libraryChanged.emit()

    # -- loading -------------------------------------------------------------

    @Slot(int)
    def loadTv(self, tv_id: int) -> None:
        self._cancel_futures()
        self._generation += 1
        generation = self._generation
        self._season_generation += 1
        self._detail = {}
        self._season_cache = {}
        self._local_marks = {}
        self._model.set_items([])
        self._filter.setMode(0)
        self._filter.setSearch("")
        self._selected_season = -1
        self._showing_all = False
        self._busy = True
        self._season_busy = False
        self._saving = False
        self._error = ""
        self._season_error = ""
        self._feedback = ""
        self.detailChanged.emit()
        self.userStateChanged.emit()
        self._episodes_updated()
        self.changed.emit()
        self._submit_future(self._load, generation, tv_id)

    def _submit_future(self, function, *args) -> Future:
        future = self._executor.submit(function, *args)
        self._futures.add(future)
        future.add_done_callback(self._futures.discard)
        return future

    def _cancel_futures(self) -> None:
        for future in tuple(self._futures):
            future.cancel()
        self._futures.clear()

    @Slot()
    def cancelPending(self) -> None:
        """Invalidate detail/season work when its page is no longer visible."""
        self._generation += 1
        self._season_generation += 1
        self._cancel_futures()
        self._busy = False
        self._season_busy = False
        self._saving = False
        self.changed.emit()
        if self._pending_writes == 0:
            self._flush_library_refresh()

    def _load(self, generation: int, tv_id: int) -> None:
        try:
            cached = self._service.cached(tv_id)
        except (OSError, ValueError, LookupError, KeyError, SQLAlchemyError):
            cached = None
        if cached is not None:
            notice = (
                metadata_expired() if cached.get("metadataExpired") else ""
            )
            self._loaded.emit(generation, cached, notice)
        try:
            if cached is not None and not self._service.needs_refresh(tv_id):
                return
            detail = self._service.load(tv_id)
        except NetworkError:
            if cached is None:
                self._loaded.emit(
                    generation,
                    {},
                    network_unavailable(),
                )
            elif cached.get("metadataExpired"):
                self._loaded.emit(generation, cached, metadata_expired())
        except _ERRORS:
            if cached is None:
                self._loaded.emit(generation, {}, "Dizi bilgisi yüklenemedi.")
            elif cached.get("metadataExpired"):
                self._loaded.emit(generation, cached, metadata_expired())
        else:
            if detail != cached:
                self._loaded.emit(generation, detail, "")

    @Slot(int, object, str)
    def _apply_loaded(
        self, generation: int, detail: dict[str, Any], error: str
    ) -> None:
        if generation != self._generation:
            return
        self._busy = False
        self._error = error
        if detail:
            if self._images is None:
                self._images = ImageService(self._service.client)
            poster = _url(self._images.poster(None).result())
            backdrop = _url(self._images.backdrop(None).result())
            keep = {
                role: self._detail.get(role)
                for role in ("poster", "backdrop")
                if self._detail.get("id") == detail.get("id") and self._detail.get(role)
            }
            self._set_detail(
                {
                    **detail,
                    "poster": keep.get("poster", poster),
                    "backdrop": keep.get("backdrop", backdrop),
                    "cast": [{**item, "poster": ""} for item in detail.get("cast", [])],
                    "similar": [
                        {**item, "poster": poster} for item in detail["similar"]
                    ],
                    "recommendations": [
                        {**item, "poster": poster} for item in detail["recommendations"]
                    ],
                }
            )
            self._schedule_image(
                generation,
                -1,
                "poster",
                -1,
                self._images.poster(detail["posterPath"], "detail"),
            )
            self._schedule_image(
                generation,
                -1,
                "backdrop",
                -1,
                self._images.backdrop(detail["backdropPath"]),
            )
            for index, item in enumerate(detail.get("cast", [])):
                self._schedule_image(
                    generation, -1, "cast", index,
                    self._images.profile(item.get("profilePath")),
                )
            for role in ("recommendations",):
                for index, item in enumerate(detail[role]):
                    self._schedule_image(
                        generation,
                        -1,
                        role,
                        index,
                        self._images.poster(item["posterPath"]),
                    )
        else:
            self._set_detail({})
        self.changed.emit()
        if detail and detail["seasons"]:
            if self._showing_all or any(
                item["number"] == self._selected_season for item in detail["seasons"]
            ):
                return
            regular = next(
                (item for item in detail["seasons"] if item["number"] > 0),
                detail["seasons"][0],
            )
            self.selectSeason(regular["number"])

    @Slot(int)
    def selectSeason(self, season_number: int) -> None:
        if not self._detail or not any(
            item["number"] == season_number
            for item in self._detail.get("seasons", [])
        ):
            return
        self._open_view(season_number)

    @Slot()
    def selectAllSeasons(self) -> None:
        if not self._detail or not self._detail.get("seasons"):
            return
        self._open_view(ALL_SEASONS)

    def _open_view(self, key: int) -> None:
        self._season_generation += 1
        serial = self._season_generation
        self._showing_all = key == ALL_SEASONS
        if not self._showing_all:
            self._selected_season = key
        known = self._season_cache.get(key)
        self._model.set_items(self._overlay(known) if known is not None else [])
        self._episodes_updated()
        self._season_busy = known is None
        self._season_error = ""
        self.changed.emit()
        self._submit_future(
            self._load_season,
            self._generation,
            serial,
            self._detail["id"],
            key,
            self._state_version,
            False,
        )

    def _reread_view(self) -> None:
        """Read the shown episodes and counts again from the database only."""
        if self._closed or not self._detail:
            return
        self._submit_future(
            self._load_season,
            self._generation,
            self._season_generation,
            self._detail["id"],
            self._view_key(),
            self._state_version,
            True,
        )

    def _load_season(
        self,
        generation: int,
        serial: int,
        tv_id: int,
        season_number: int,
        version: int = 0,
        local_only: bool = False,
    ) -> None:
        if season_number == ALL_SEASONS:
            self._load_all_seasons(generation, serial, tv_id, version, local_only)
            return

        def publish(payload: dict[str, Any], error: str = "") -> None:
            self._seasonLoaded.emit(
                generation, serial, {**payload, "version": version}, error
            )

        try:
            cached = self._service.cached_season(tv_id, season_number)
            complete = cached is not None and self._service.has_cached_season(
                tv_id, season_number
            )
        except _ERRORS:
            # A locked or unreadable cache must still release the loading state.
            publish({}, "Sezon yüklenemedi.")
            return
        if local_only:
            try:
                state = self._service.user_state(tv_id)
            except _ERRORS:
                state = None
            publish({"key": season_number, "episodes": cached or [], "state": state})
            return
        published = False
        try:
            if complete:
                publish({"key": season_number, "episodes": cached})
                published = True
                if not self._service.season_needs_refresh(tv_id, season_number):
                    return
            episodes = self._service.load_season(tv_id, season_number)
            state = self._service.user_state(tv_id)
        except NetworkError:
            if not published:
                publish({}, network_unavailable())
        except _ERRORS:
            if not published:
                publish({}, "Sezon yüklenemedi.")
        else:
            if not published or episodes != cached:
                publish({"key": season_number, "episodes": episodes, "state": state})

    def _load_all_seasons(
        self,
        generation: int,
        serial: int,
        tv_id: int,
        version: int,
        local_only: bool,
    ) -> None:
        def publish(payload: dict[str, Any], error: str = "") -> None:
            self._seasonLoaded.emit(
                generation, serial, {**payload, "version": version}, error
            )

        try:
            state = self._service.user_state(tv_id) or {}
        except _ERRORS:
            state = {}
        # Regular seasons in order, specials last.
        numbers = sorted(
            (entry["number"] for entry in state.get("seasons", [])),
            key=lambda number: (number <= 0, number),
        )
        collected: dict[int, list[dict[str, Any]]] = {}
        stale: list[int] = []
        try:
            for number in numbers:
                cached = self._service.cached_season(tv_id, number)
                if cached is not None and self._service.has_cached_season(
                    tv_id, number
                ):
                    collected[number] = cached
                    if not local_only and self._service.season_needs_refresh(
                        tv_id, number
                    ):
                        stale.append(number)
                elif not local_only:
                    stale.append(number)
        except _ERRORS:
            pass

        def combined() -> list[dict[str, Any]]:
            return [item for number in numbers for item in collected.get(number, [])]

        if local_only:
            publish({"key": ALL_SEASONS, "episodes": combined(), "state": state})
            return
        published = bool(collected)
        if published:
            publish({"key": ALL_SEASONS, "episodes": combined()})
        changed = False
        failure = ""
        for number in stale:
            if serial != self._season_generation:
                return
            try:
                episodes = self._service.load_season(tv_id, number)
            except NetworkError:
                failure = network_unavailable()
                continue
            except _ERRORS:
                failure = "Sezon yüklenemedi."
                continue
            if episodes != collected.get(number):
                collected[number] = episodes
                changed = True
        if not collected:
            publish({}, failure or "Sezon yüklenemedi.")
            return
        if changed or not published:
            try:
                state = self._service.user_state(tv_id) or state
            except _ERRORS:
                pass
            publish({"key": ALL_SEASONS, "episodes": combined(), "state": state})

    @Slot(int, int, object, str)
    def _apply_season(
        self, generation: int, serial: int, payload: dict[str, Any], error: str
    ) -> None:
        if generation != self._generation:
            return
        key = payload.get("key")
        episodes = payload.get("episodes")
        current = serial == self._season_generation
        fresh = payload.get("version", self._state_version) == self._state_version
        if not current:
            # A list for a tab the user already left is still worth keeping.
            if key is not None and episodes is not None and fresh:
                self._season_cache[key] = self._overlay(episodes)
            return
        self._season_busy = False
        self._season_error = error
        if fresh:
            self._merge_user_state(payload.get("state"))
        if key is not None and episodes is not None:
            self._store_episodes(key, episodes)
        self.changed.emit()
        if not fresh:
            # A mark was saved while this list was read: read it once more.
            self._reread_view()

    # -- images --------------------------------------------------------------

    def _schedule_image(
        self,
        generation: int,
        season_generation: int,
        role: str,
        index: int,
        future: Future[Path],
    ) -> None:
        self._futures.add(future)

        def finished(done: Future[Path]) -> None:
            self._futures.discard(done)
            if done.cancelled():
                return
            try:
                url = _url(done.result())
            except (OSError, ValueError):
                return
            self._imageReady.emit(generation, season_generation, role, index, url)

        future.add_done_callback(finished)

    @Slot(int, int, str, int, str)
    def _apply_image(
        self, generation: int, season_generation: int, role: str, index: int, url: str
    ) -> None:
        if generation != self._generation:
            return
        if role in ("poster", "backdrop"):
            self._set_detail({**self._detail, role: url})
        else:
            entries = list(self._detail.get(role, []))
            if index >= len(entries):
                return
            entries[index] = {**entries[index], "poster": url}
            self._set_detail({**self._detail, role: entries})

    # -- episode marks -------------------------------------------------------

    @Slot(int, bool)
    def setEpisodeWatched(self, episode_number: int, watched: bool) -> None:
        self.markEpisode(self._selected_season, episode_number, watched)

    @Slot(int, int, bool)
    def markEpisode(
        self, season_number: int, episode_number: int, watched: bool
    ) -> None:
        self._episode_write(season_number, episode_number, "watched", watched)

    @Slot(int, int, bool)
    def setEpisodeFavorite(
        self, season_number: int, episode_number: int, favorite: bool
    ) -> None:
        self._episode_write(season_number, episode_number, "favorite", favorite)

    def _episode_write(self, season: int, number: int, field: str, value: bool) -> None:
        if self._closed or not self._detail or self._saving:
            return
        value = bool(value)
        current = self._model.find(season, number)
        if current is None or current[field] == value:
            return
        self._local_marks[(season, number, field)] = value
        self._apply_mark(season, number, field, value)
        if field == "watched":
            self._adjust_counts(season, 1 if value else -1)
        self._state_version += 1
        self._write_serial += 1
        serial = self._write_serial
        if field == "watched":
            self._latest_state_serial = serial
        self._pending_writes += 1
        self._write_executor.submit(
            self._write_episode,
            self._generation,
            serial,
            self._detail["id"],
            season,
            number,
            field,
            value,
        )

    def _write_episode(
        self,
        generation: int,
        serial: int,
        tv_id: int,
        season: int,
        number: int,
        field: str,
        value: bool,
    ) -> None:
        mark = (season, number, field, value)
        try:
            if field == "watched":
                self._service.set_episode_watched(tv_id, season, number, value)
                state = self._service.user_state(tv_id)
            else:
                self._service.set_episode_favorite(tv_id, season, number, value)
                state = None
        except _ERRORS:
            self._episodeSaved.emit(generation, serial, mark, None, False)
        else:
            self._episodeSaved.emit(generation, serial, mark, state, True)

    @Slot(int, int, object, object, bool)
    def _apply_episode_saved(
        self,
        generation: int,
        serial: int,
        mark: tuple[int, int, str, bool],
        state: dict[str, Any] | None,
        ok: bool,
    ) -> None:
        if self._closed:
            return
        self._pending_writes = max(0, self._pending_writes - 1)
        self._state_version += 1
        if generation != self._generation:
            if ok:
                self._schedule_library_refresh()
            return
        season, number, field, value = mark
        if not ok:
            if self._local_marks.get((season, number, field)) == value:
                del self._local_marks[(season, number, field)]
            self._feedback = "Değişiklik kaydedilemedi."
            self.changed.emit()
            self._reread_view()
            return
        if state is not None and serial == self._latest_state_serial:
            self._merge_user_state(state)
        self._schedule_library_refresh()

    # -- other writes --------------------------------------------------------

    @Slot(bool)
    def setSeasonWatched(self, watched: bool) -> None:
        if self._showing_all:
            return
        self._submit("season", self._selected_season, watched)

    @Slot(bool)
    def setSeriesWatched(self, watched: bool) -> None:
        self._submit("series", None, watched)

    @Slot(str)
    def setStatus(self, status: str) -> None:
        if status in ("PLANNED", "WATCHING", "WATCHED"):
            self._submit("status", status, None)

    @Slot(bool)
    def setFavorite(self, favorite: bool) -> None:
        self._submit("favorite", favorite, None)

    @Slot()
    def removeFromLibrary(self) -> None:
        self._submit("status", None, None)

    @Slot(str)
    def addToList(self, name: str) -> None:
        self._submit("list", name, None)

    def _submit(self, action: str, value: Any, watched: bool | None) -> None:
        if self._closed or not self._detail or self._saving or self._season_busy:
            return
        self._saving = True
        self._feedback = ""
        self._state_version += 1
        self._write_serial += 1
        self._latest_state_serial = self._write_serial
        self._pending_writes += 1
        self.changed.emit()
        # Keep accepted progress/status writes independent of page cancellation.
        self._write_executor.submit(
            self._save,
            self._generation,
            self._write_serial,
            self._detail["id"],
            action,
            value,
            watched,
            self._selected_season,
            self._view_key(),
        )

    def _read_view(self, tv_id: int, key: int) -> list[dict[str, Any]]:
        if key != ALL_SEASONS:
            return self._service.cached_season(tv_id, key) or []
        state = self._service.user_state(tv_id) or {}
        numbers = sorted(
            (entry["number"] for entry in state.get("seasons", [])),
            key=lambda number: (number <= 0, number),
        )
        return [
            item
            for number in numbers
            for item in self._service.cached_season(tv_id, number) or []
        ]

    def _save(
        self,
        generation: int,
        serial: int,
        tv_id: int,
        action: str,
        value: Any,
        watched: bool | None,
        selected: int,
        view: int,
    ) -> None:
        try:
            episodes = None
            if action == "episode":
                self._service.set_episode_watched(tv_id, selected, value, bool(watched))
            elif action == "season":
                self._service.set_bulk_watched(tv_id, selected, bool(watched))
            elif action == "series":
                self._service.set_bulk_watched(tv_id, None, bool(watched))
            elif action == "status":
                self._service.set_status(tv_id, value)
            elif action == "list":
                self._service.add_to_list(tv_id, value)
            else:
                self._service.set_favorite(tv_id, bool(value))
            if action in ("episode", "season", "series"):
                episodes = self._read_view(tv_id, view)
            state = self._service.user_state(tv_id) or {}
        except _ERRORS:
            self._saved.emit(generation, serial, {}, "Değişiklik kaydedilemedi.")
        else:
            self._saved.emit(
                generation,
                serial,
                {"state": state, "episodes": episodes, "key": view, "action": action},
                t("detail.saved"),
            )

    @Slot(int, int, object, str)
    def _apply_saved(
        self,
        generation: int,
        serial: int,
        payload: dict[str, Any],
        feedback: str,
    ) -> None:
        if self._closed:
            return
        self._pending_writes = max(0, self._pending_writes - 1)
        self._state_version += 1
        if generation != self._generation:
            if payload:
                self._library_timer.stop()
                self.libraryChanged.emit()
            return
        self._saving = False
        self._feedback = feedback
        if payload:
            if serial == self._latest_state_serial:
                self._merge_user_state(payload.get("state"))
            if payload.get("episodes") is not None:
                # Bulk marks are now the saved truth for every episode.
                self._local_marks = {
                    key: value
                    for key, value in self._local_marks.items()
                    if key[2] != "watched"
                }
                shown = self._view_key()
                self._season_cache = {
                    key: entries
                    for key, entries in self._season_cache.items()
                    if payload.get("action") == "season"
                    and key not in (ALL_SEASONS, payload["key"])
                }
                if payload["key"] == shown:
                    self._store_episodes(shown, payload["episodes"])
                else:
                    self._reread_view()
        self.changed.emit()
        if payload:
            self._library_timer.stop()
            self.libraryChanged.emit()

    @Slot()
    def openTrailer(self) -> None:
        url = self._detail.get("trailerUrl", "")
        if url.startswith("https://www.youtube.com/watch?v="):
            QDesktopServices.openUrl(QUrl(url))

    @Slot()
    def openProviderLink(self) -> None:
        """Open only TMDb's provider link returned for the configured region."""
        url = self._detail.get("providerLink", "")
        if url.startswith("https://www.themoviedb.org/"):
            QDesktopServices.openUrl(QUrl(url))

    def close(self) -> None:
        self._closed = True
        self._library_timer.stop()
        self._generation += 1
        self._season_generation += 1
        self._cancel_futures()
        self._executor.shutdown(wait=True, cancel_futures=True)
        self._write_executor.shutdown(wait=True)
        if self._own_images and self._images is not None:
            self._images.close()
        for images in self._retired_images:
            images.close()
        self._retired_images.clear()
        self._service.close()
