"""Year in review page and its share card, read from local data only."""

import tempfile
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import date
from pathlib import Path

from PySide6.QtCore import (
    Property,
    QLocale,
    QObject,
    QStandardPaths,
    QUrl,
    Signal,
    Slot,
)
from PySide6.QtGui import QGuiApplication, QImage
from sqlalchemy.exc import SQLAlchemyError

from izlek.i18n import get_locale, t
from izlek.services.image_service import ImageService
from izlek.services.year_review import FilmEntry, YearReview, YearReviewService
from izlek.ui.controllers.messages import local_data_unavailable

CARD_FORMATS = {"portrait": (1080, 1350), "story": (1080, 1920)}

# Turkish locative after a number follows how its last word is spoken.
_TR_ONES = {
    1: "de", 2: "de", 3: "te", 4: "te", 5: "te", 6: "da", 7: "de", 8: "de", 9: "da"
}
_TR_TENS = {
    1: "da", 2: "de", 3: "da", 4: "ta", 5: "de", 6: "ta", 7: "te", 8: "de", 9: "da"
}


def turkish_locative(year: int) -> str:
    """Return the year with its Turkish locative ending, as in 2026'da."""
    if year % 10:
        suffix = _TR_ONES[year % 10]
    elif year % 100:
        suffix = _TR_TENS[(year // 10) % 10]
    else:
        suffix = "de"  # yüz, bin
    return f"{year}'{suffix}"


def _hours(minutes: int) -> int:
    return round(minutes / 60)


def _language_name(code: str) -> str:
    locale = QLocale(code)
    if locale.language() == QLocale.Language.C:
        return code
    if locale.language() == QLocale.Language.English:
        return "English"
    name = locale.nativeLanguageName() or code
    return name[:1].upper() + name[1:]


def _date_text(value: date) -> str:
    return t(
        "year_review.date",
        day=value.day,
        month=t(f"awards.month.{value.month}"),
    )


class YearReviewController(QObject):
    """Expose one year's summary and write the share card on request."""

    changed = Signal()
    _loaded = Signal(int, object, str)
    _poster_ready = Signal(int, int, str)

    def __init__(
        self,
        service: YearReviewService | None = None,
        parent: QObject | None = None,
        *,
        images: ImageService | None = None,
        image_factory: Callable[[], ImageService] | None = None,
        today: Callable[[], date] | None = None,
        pictures_dir: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service or YearReviewService()
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._images = images
        self._image_factory = image_factory or _default_images
        self._own_images = images is None
        self._today = today or date.today
        self._pictures_dir = pictures_dir
        self._generation = 0
        self._busy = False
        self._error = ""
        self._message = ""
        self._year = 0
        self._years: list[int] = []
        self._raw: YearReview | None = None
        self._banner_raw: YearReview | None = None
        self._posters: dict[int, str] = {}
        self._view: dict = {}
        self._banner_view: dict = {"visible": False}
        self._loaded.connect(self._apply_loaded)
        self._poster_ready.connect(self._apply_poster)

    # Properties ---------------------------------------------------------------

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(str, notify=changed)
    def message(self) -> str:
        return self._message

    @Property(int, notify=changed)
    def year(self) -> int:
        return self._year

    @Property("QVariantList", notify=changed)
    def years(self) -> list[dict]:
        return [{"year": year, "selected": year == self._year} for year in self._years]

    @Property("QVariantMap", notify=changed)
    def banner(self) -> dict:
        return self._banner_view

    @Property("QVariantMap", notify=changed)
    def review(self) -> dict:
        return self._view

    def _update_view(self) -> None:
        self._view = self._present(self._raw) if self._raw is not None else {}
        self._banner_view = self._present_banner()

    def _present_banner(self) -> dict:
        review = self._banner_raw
        if review is None or not review.has_activity:
            return {"visible": False}
        return {
            "visible": True,
            "year": review.year,
            "title": t("year_review.banner_title", year=review.year),
            "detail": t(
                "year_review.banner_detail",
                hours=_hours(review.total_minutes),
                movies=review.movies,
                episodes=review.episodes,
            ),
        }

    # Loading ------------------------------------------------------------------

    @Slot()
    def refresh(self) -> None:
        self._load(self._year or None)

    @Slot(int)
    def setYear(self, year: int) -> None:
        if year == self._year:
            return
        self._load(year)

    @Slot()
    def refresh_locale(self) -> None:
        self._update_view()
        self.changed.emit()

    @Slot()
    def refresh_token(self) -> None:
        if self._own_images and self._images is not None:
            self._images.close()
            self._images = None
        self.refresh()

    def _load(self, year: int | None) -> None:
        self._generation += 1
        generation = self._generation
        self._busy = True
        self._error = ""
        self.changed.emit()
        self._executor.submit(self._read, generation, year)

    def _read(self, generation: int, year: int | None) -> None:
        today = self._today()
        try:
            years = self._service.years(today=today)
            featured = self._service.featured_year(today)
            chosen = year if year in years else (
                featured if featured in years else years[0]
            )
            review = self._service.review(chosen)
            banner = review if chosen == featured else self._service.review(featured)
        except (OSError, ValueError, SQLAlchemyError):
            self._loaded.emit(generation, None, local_data_unavailable())
            return
        self._loaded.emit(generation, (years, chosen, review, banner), "")
        self._fetch_posters(generation, review)

    def _fetch_posters(self, generation: int, review: YearReview) -> None:
        wanted = {
            show.tmdb_id: show.poster_path
            for show in review.top_shows
            if show.poster_path and show.tmdb_id not in self._posters
        }
        if not wanted:
            return
        if self._images is None:
            try:
                self._images = self._image_factory()
            except (OSError, ValueError):
                return
        for tmdb_id, path in wanted.items():
            future = self._images.poster(path)
            future.add_done_callback(
                lambda done, item_id=tmdb_id: self._poster_finished(
                    done, generation, item_id
                )
            )

    def _poster_finished(self, future: Future, generation: int, item_id: int) -> None:
        if future.cancelled():
            return
        try:
            path = future.result()
        except (OSError, ValueError):
            return
        self._poster_ready.emit(
            generation, item_id, QUrl.fromLocalFile(str(path)).toString()
        )

    @Slot(int, int, str)
    def _apply_poster(self, generation: int, item_id: int, url: str) -> None:
        if generation != self._generation:
            return
        self._posters[item_id] = url
        self._update_view()
        self.changed.emit()

    @Slot(int, object, str)
    def _apply_loaded(self, generation: int, payload: object, error: str) -> None:
        if generation != self._generation:
            return
        self._busy = False
        self._error = error
        if payload is not None:
            years, chosen, review, banner = payload
            self._years = list(years)
            self._year = chosen
            self._raw = review
            self._banner_raw = banner
            self._update_view()
        self.changed.emit()

    # Presentation -------------------------------------------------------------

    def _present(self, review: YearReview) -> dict:
        today = self._today()
        if review.year == today.year:
            elapsed = (today - date(today.year, 1, 1)).days + 1
        else:
            elapsed = (date(review.year + 1, 1, 1) - date(review.year, 1, 1)).days
        total = review.total_minutes
        months = review.month_minutes
        peak = max(months)
        peak_index = months.index(peak) if peak else -1
        year_loc = (
            turkish_locative(review.year) if get_locale() == "tr" else str(review.year)
        )
        shows = [
            {
                "tmdbId": show.tmdb_id,
                "title": show.title,
                "initials": _initials(show.title),
                "poster": self._posters.get(show.tmdb_id, ""),
                "line": t(
                    "year_review.show_line",
                    episodes=show.episodes,
                    hours=_hours(show.minutes),
                ),
            }
            for show in review.top_shows
        ]
        languages = review.languages
        if len(languages) > 1:
            language_note = t(
                "year_review.languages_note",
                first=_language_name(languages[0][0]),
                second=_language_name(languages[1][0]),
            )
        elif languages:
            language_note = t(
                "year_review.languages_note_one", first=_language_name(languages[0][0])
            )
        else:
            language_note = ""
        records = []
        if review.busiest_day:
            busiest = review.busiest_day
            records.append(
                {
                    "label": t("year_review.busiest_day"),
                    "value": t("year_review.busiest_value", count=busiest.episodes),
                    "note": t(
                        "year_review.busiest_note",
                        date=_date_text(busiest.day),
                        title=busiest.show_title,
                    ),
                }
            )
        if review.longest_streak:
            streak = review.longest_streak
            records.append(
                {
                    "label": t("year_review.streak"),
                    "value": t("year_review.streak_value", count=streak.days),
                    "note": t(
                        "year_review.streak_note",
                        start=_date_text(streak.start),
                        end=_date_text(streak.end),
                    ),
                }
            )
        if languages:
            records.append(
                {
                    "label": t("year_review.languages"),
                    "value": t("year_review.languages_value", count=len(languages)),
                    "note": language_note,
                }
            )
        notes = []
        if review.undated_movies or review.undated_episodes:
            notes.append(
                t(
                    "year_review.missing_undated",
                    movies=review.undated_movies,
                    episodes=review.undated_episodes,
                )
            )
        if review.missing_runtime:
            notes.append(
                t("year_review.missing_runtime", count=review.missing_runtime)
            )
        top_film = (
            review.top_films[0]
            if review.top_films
            else review.last_film or review.first_film
        )
        return {
            "year": review.year,
            "hasActivity": review.has_activity,
            "title": t("year_review.title", year=review.year, year_loc=year_loc),
            "emptyTitle": t("year_review.empty_title", year=review.year),
            "hours": _hours(total),
            "hoursText": t("year_review.hours", hours=_hours(total)),
            "daysText": t(
                "year_review.days_line",
                days=round(total / 1440),
                minutes=round(total / elapsed) if elapsed else 0,
            ),
            "movies": review.movies,
            "episodes": review.episodes,
            "shows": review.shows,
            "newShows": review.new_shows,
            "peakText": (
                t(
                    "year_review.peak",
                    month=t(f"awards.month.{peak_index + 1}"),
                    hours=_hours(peak),
                )
                if peak
                else ""
            ),
            "months": [
                {
                    "label": t(f"awards.month.{index + 1}")[:3],
                    "hours": _hours(minutes),
                    "share": minutes / peak if peak else 0,
                    "peak": index == peak_index,
                }
                for index, minutes in enumerate(months)
            ],
            "topShows": shows,
            "films": [
                {"title": film.title, "score": f"{film.rating}/10"}
                for film in review.top_films
            ],
            "firstFilm": _film_text(review.first_film),
            "lastFilm": _film_text(review.last_film),
            "genres": [
                {"name": name, "percent": round(share * 100)}
                for name, share in review.genres
            ],
            "actor": (
                t(
                    "year_review.actor_line",
                    name=review.top_actor.name,
                    count=review.top_actor.titles,
                )
                if review.top_actor
                else ""
            ),
            "director": (
                t(
                    "year_review.director_line",
                    name=review.top_director.name,
                    count=review.top_director.titles,
                )
                if review.top_director
                else ""
            ),
            "records": records,
            "notes": notes,
            "topShow": review.top_shows[0].title if review.top_shows else "",
            "topFilm": top_film.title if top_film else "",
            "topGenre": review.genres[0][0] if review.genres else "",
        }

    # Share card ---------------------------------------------------------------

    @Slot(str, result="QVariantMap")
    def cardSize(self, card_format: str) -> dict:
        width, height = CARD_FORMATS.get(card_format, CARD_FORMATS["portrait"])
        return {"width": width, "height": height}

    @Slot(str, result=str)
    def nextCardPath(self, card_format: str) -> str:
        folder = self._pictures_dir or Path(
            QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.PicturesLocation
            )
            or Path.home()
        )
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            folder = Path.home()
        stem = f"izlek-{self._year}" + ("-story" if card_format == "story" else "")
        candidate = folder / f"{stem}.png"
        number = 2
        while candidate.exists():
            candidate = folder / f"{stem}-{number}.png"
            number += 1
        return str(candidate)

    @Slot(result=str)
    def tempCardPath(self) -> str:
        return str(Path(tempfile.gettempdir()) / f"izlek-card-{self._year}.png")

    @Slot(str, bool, bool)
    def cardWritten(self, path: str, copy: bool, ok: bool) -> None:
        if ok and copy:
            image = QImage(path)
            if image.isNull():
                ok = False
            else:
                QGuiApplication.clipboard().setImage(image)
                Path(path).unlink(missing_ok=True)
        if not ok:
            self._message = t("year_review.save_failed")
        elif copy:
            self._message = t("year_review.copied")
        else:
            self._message = t("year_review.saved", path=path)
        self.changed.emit()

    @Slot()
    def clearMessage(self) -> None:
        if self._message:
            self._message = ""
            self.changed.emit()

    def close(self) -> None:
        self._generation += 1
        self._executor.shutdown(wait=True, cancel_futures=True)
        if self._own_images and self._images is not None:
            self._images.close()
        self._service.close()


def _initials(title: str) -> str:
    words = [word for word in title.split() if word[:1].isalnum()]
    if not words:
        return title[:2]
    if len(words) == 1:
        return words[0][:2]
    return (words[0][0] + words[1][0]).upper()


def _film_text(film: FilmEntry | None) -> str:
    if film is None:
        return ""
    return t(
        "year_review.film_date", title=film.title, date=_date_text(film.watched_on)
    )


def _default_images() -> ImageService:
    from izlek.security.token_store import TokenStore
    from izlek.tmdb.client import TmdbClient

    try:
        stored = TokenStore().load()
    except (OSError, UnicodeError):
        stored = None
    return ImageService(TmdbClient(token=stored.value if stored else None))
