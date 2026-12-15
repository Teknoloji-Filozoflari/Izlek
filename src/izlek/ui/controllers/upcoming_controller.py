"""Nonblocking bridge from the upcoming episodes schedule to its page."""

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, date

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from sqlalchemy.exc import SQLAlchemyError

from izlek.i18n import t
from izlek.metadata.catalog import normalize_watch_region
from izlek.metadata.settings import MetadataSettings
from izlek.security.token_store import TokenStore
from izlek.services.image_service import ImageService
from izlek.services.upcoming_episodes import (
    RANGE_CHOICES,
    UpcomingEpisode,
    UpcomingEpisodesService,
    UpcomingSchedule,
)
from izlek.tmdb.client import AuthenticationError, NetworkError, TmdbClient
from izlek.ui.controllers.messages import local_data_unavailable, network_unavailable


def day_label(value: date, today: date) -> str:
    offset = (value - today).days
    if offset == 0:
        return t("upcoming.today")
    if offset == 1:
        return t("upcoming.tomorrow")
    return t(f"upcoming.weekday.{value.weekday()}")


def date_text(value: date) -> str:
    return t("upcoming.date", day=value.day, month=t(f"awards.month.{value.month}"))


def when_text(value: date, today: date) -> str:
    """Short phrase for the summary tile: today, tomorrow or in N days."""
    offset = (value - today).days
    if offset <= 1:
        return day_label(value, today)
    return t("upcoming.in_days", count=offset)


