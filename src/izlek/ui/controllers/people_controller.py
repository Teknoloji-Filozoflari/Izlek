"""Nonblocking bridge from followed actors and directors to the People page."""

from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from sqlalchemy.exc import SQLAlchemyError

from izlek.i18n import t
from izlek.security.token_store import TokenStore
from izlek.services.image_service import ImageService
from izlek.services.people_follow import (
    NEWS_AHEAD,
    ROLES,
    FollowedPeopleService,
    NewsItem,
    PeopleOverview,
    Person,
    Suggestion,
    Work,
)
from izlek.tmdb.client import AuthenticationError, NetworkError, TmdbClient
from izlek.ui.controllers.messages import local_data_unavailable, network_unavailable

DETAIL_FILTERS = ("all", "unwatched", "upcoming")
_LOCAL_ERRORS = (OSError, ValueError, LookupError, SQLAlchemyError)


def date_text(value: date) -> str:
    return t(
        "people.date",
        day=value.day,
        month=t(f"awards.month.{value.month}"),
        year=value.year,
    )


def when_text(work: Work) -> str:
    return date_text(work.release) if work.release else t("people.soon")


def person_line(person: Person, today: date) -> tuple[str, str]:
    """One line under a person's card and its kind: new, next, done or wait."""
    soon = next(
        (
            work for work in person.upcoming
            if work.release is not None and work.release <= today + NEWS_AHEAD
            and not work.saved
        ),
        None,
    )
    if soon is not None:
        return "new", t("people.line.coming", title=soon.title, date=when_text(soon))
    latest = person.latest_unwatched
    if latest is not None:
        return "next", t("people.line.next", title=latest.title)
    if person.released:
        return "done", t("people.line.all_watched")
    if not person.synced:
        return "wait", t("people.line.loading")
    return "done", t("people.line.nothing")


