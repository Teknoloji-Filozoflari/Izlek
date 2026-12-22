"""Awards page: browse festival and academy winners, then open or save a title."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
from PySide6.QtCore import Property, QObject, Signal, Slot
from sqlalchemy.exc import SQLAlchemyError

from izlek.core.paths import app_paths
from izlek.i18n import get_locale, t
from izlek.security.token_store import TokenStore
from izlek.services.awards import (
    AWARD_KINDS,
    BUNDLED_PATH,
    GROUP_PREFIX,
    MEDIA_KINDS,
    USER_FILE_NAME,
    AwardsCatalog,
    AwardsDataError,
    AwardsQuery,
    WatchedIndex,
    format_date,
    initials,
    localized,
    resolve_tmdb_id,
)
from izlek.services.awards_library import AwardsLibrary
from izlek.services.awards_wikidata import (
    UpdateCancelled,
    WikidataError,
    fetch_snapshot,
    write_snapshot,
)
from izlek.tmdb.client import TmdbClient, TMDbError
from izlek.ui.controllers.messages import network_unavailable

_LIST_LIMIT = 300
_SUMMARY_LIMIT = 12

# (base snapshot, progress(step, total), cancelled()) -> new snapshot
Updater = Callable[
    [dict[str, Any], Callable[[int, int], None], Callable[[], bool]], dict[str, Any]
]


def _download(
    base: dict[str, Any],
    progress: Callable[[int, int], None],
    cancelled: Callable[[], bool],
) -> dict[str, Any]:
    snapshot, _missing = fetch_snapshot(base, progress=progress, cancelled=cancelled)
    return snapshot


class AwardsController(QObject):
    """Filter the offline award snapshot and hand titles to the rest of the app."""

    changed = Signal()
    detailChanged = Signal()
    mediaRequested = Signal(str, int)
    addRequested = Signal("QVariantMap")
    _watched_ready = Signal(object)
    _resolved = Signal(int, str, str, int, str)
    _update_progress = Signal(int, int)
    _update_finished = Signal(object, str)

    def __init__(
        self,
        catalog: AwardsCatalog | None = None,
        library: AwardsLibrary | None = None,
        client: Any | None = None,
        store: TokenStore | None = None,
        parent: QObject | None = None,
        updater: Updater | None = None,
        data_dir: Path | None = None,
    ) -> None:
        super().__init__(parent)
        self._error = ""
        self._data_dir = data_dir
        self._updater = updater or _download
        self._update_executor = ThreadPoolExecutor(max_workers=1)
        self._update_cancel = threading.Event()
        self._updating = False
        self._update_step = 0
        self._update_message = ""
        self._update_failed = False
        if catalog is None:
            try:
                catalog = AwardsCatalog.load(self._user_dir())
            except (AwardsDataError, OSError):
                catalog = AwardsCatalog(
                    {"schema": 1, "awards": [], "categories": [], "records": []}
                )
                self._error = t("awards.data_error")
        self._catalog = catalog
        self._library = library or AwardsLibrary()
        self._store = store or TokenStore()
        self._client = client
        self._own_client = client is None
        if client is None:
            self.refresh_token()
        self._executor = ThreadPoolExecutor(max_workers=1)
        self._closed = False
        self._query = AwardsQuery()
        self._watched = WatchedIndex()
        self._rows: list[dict[str, Any]] = []
        self._items: list[dict[str, Any]] = []
        self._detail_id = ""
        self._round = -1
        self._picks: list[dict[str, Any]] = []
        self._resolving = ""
        self._token = 0
        self._watched_ready.connect(self._apply_watched)
        self._resolved.connect(self._apply_resolved)
        self._update_progress.connect(self._apply_update_progress)
        self._update_finished.connect(self._apply_update)
        self._rebuild()
        self.refresh()

    # Properties ----------------------------------------------------------

    @Property("QVariantList", notify=changed)
    def items(self) -> list[dict[str, Any]]:
        return self._items

    @Property(int, notify=changed)
    def totalCount(self) -> int:
        return len(self._rows)

    @Property(str, notify=changed)
    def mediaKind(self) -> str:
        return self._query.media

    @Property(str, notify=changed)
    def awardId(self) -> str:
        return self._query.award

    @Property(str, notify=changed)
    def awardLabel(self) -> str:
        award = self._catalog.award(self._query.award)
        if award is None:
            return t("awards.all_awards")
        return localized(award.get("name"), get_locale())

    @Property("QVariantList", notify=changed)
    def awardGroups(self) -> list[dict[str, Any]]:
        locale = get_locale()
        groups: list[dict[str, Any]] = []
        for key, awards in self._catalog.award_groups():
            groups.append(
                {
                    "key": key,
                    "label": t(f"awards.region.{key}"),
                    "items": [
                        {
                            "id": award["id"],
                            "name": localized(award.get("name"), locale),
                            "country": self._country(award.get("country")),
                        }
                        for award in awards
                    ],
                }
            )
        return groups

    @Property("QVariantList", notify=changed)
    def categories(self) -> list[dict[str, str]]:
        locale = get_locale()
        rows = [{"value": "", "label": t("awards.all_categories")}]
        for value in self._catalog.categories_for(self._query.award, self._query.media):
            if value.startswith(GROUP_PREFIX):
                label = t(f"awards.group.{value[len(GROUP_PREFIX):]}")
            else:
                category = self._catalog.category(value) or {}
                label = localized(category.get("name"), locale)
            rows.append({"value": value, "label": label})
        return rows

    @Property(int, notify=changed)
    def categoryIndex(self) -> int:
        for index, row in enumerate(self.categories):
            if row["value"] == self._query.category:
                return index
        return 0

    @Property(str, notify=changed)
    def categoryNote(self) -> str:
        if self._query.award:
            return t("awards.category_note_award")
        return t("awards.category_note_all")

    @Property("QVariantList", notify=changed)
    def kindOptions(self) -> list[dict[str, str]]:
        rows = [{"value": "", "label": t("awards.kind_all")}]
        rows.extend(
            {"value": kind, "label": t(f"awards.kind.{kind}")} for kind in AWARD_KINDS
        )
        return rows

    @Property(int, notify=changed)
    def kindIndex(self) -> int:
        values = ["", *AWARD_KINDS]
        return values.index(self._query.kind) if self._query.kind in values else 0

    @Property(int, notify=changed)
    def resultIndex(self) -> int:
        return 1 if self._query.include_nominees else 0

    @Property(bool, notify=changed)
    def hideWatched(self) -> bool:
        return self._query.hide_watched

    @Property(str, notify=changed)
    def searchText(self) -> str:
        return self._query.text

    @Property("QVariantMap", notify=changed)
    def info(self) -> dict[str, Any]:
        award = self._catalog.award(self._query.award)
        if award is None:
            return {}
        locale = get_locale()
        first_year = award.get("first_year")
        return {
            "title": t("awards.about").format(
                name=localized(award.get("name"), locale)
            ),
            "facts": [
                {"key": t("awards.fact.country"), "value": self._country(
                    award.get("country")
                )},
                {"key": t("awards.fact.kind"), "value": t(
                    f"awards.kind.{award.get('kind', 'other')}"
                )},
                {"key": t("awards.fact.first"), "value": t("awards.since").format(
                    year=first_year
                ) if first_year else "—"},
                {"key": t("awards.fact.when"), "value": localized(
                    award.get("schedule"), locale
                ) or "—"},
            ],
            "note": localized(award.get("note"), locale),
        }

    @Property("QVariantMap", notify=detailChanged)
    def detail(self) -> dict[str, Any]:
        record = self._catalog.record(self._detail_id)
        if record is None:
            return {}
        return self._detail_payload(record)

    @Property("QVariantList", notify=changed)
    def picks(self) -> list[dict[str, Any]]:
        return self._picks

    @Property(bool, notify=changed)
    def resolving(self) -> bool:
        return bool(self._resolving)

    @Property(str, notify=changed)
    def error(self) -> str:
        return self._error

    @Property(bool, notify=changed)
    def sample(self) -> bool:
        return self._catalog.sample

    @Property(bool, notify=changed)
    def hasRecords(self) -> bool:
        return self._catalog.record_count > 0

    @Property(bool, notify=changed)
    def updating(self) -> bool:
        return self._updating

    @Property(str, notify=changed)
    def updateStatus(self) -> str:
        if self._updating:
            return t("awards.update.step", step=self._update_step, total=4)
        return self._update_message

    @Property(bool, notify=changed)
    def updateFailed(self) -> bool:
        return self._update_failed

    @Property(str, notify=changed)
    def dataLabel(self) -> str:
        if self._catalog.sample or not self._catalog.generated:
            return t("awards.update.sample_data")
        return t(
            "awards.update.last",
            date=format_date(self._catalog.generated, self._months()),
            count=self._catalog.record_count,
        )

    @Property(str, notify=changed)
    def emptyText(self) -> str:
        if self._query.award:
            everything = AwardsQuery(
                award=self._query.award, media=self._query.media, include_nominees=True
            )
            if not self._catalog.query(everything):
                return t("awards.empty_award")
        return t("awards.empty")

    # Filters -------------------------------------------------------------

    def _set_query(self, **changes: Any) -> None:
        query = replace(self._query, **changes)
        if query == self._query:
            return
        self._query = query
        self._detail_id = ""
        self._picks = []
        self._round = -1
        self._rebuild()
        self.detailChanged.emit()

    @Slot(str)
    def setMediaKind(self, kind: str) -> None:
        if kind not in MEDIA_KINDS:
            return
        category = self._query.category
        if category and category not in self._catalog.categories_for(
            self._query.award, kind
        ):
            category = ""
        self._set_query(media=kind, category=category)

    @Slot(str)
    def setAward(self, award_id: str) -> None:
        if award_id and self._catalog.award(award_id) is None:
            return
        media = self._query.media
        allowed = self._catalog.award_media(award_id) if award_id else MEDIA_KINDS
        if media not in allowed:
            media = allowed[0]
        self._set_query(award=award_id, category="", media=media)

    @Slot(str)
    def setCategory(self, value: str) -> None:
        if value and value not in self._catalog.categories_for(
            self._query.award, self._query.media
        ):
            return
        self._set_query(category=value)

    @Slot(int)
    def setCategoryIndex(self, index: int) -> None:
        rows = self.categories
        if 0 <= index < len(rows):
            self.setCategory(rows[index]["value"])

    @Slot(int)
    def setKindIndex(self, index: int) -> None:
        values = ["", *AWARD_KINDS]
        if 0 <= index < len(values):
            self._set_query(kind=values[index])

    @Slot(int)
    def setResultIndex(self, index: int) -> None:
        self._set_query(include_nominees=index == 1)

    @Slot(bool)
    def setHideWatched(self, hide: bool) -> None:
        self._set_query(hide_watched=bool(hide))

    @Slot(str)
    def setSearchText(self, text: str) -> None:
        self._set_query(text=text[:200])

    @Slot()
    def clear(self) -> None:
        self._set_query(
            award="",
            category="",
            kind="",
            include_nominees=False,
            hide_watched=False,
            text="",
        )

    # Detail, picks and actions -----------------------------------------

    @Slot(str)
    def openDetail(self, record_id: str) -> None:
        if self._catalog.record(record_id) is None:
            return
        self._detail_id = record_id
        self.detailChanged.emit()

    @Slot()
    def closeDetail(self) -> None:
        if self._detail_id:
            self._detail_id = ""
            self.detailChanged.emit()

    @Slot()
    def suggest(self) -> None:
        self._round += 1
        rows = self._catalog.picks(self._rows, self._watched, self._round)
        self._picks = [self._card(row) for row in rows]
        self.changed.emit()

    @Slot(str)
    def openMedia(self, record_id: str) -> None:
        self._resolve(record_id, "open")

    @Slot(str)
    def addToLibrary(self, record_id: str) -> None:
        self._resolve(record_id, "add")

    def _resolve(self, record_id: str, action: str) -> None:
        record = self._catalog.record(record_id)
        if record is None or self._closed:
            return
        tmdb_id = record.get("tmdb_id")
        if isinstance(tmdb_id, int) and tmdb_id > 0:
            self._finish(action, record, tmdb_id)
            return
        if self._client is None:
            self._error = t("awards.no_token")
            self.changed.emit()
            return
        self._token += 1
        self._resolving = record_id
        self._error = ""
        self.changed.emit()
        self._executor.submit(
            self._resolve_work, self._token, action, record_id, self._client
        )

    def _resolve_work(
        self, token: int, action: str, record_id: str, client: Any
    ) -> None:
        record = self._catalog.record(record_id) or {}
        try:
            tmdb_id = resolve_tmdb_id(client, record)
        except TMDbError:
            self._resolved.emit(token, action, record_id, 0, network_unavailable())
            return
        if tmdb_id is None:
            self._resolved.emit(token, action, record_id, 0, t("awards.not_found"))
            return
        self._resolved.emit(token, action, record_id, tmdb_id, "")

    @Slot(int, str, str, int, str)
    def _apply_resolved(
        self, token: int, action: str, record_id: str, tmdb_id: int, error: str
    ) -> None:
        if self._closed:
            return
        if token == self._token:
            self._resolving = ""
            self._error = error
            self.changed.emit()
        elif action != "add":
            # Leaving the page drops a late "open", never a title being added.
            return
        elif error:
            self._error = error
            self.changed.emit()
        record = self._catalog.record(record_id)
        if not error and record is not None and tmdb_id > 0:
            self._finish(action, record, tmdb_id)

    def _finish(self, action: str, record: dict[str, Any], tmdb_id: int) -> None:
        if action == "open":
            self.mediaRequested.emit(record["media"], tmdb_id)
            return
        title = record["title"]
        self.addRequested.emit(
            {
                "mediaType": record["media"],
                "id": tmdb_id,
                "title": str(title.get("original") or title.get("en") or ""),
            }
        )

    # Watched data --------------------------------------------------------

    @Slot()
    def refresh(self) -> None:
        if not self._closed:
            self._executor.submit(self._load_watched)

    def _load_watched(self) -> None:
        try:
            index = self._library.watched()
        except (OSError, ValueError, SQLAlchemyError):
            index = None
        self._watched_ready.emit(index)

    @Slot(object)
    def _apply_watched(self, index: WatchedIndex | None) -> None:
        if self._closed or index is None:
            return
        self._watched = index
        self._rebuild()

    @Slot()
    def refresh_token(self) -> None:
        if not self._own_client:
            return
        try:
            stored = self._store.load()
        except (OSError, UnicodeError):
            stored = None
        self._client = TmdbClient(token=stored.value) if stored else None

    @Slot()
    def refresh_locale(self) -> None:
        self._rebuild()
        self.detailChanged.emit()

    # Presentation --------------------------------------------------------

    def _months(self) -> list[str]:
        return [t(f"awards.month.{number}") for number in range(1, 13)]

    def _country(self, code: str | None) -> str:
        if not code:
            return t("awards.international")
        label = t(f"country.{code}")
        if label == f"country.{code}":
            label = t(f"awards.country.{code}")
        return code if label == f"awards.country.{code}" else label

    def _card(self, record: dict[str, Any]) -> dict[str, Any]:
        locale = get_locale()
        award = self._catalog.award(record["award"]) or {}
        category = self._catalog.category(record["category"]) or {}
        person = str(record.get("person") or "")
        title = localized(record["title"], locale)
        return {
            "id": record["id"],
            "title": person or title,
            "work": title if person else "",
            "person": bool(person),
            "initials": initials(person or title),
            "award": localized(award.get("name"), locale),
            "category": localized(category.get("name"), locale),
            "year": int(record["year"]),
            "winner": record["result"] == "winner",
            "watched": self._watched.contains(record),
        }

    def _rebuild(self) -> None:
        self._rows = self._catalog.query(self._query, self._watched)
        self._items = [self._card(row) for row in self._rows[:_LIST_LIMIT]]
        self.changed.emit()

    def _entry(self, row: dict[str, Any], label: str = "") -> dict[str, Any]:
        locale = get_locale()
        title = localized(row["title"], locale)
        person = str(row.get("person") or "")
        return {
            "id": row["id"],
            "label": label,
            "text": f"{person} · {title}" if person else title,
            "winner": row["result"] == "winner",
        }

    def _detail_payload(self, record: dict[str, Any]) -> dict[str, Any]:
        locale = get_locale()
        award = self._catalog.award(record["award"]) or {}
        category = self._catalog.category(record["category"]) or {}
        title = localized(record["title"], locale)
        person = str(record.get("person") or "")
        group = category.get("group", "")
        original = str(record["title"].get("original") or "")
        if person:
            if group == "director":
                key = "awards.sub_director"
            elif record["media"] == "tv":
                key = "awards.sub_role_tv"
            else:
                key = "awards.sub_role"
            sub = t(key).format(title=title)
        elif original and original != title:
            sub = t("awards.sub_original").format(original=original)
        else:
            sub = ""
        nominees = [
            self._entry(row) for row in self._catalog.nominees(record)
        ][:_SUMMARY_LIMIT]
        festival = len(nominees) <= 1
        listing = nominees
        heading = t("awards.nominees")
        if festival:
            listing = [
                self._entry(
                    row,
                    localized(
                        (self._catalog.category(row["category"]) or {}).get("name"),
                        locale,
                    ),
                )
                for row in self._catalog.ceremony_winners(record)
            ][:_SUMMARY_LIMIT]
            heading = t("awards.same_ceremony")
        others = []
        for row in self._catalog.other_awards(record)[:_SUMMARY_LIMIT]:
            other_award = self._catalog.award(row["award"]) or {}
            other_category = self._catalog.category(row["category"]) or {}
            others.append(
                {
                    "id": row["id"],
                    "text": "{award} · {category} · {year}".format(
                        award=localized(other_award.get("name"), locale),
                        category=localized(other_category.get("name"), locale),
                        year=row["year"],
                    ),
                    "winner": row["result"] == "winner",
                }
            )
        result_key = "awards.result_winner" if record["result"] == "winner" else (
            "awards.result_nominee"
        )
        return {
            "id": record["id"],
            "badge": localized(award.get("name"), locale),
            "title": person or title,
            "sub": sub,
            "media": record["media"],
            "facts": [
                {"key": t("awards.fact.ceremony"), "value": localized(
                    record.get("ceremony"), locale
                ) or str(record["year"])},
                {"key": t("awards.fact.date"), "value": format_date(
                    str(record.get("date") or record["year"]), self._months()
                )},
                {"key": t("awards.fact.category"), "value": localized(
                    category.get("name"), locale
                )},
                {"key": t("awards.fact.result"), "value": t(result_key)},
            ],
            "listHeading": heading,
            "list": listing,
            "othersHeading": t("awards.others"),
            "others": others,
            "openLabel": t(
                "awards.open_tv" if record["media"] == "tv" else "awards.open_movie"
            ),
        }

    # Updating the snapshot -----------------------------------------------

    def _user_dir(self) -> Path:
        return self._data_dir if self._data_dir is not None else app_paths().data

    @Slot()
    def updateData(self) -> None:
        if self._updating or self._closed:
            return
        self._update_cancel.clear()
        self._updating = True
        self._update_step = 0
        self._update_message = ""
        self._update_failed = False
        self.changed.emit()
        self._update_executor.submit(self._run_update)

    @Slot()
    def cancelUpdate(self) -> None:
        if self._updating:
            self._update_cancel.set()

    def _run_update(self) -> None:
        cancel = self._update_cancel
        try:
            base = json.loads(BUNDLED_PATH.read_text(encoding="utf-8"))
            snapshot = self._updater(
                base,
                lambda step, _total: self._update_progress.emit(step, _total),
                cancel.is_set,
            )
            if cancel.is_set():
                raise UpdateCancelled
            AwardsCatalog(snapshot)  # validates before anything is written
            write_snapshot(snapshot, self._user_dir() / USER_FILE_NAME)
        except UpdateCancelled:
            self._update_finished.emit(None, t("awards.update.cancelled"))
        except (WikidataError, httpx.HTTPError):
            self._update_finished.emit(None, t("awards.update.failed_network"))
        except (AwardsDataError, KeyError, TypeError, ValueError):
            self._update_finished.emit(None, t("awards.update.failed_data"))
        except OSError:
            self._update_finished.emit(None, t("awards.update.failed_write"))
        else:
            self._update_finished.emit(snapshot, "")

    @Slot(int, int)
    def _apply_update_progress(self, step: int, _total: int) -> None:
        if self._updating and not self._closed:
            self._update_step = step
            self.changed.emit()

    @Slot(object, str)
    def _apply_update(self, snapshot: dict[str, Any] | None, problem: str) -> None:
        if self._closed:
            return
        self._updating = False
        self._update_step = 0
        if snapshot is None:
            self._update_failed = not self._update_cancel.is_set()
            self._update_message = problem
        else:
            self._catalog = AwardsCatalog(snapshot)
            self._update_failed = False
            self._update_message = t(
                "awards.update.done", count=self._catalog.record_count
            )
            self._error = ""
            if self._query.award and self._catalog.award(self._query.award) is None:
                self._query = replace(self._query, award="", category="")
            category = self._query.category
            if (
                category
                and not category.startswith(GROUP_PREFIX)
                and self._catalog.category(category) is None
            ):
                self._query = replace(self._query, category="")
            self._detail_id = ""
            self._picks = []
            self._round = -1
            self.detailChanged.emit()
        self._rebuild()
        self.changed.emit()

    # Lifecycle -----------------------------------------------------------

    @Slot()
    def cancelPending(self) -> None:
        self._token += 1
        if self._resolving:
            self._resolving = ""
            self.changed.emit()

    def close(self) -> None:
        self._closed = True
        self._token += 1
        self._update_cancel.set()
        self._update_executor.shutdown(wait=True, cancel_futures=True)
        self._executor.shutdown(wait=True, cancel_futures=True)
        self._library.close()