class UpcomingController(QObject):
    """Load the schedule offline, then check TMDb once a day in the background."""

    changed = Signal()
    scheduleChanged = Signal()
    _loaded = Signal(int, object, str)
    _refreshing = Signal(int, bool)
    _image_ready = Signal(int, str, str)

    def __init__(
        self,
        service: UpcomingEpisodesService | None = None,
        store: TokenStore | None = None,
        images: ImageService | None = None,
        metadata_settings: MetadataSettings | None = None,
        client_factory=None,
        today=None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service or UpcomingEpisodesService()
        self._store = store or TokenStore()
        self._images = images
        self._own_images = images is None
        self._retired_images: list[ImageService] = []
        self._metadata_settings = metadata_settings or MetadataSettings()
        self._client_factory = client_factory or (
            lambda token: TmdbClient(token=token)
        )
        self._today = today or date.today
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._future: Future | None = None
        self._image_futures: set[Future] = set()
        self._generation = 0
        self._closed = False
        self._schedule = UpcomingSchedule([], [], None)
        self._posters: dict[str, str] = {}
        self._range_days = 30
        self._include_planned = False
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

    @Property(int, notify=changed)
    def rangeDays(self) -> int:
        return self._range_days

    @Property("QVariantList", constant=True)
    def rangeChoices(self) -> list[int]:
        return list(RANGE_CHOICES)

    @Property(bool, notify=changed)
    def includePlanned(self) -> bool:
        return self._include_planned

    @Property(str, notify=scheduleChanged)
    def checkedText(self) -> str:
        checked = self._schedule.checked_at
        if checked is None:
            return t("upcoming.never_checked")
        local = checked.replace(tzinfo=UTC).astimezone()
        return t(
            "upcoming.checked",
            date=date_text(local.date()),
            time=local.strftime("%H:%M"),
        )

    @Property("QVariantList", notify=scheduleChanged)
    def days(self) -> list[dict]:
        today = self._today()
        groups: list[dict] = []
        for episode in self._schedule.episodes:
            if not groups or groups[-1]["date"] != episode.air_date.isoformat():
                groups.append(
                    {
                        "date": episode.air_date.isoformat(),
                        "label": day_label(episode.air_date, today),
                        "dateText": date_text(episode.air_date),
                        "isToday": episode.days_until == 0,
                        "episodes": [],
                    }
                )
            groups[-1]["episodes"].append(self._episode_row(episode))
        return groups

    @Property("QVariantList", notify=scheduleChanged)
    def announced(self) -> list[dict]:
        return [
            {
                "tmdbId": show.tmdb_id,
                "title": show.title,
                "detail": (
                    t("upcoming.season_coming", season=show.season_number)
                    if show.season_number
                    else t("upcoming.more_coming")
                ),
            }
            for show in self._schedule.announced
        ]

    @Property("QVariantMap", notify=scheduleChanged)
    def summary(self) -> dict:
        episodes = self._schedule.episodes
        first = episodes[0] if episodes else None
        return {
            "episodes": len(episodes),
            "shows": len({episode.tmdb_id for episode in episodes}),
            "nextTitle": first.title if first else "",
            "nextWhen": when_text(first.air_date, self._today()) if first else "",
        }

    def _episode_row(self, episode: UpcomingEpisode) -> dict:
        badges = []
        if episode.premiere:
            badges.append(
                {
                    "kind": "premiere",
                    "text": t("upcoming.badge.premiere", season=episode.season_number),
                }
            )
        if episode.finale:
            badges.append({"kind": "finale", "text": t("upcoming.badge.finale")})
        if episode.behind:
            badges.append(
                {
                    "kind": "behind",
                    "text": t("upcoming.badge.behind", count=episode.behind),
                }
            )
        if not episode.started:
            badges.append({"kind": "new", "text": t("upcoming.badge.not_started")})
        line = t(
            "upcoming.episode_line",
            season=episode.season_number,
            episode=episode.episode_number,
        )
        if episode.episode_title:
            line = f"{line} · {episode.episode_title}"
        return {
            "tmdbId": episode.tmdb_id,
            "title": episode.title,
            "poster": self._posters.get(episode.poster_path, ""),
            "seasonNumber": episode.season_number,
            "episodeNumber": episode.episode_number,
            "episodeLine": line,
            "provider": episode.provider,
            "badges": badges,
        }

    # Slots ---------------------------------------------------------------

    @Slot()
    def refresh(self) -> None:
        """Show saved data now; ask TMDb only when the daily check is due."""
        self._start(force=False)

    @Slot()
    def reload(self) -> None:
        """Re-read saved data only, after a library or progress change."""
        self._start(force=False, remote=False)

    @Slot()
    def refreshRemote(self) -> None:
        """The page's refresh button: always ask TMDb."""
        self._start(force=True)

    @Slot(int)
    def setRangeDays(self, days: int) -> None:
        if days not in RANGE_CHOICES or days == self._range_days:
            return
        self._range_days = days
        self.changed.emit()
        self._start(force=False, remote=False)

    @Slot(bool)
    def setIncludePlanned(self, value: bool) -> None:
        if value == self._include_planned:
            return
        self._include_planned = value
        self.changed.emit()
        self._start(force=False)

    @Slot()
    def refresh_token(self) -> None:
        self._executor.submit(self._reset_images)

    @Slot()
    def refresh_locale(self) -> None:
        self.changed.emit()
        self.scheduleChanged.emit()

    @Slot()
    def cancelPending(self) -> None:
        self._generation += 1
        self._cancel_futures()
        self._busy = False
        self._refreshing_now = False
        self.changed.emit()

    # Work ----------------------------------------------------------------

    def _start(self, *, force: bool, remote: bool = True) -> None:
        if self._closed:
            return
        self._generation += 1
        self._cancel_futures()
        generation = self._generation
        self._busy = True
        self._error = ""
        self.changed.emit()
        self._future = self._executor.submit(
            self._work,
            generation,
            self._range_days,
            self._include_planned,
            force,
            remote,
        )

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

    def _read(self, days: int, include_planned: bool) -> UpcomingSchedule:
        region = normalize_watch_region(self._metadata_settings.watch_provider_region)
        return self._service.schedule(
            days=days,
            include_planned=include_planned,
            today=self._today(),
            region=region,
        )

    def _work(
        self,
        generation: int,
        days: int,
        include_planned: bool,
        force: bool,
        remote: bool,
    ) -> None:
        try:
            schedule = self._read(days, include_planned)
        except (OSError, ValueError, SQLAlchemyError):
            self._loaded.emit(generation, None, local_data_unavailable())
            return
        if self._images is None and (schedule.episodes or schedule.announced):
            self._reset_images()
        due = remote and (
            force or self._service.needs_refresh(include_planned=include_planned)
        )
        self._loaded.emit(generation, schedule, "" if due else "done")
        if not due:
            return
        token = self._token()
        if not token:
            if force:
                self._loaded.emit(generation, None, t("errors.token_missing"))
            else:
                self._loaded.emit(generation, None, "done")
            return
        self._refreshing.emit(generation, True)
        error = "done"
        try:
            self._service.refresh(
                self._client_factory(token),
                include_planned=include_planned,
                force=force,
                should_stop=lambda: generation != self._generation or self._closed,
            )
        except NetworkError:
            error = network_unavailable()
        except AuthenticationError:
            error = t("upcoming.token_invalid")
        except (OSError, ValueError, SQLAlchemyError):
            error = local_data_unavailable()
        try:
            schedule = self._read(days, include_planned)
        except (OSError, ValueError, SQLAlchemyError):
            self._loaded.emit(generation, None, local_data_unavailable())
            return
        self._loaded.emit(generation, schedule, error)

    @Slot(int, bool)
    def _apply_refreshing(self, generation: int, value: bool) -> None:
        if generation != self._generation:
            return
        self._refreshing_now = value
        self.changed.emit()

    @Slot(int, object, str)
    def _apply_loaded(
        self, generation: int, schedule: UpcomingSchedule | None, status: str
    ) -> None:
        """``status`` is "" while more work follows, "done" when finished,
        otherwise an error message that ends the work."""
        if generation != self._generation:
            return
        if status:
            self._busy = False
            self._refreshing_now = False
            self._error = "" if status == "done" else status
        if schedule is not None:
            self._schedule = schedule
            self.scheduleChanged.emit()
            self._request_posters(generation)
        self.changed.emit()

    def _request_posters(self, generation: int) -> None:
        if self._images is None:
            return
        wanted = {
            episode.poster_path
            for episode in self._schedule.episodes
            if episode.poster_path and episode.poster_path not in self._posters
        }
        for path in wanted:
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
        self.scheduleChanged.emit()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.cancelPending()
        self._executor.shutdown(wait=True, cancel_futures=True)
        if self._own_images and self._images is not None:
            self._images.close()
        for images in self._retired_images:
            images.close()
        self._retired_images.clear()
        self._service.close()