class PeopleController(QObject):
    """Show saved data at once, then fetch missing filmographies in the background."""

    changed = Signal()
    overviewChanged = Signal()
    detailChanged = Signal()
    libraryChanged = Signal()
    _loaded = Signal(int, object, str)
    _refreshing = Signal(int, bool)
    _image_ready = Signal(int, str, str)

    def __init__(
        self,
        service: FollowedPeopleService | None = None,
        store: TokenStore | None = None,
        images: ImageService | None = None,
        client_factory=None,
        today=None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service or FollowedPeopleService()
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
        self._overview = PeopleOverview((), (), ())
        self._pictures: dict[str, str] = {}
        self._detail_id = 0
        self._filter = "all"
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

    @Property("QVariantList", notify=overviewChanged)
    def followedIds(self) -> list[int]:
        return [person.tmdb_id for person in self._overview.followed]

    @Property("QVariantList", notify=overviewChanged)
    def followed(self) -> list[dict]:
        today = self._today()
        return [self._card(person, today) for person in self._overview.followed]

    @Property("QVariantList", notify=overviewChanged)
    def news(self) -> list[dict]:
        return [self._news(item) for item in self._overview.news]

    @Property("QVariantList", notify=overviewChanged)
    def suggestions(self) -> list[dict]:
        return [self._suggestion(item) for item in self._overview.suggestions]

    @Property(int, notify=detailChanged)
    def detailId(self) -> int:
        return self._detail_id

    @Property(str, notify=detailChanged)
    def detailFilter(self) -> str:
        return self._filter

    @Property("QVariantMap", notify=detailChanged)
    def detail(self) -> dict:
        person = self._find(self._detail_id)
        if person is None:
            return {}
        today = self._today()
        groups = {
            "all": person.works,
            "unwatched": tuple(work for work in person.released if not work.watched),
            "upcoming": person.upcoming,
        }
        rows = [self._row(work) for work in groups[self._filter]]
        return {
            **self._card(person, today),
            "filter": self._filter,
            "counts": {name: len(works) for name, works in groups.items()},
            "rows": rows,
        }

    # Presentation --------------------------------------------------------

    def _find(self, tmdb_id: int) -> Person | None:
        return next(
            (person for person in self._overview.followed
             if person.tmdb_id == tmdb_id),
            None,
        )

    def _picture(self, kind: str, path: str) -> str:
        return self._pictures.get(f"{kind}:{path}", "") if path else ""

    def _card(self, person: Person, today: date) -> dict:
        released = len(person.released)
        watched = person.watched_count
        line_kind, line = person_line(person, today)
        return {
            "id": person.tmdb_id,
            "name": person.name,
            "role": person.role,
            "roleLabel": t(f"people.role.{person.role}"),
            "profilePath": person.profile_path,
            "profile": self._picture("profile", person.profile_path),
            "watched": watched,
            "released": released,
            "progress": watched / released if released else 0.0,
            "progressText": t("people.progress", watched=watched, total=released),
            "upcomingCount": len(person.upcoming),
            "line": line,
            "lineKind": line_kind,
            "synced": person.synced,
        }

    def _row(self, work: Work) -> dict:
        if work.upcoming and work.release is None:
            meta = t("people.soon")
        elif work.upcoming:
            meta = t("people.row_coming", date=when_text(work))
        else:
            meta = str(work.release.year) if work.release else ""
        return {
            "key": work.key,
            "kind": work.kind,
            "kindLabel": t(f"people.kind.{work.kind}"),
            "tmdbId": work.tmdb_id,
            "title": work.title,
            "meta": meta,
            "poster": self._picture("poster", work.poster_path),
            "posterPath": work.poster_path,
            "releaseDate": work.release.isoformat() if work.release else "",
            "watched": work.watched,
            "saved": work.saved,
            "upcoming": work.upcoming,
            "canCheck": work.kind == "movie" and not work.upcoming,
            "canAdd": not work.saved,
        }

    def _news(self, item: NewsItem) -> dict:
        work = item.work
        key = "people.news_coming" if work.upcoming else "people.news_out"
        return {
            **self._row(work),
            "people": ", ".join(item.people),
            "when": t(key, date=when_text(work)),
        }

    def _suggestion(self, item: Suggestion) -> dict:
        shown = ", ".join(item.titles[:3])
        return {
            "id": item.tmdb_id,
            "name": item.name,
            "role": item.role,
            "roleLabel": t(f"people.role.{item.role}"),
            "profilePath": item.profile_path,
            "profile": self._picture("profile", item.profile_path),
            "count": item.count,
            "reason": t("people.suggest_reason", count=item.count, titles=shown),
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

    @Slot(int)
    def openDetail(self, tmdb_id: int) -> None:
        self._detail_id = tmdb_id
        self._filter = "all"
        self.detailChanged.emit()
        self._request_pictures(self._generation)

    @Slot()
    def closeDetail(self) -> None:
        self._detail_id = 0
        self.detailChanged.emit()

    @Slot(str)
    def setDetailFilter(self, value: str) -> None:
        if value not in DETAIL_FILTERS or value == self._filter:
            return
        self._filter = value
        self.detailChanged.emit()

    @Slot(int, result=bool)
    def isFollowing(self, tmdb_id: int) -> bool:
        return self._find(tmdb_id) is not None

    @Slot(int, str, str, str)
    def follow(self, tmdb_id: int, name: str, role: str, profile_path: str) -> None:
        if role not in ROLES:
            return
        self._write(
            lambda: self._service.follow(tmdb_id, name, role, profile_path),
            fetch=True,
        )

    @Slot(int)
    def unfollow(self, tmdb_id: int) -> None:
        if tmdb_id == self._detail_id:
            self._detail_id = 0
            self.detailChanged.emit()
        self._write(lambda: self._service.unfollow(tmdb_id))

    @Slot(str, int, bool)
    def setWatched(self, kind: str, tmdb_id: int, watched: bool) -> None:
        work = self._work(kind, tmdb_id)
        fallback = {}
        if work is not None:
            fallback = {
                "title": work.title,
                "poster_path": work.poster_path,
                "release_date": work.release.isoformat() if work.release else "",
            }
        self._write(
            lambda: self._service.set_watched(kind, tmdb_id, watched, fallback),
            library=True,
        )

    @Slot(str, int)
    def addToWatchlist(self, kind: str, tmdb_id: int) -> None:
        work = self._work(kind, tmdb_id)
        if work is None:
            return
        summary = {
            "mediaType": kind,
            "id": tmdb_id,
            "title": work.title,
            "posterPath": work.poster_path,
            "releaseDate": work.release.isoformat() if work.release else "",
        }
        self._write(lambda: self._service.add_to_watchlist(summary), library=True)

    @Slot()
    def refresh_token(self) -> None:
        self._executor.submit(self._reset_images)

    @Slot()
    def refresh_locale(self) -> None:
        """Saved titles show at once; the next visit fetches the new language."""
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

    def _work(self, kind: str, tmdb_id: int) -> Work | None:
        for person in self._overview.followed:
            for work in person.works:
                if work.kind == kind and work.tmdb_id == tmdb_id:
                    return work
        for item in self._overview.news:
            if item.work.kind == kind and item.work.tmdb_id == tmdb_id:
                return item.work
        return None

    def _write(self, action, *, fetch: bool = False, library: bool = False) -> None:
        if self._closed:
            return
        self._generation += 1
        self._cancel_futures()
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
            if library:
                self.libraryChanged.emit()
            if fetch and generation == self._generation:
                self._work_run(generation, force=False, remote=True)
            else:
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
        self._future = self._executor.submit(
            self._work_run, generation, force=force, remote=remote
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

    def _read_and_emit(self, generation: int, status: str) -> bool:
        try:
            data = self._service.overview(today=self._today())
        except _LOCAL_ERRORS:
            self._loaded.emit(generation, None, local_data_unavailable())
            return False
        self._loaded.emit(generation, data, status)
        return True

    def _work_run(self, generation: int, *, force: bool, remote: bool) -> None:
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
            status = t("people.token_invalid")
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
            self._overview = data
            if self._detail_id and self._find(self._detail_id) is None:
                self._detail_id = 0
            self.overviewChanged.emit()
            self.detailChanged.emit()
            self._request_pictures(generation)
        self.changed.emit()

    def _wanted_pictures(self) -> set[tuple[str, str]]:
        wanted: set[tuple[str, str]] = set()
        for person in self._overview.followed:
            wanted.add(("profile", person.profile_path))
        for item in self._overview.suggestions:
            wanted.add(("profile", item.profile_path))
        detail = self._find(self._detail_id)
        if detail is not None:
            wanted.update(("poster", work.poster_path) for work in detail.works)
        return {
            (kind, path) for kind, path in wanted
            if path and f"{kind}:{path}" not in self._pictures
        }

    def _request_pictures(self, generation: int) -> None:
        if self._images is None:
            return
        for kind, path in self._wanted_pictures():
            future = (
                self._images.profile(path) if kind == "profile"
                else self._images.poster(path)
            )
            self._image_futures.add(future)
            future.add_done_callback(
                lambda done, key=f"{kind}:{path}": self._image_done(
                    done, generation, key
                )
            )

    def _image_done(self, future: Future, generation: int, key: str) -> None:
        self._image_futures.discard(future)
        if future.cancelled():
            return
        try:
            result = future.result()
        except (OSError, ValueError):
            return
        self._image_ready.emit(
            generation, key, QUrl.fromLocalFile(str(result)).toString()
        )

    @Slot(int, str, str)
    def _apply_image(self, generation: int, key: str, url: str) -> None:
        if self._closed or url.endswith("-placeholder.svg"):
            return
        self._pictures[key] = url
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
        self._service.close()
