"""Offline award catalogue: festivals, academies and their winners/nominees.

The data is a JSON snapshot built from Wikidata (CC0) by
``scripts/build_awards_snapshot.py``. A copy ships with the app; a newer one
can be dropped into the user data directory without a release.
"""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
BUNDLED_PATH = Path(__file__).resolve().parent.parent / "resources/awards/awards.json"
USER_FILE_NAME = "awards.json"

MEDIA_KINDS = ("movie", "tv")
AWARD_KINDS = ("festival", "academy", "critics", "guild", "audience", "other")
RESULTS = ("winner", "nominee")
CATEGORY_GROUPS = (
    "picture",
    "director",
    "actor",
    "actress",
    "supporting_actor",
    "supporting_actress",
    "performance",
    "screenplay",
    "international",
    "animated",
    "documentary",
    "series",
    "limited",
    "craft",
    "other",
)
# Groups offered when no single award is chosen ("all awards").
GENERIC_GROUPS: dict[str, tuple[str, ...]] = {
    "movie": ("picture", "director", "actor", "actress", "international"),
    "tv": ("series", "limited", "actor", "actress"),
}
REGIONS = ("international", "north_america", "turkey", "europe", "asia_other")
_REGION_OF = {
    "US": "north_america",
    "CA": "north_america",
    "MX": "north_america",
    "TR": "turkey",
}
_EUROPE = frozenset(
    "AT BE CH CZ DE DK ES FI FR GB GR HU IE IS IT NL NO PL PT RO SE".split()
)
GROUP_PREFIX = "group:"


def localized(value: Any, locale: str) -> str:
    """Pick a label from ``{"tr": ..., "en": ...}``; fall back to en, then tr."""
    if isinstance(value, str):
        return value
    if not isinstance(value, Mapping):
        return ""
    for code in (locale, "en", "tr"):
        text = value.get(code)
        if isinstance(text, str) and text:
            return text
    return ""


def normalize_title(text: str) -> str:
    """Accent-, case- and punctuation-insensitive key for title matching."""
    decomposed = unicodedata.normalize("NFKD", text.replace("ı", "i"))
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return "".join(ch for ch in plain.casefold() if ch.isalnum())


def region_of(country: str | None) -> str:
    if not country:
        return "international"
    if country in _REGION_OF:
        return _REGION_OF[country]
    if country in _EUROPE:
        return "europe"
    return "asia_other"


def initials(name: str) -> str:
    words = [word for word in name.replace("-", " ").split() if word]
    return "".join(word[0] for word in words[:2]).upper()


def format_date(value: str, months: list[str]) -> str:
    """``2024-03-10`` -> ``10 Mart 2024``; ``2024-05`` -> ``Mayıs 2024``."""
    parts = value.split("-")
    try:
        year = int(parts[0])
        month = int(parts[1]) if len(parts) > 1 else 0
        day = int(parts[2]) if len(parts) > 2 else 0
    except ValueError:
        return value
    if not 1 <= month <= 12 or len(months) < 12:
        return str(year)
    month_name = months[month - 1]
    return f"{day} {month_name} {year}" if day else f"{month_name} {year}"


class AwardsDataError(ValueError):
    """The snapshot file is missing, unreadable or has the wrong shape."""


def validate(data: Any) -> dict[str, Any]:
    """Check the snapshot shape strictly enough that the UI never crashes."""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA_VERSION:
        raise AwardsDataError("Desteklenmeyen ödül verisi sürümü")
    awards = data.get("awards")
    categories = data.get("categories")
    records = data.get("records")
    if not all(isinstance(rows, list) for rows in (awards, categories, records)):
        raise AwardsDataError("Ödül verisinde liste eksik")
    award_ids: set[str] = set()
    for award in awards:
        if not isinstance(award, dict) or not isinstance(award.get("id"), str):
            raise AwardsDataError("Geçersiz ödül kaydı")
        if award.get("kind") not in AWARD_KINDS:
            raise AwardsDataError(f"Geçersiz ödül türü: {award.get('id')}")
        award_ids.add(award["id"])
    category_ids: set[str] = set()
    for category in categories:
        if not isinstance(category, dict) or category.get("award") not in award_ids:
            raise AwardsDataError("Kategori bilinmeyen bir ödüle bağlı")
        if category.get("media") not in MEDIA_KINDS:
            raise AwardsDataError(f"Geçersiz kategori: {category.get('id')}")
        if category.get("group") not in CATEGORY_GROUPS:
            raise AwardsDataError(f"Geçersiz kategori grubu: {category.get('id')}")
        category_ids.add(category["id"])
    for record in records:
        if not isinstance(record, dict) or record.get("category") not in category_ids:
            raise AwardsDataError("Kayıt bilinmeyen bir kategoriye bağlı")
        if record.get("result") not in RESULTS:
            raise AwardsDataError("Geçersiz kayıt sonucu")
        if record.get("media") not in MEDIA_KINDS:
            raise AwardsDataError("Geçersiz kayıt türü")
        if not isinstance(record.get("year"), int) or not isinstance(
            record.get("title"), dict
        ):
            raise AwardsDataError("Kayıtta yıl ya da ad eksik")
        tmdb_id = record.get("tmdb_id")
        if tmdb_id is not None and (not isinstance(tmdb_id, int) or tmdb_id <= 0):
            raise AwardsDataError("Geçersiz TMDb kimliği")
    return data


def _read(path: Path) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as handle:
            return validate(json.load(handle))
    except (OSError, json.JSONDecodeError) as exc:
        raise AwardsDataError(str(exc)) from exc


@dataclass(frozen=True)
class AwardsQuery:
    """What the awards page currently shows; empty strings mean "all"."""

    media: str = "movie"
    award: str = ""
    category: str = ""
    kind: str = ""
    include_nominees: bool = False
    text: str = ""
    hide_watched: bool = False


@dataclass
class WatchedIndex:
    """Watched library items, matched by TMDb id or by normalized title."""

    ids: set[tuple[str, int]] = field(default_factory=set)
    titles: set[tuple[str, str]] = field(default_factory=set)

    def add(self, media: str, tmdb_id: int | None, *titles: str | None) -> None:
        if tmdb_id:
            self.ids.add((media, int(tmdb_id)))
        for title in titles:
            key = normalize_title(title or "")
            if key:
                self.titles.add((media, key))

    def contains(self, record: Mapping[str, Any]) -> bool:
        media = record.get("media", "")
        tmdb_id = record.get("tmdb_id")
        if tmdb_id and (media, tmdb_id) in self.ids:
            return True
        title = record.get("title") or {}
        return any(
            (media, normalize_title(str(value))) in self.titles
            for value in title.values()
            if value
        )


class AwardsCatalog:
    """Read-only queries over one validated snapshot."""

    def __init__(self, data: dict[str, Any]) -> None:
        validate(data)
        self.sample = bool(data.get("sample", False))
        self.generated = str(data.get("generated", ""))
        self._awards = {award["id"]: award for award in data["awards"]}
        self._award_order = [award["id"] for award in data["awards"]]
        self._categories = {row["id"]: row for row in data["categories"]}
        self._records: list[dict[str, Any]] = []
        seen: dict[str, int] = {}
        for raw in data["records"]:
            record = dict(raw)
            base = "|".join(
                (
                    record["category"],
                    str(record["year"]),
                    str(record["title"].get("original") or ""),
                    str(record.get("person") or ""),
                )
            )
            count = seen.get(base, 0)
            seen[base] = count + 1
            record["id"] = base if count == 0 else f"{base}|{count}"
            self._records.append(record)
        self._by_id = {record["id"]: record for record in self._records}

    @property
    def record_count(self) -> int:
        return len(self._records)

    # Loading -------------------------------------------------------------

    @classmethod
    def load(cls, user_dir: Path | None = None) -> AwardsCatalog:
        """Prefer a valid, newer user snapshot; otherwise use the bundled one."""
        bundled = _read(BUNDLED_PATH)
        if user_dir is not None:
            candidate = user_dir / USER_FILE_NAME
            if candidate.is_file():
                try:
                    user = _read(candidate)
                except AwardsDataError:
                    user = None
                if user is not None and str(user.get("generated", "")) >= str(
                    bundled.get("generated", "")
                ):
                    return cls(user)
        return cls(bundled)

    # Awards and categories ----------------------------------------------

    def awards(self) -> list[dict[str, Any]]:
        return [self._awards[award_id] for award_id in self._award_order]

    def award(self, award_id: str) -> dict[str, Any] | None:
        return self._awards.get(award_id)

    def award_media(self, award_id: str) -> tuple[str, ...]:
        award = self._awards.get(award_id)
        media = award.get("media") if award else None
        if isinstance(media, list) and media:
            return tuple(kind for kind in media if kind in MEDIA_KINDS)
        return MEDIA_KINDS

    def award_groups(self) -> list[tuple[str, list[dict[str, Any]]]]:
        """``featured`` first, then regions; each award appears once."""
        groups: dict[str, list[dict[str, Any]]] = {"featured": []}
        groups.update({region: [] for region in REGIONS})
        for award in self.awards():
            key = "featured" if award.get("featured") else region_of(
                award.get("country")
            )
            groups[key].append(award)
        return [(key, items) for key, items in groups.items() if items]

    def category(self, category_id: str) -> dict[str, Any] | None:
        return self._categories.get(category_id)

    def categories_for(self, award_id: str, media: str) -> list[str]:
        """Category ids of one award, or ``group:<name>`` values for all awards."""
        if not award_id:
            return [GROUP_PREFIX + group for group in GENERIC_GROUPS.get(media, ())]
        rows = [
            row
            for row in self._categories.values()
            if row["award"] == award_id and row["media"] == media
        ]
        rows.sort(key=lambda row: (row.get("order", 0), row["id"]))
        return [row["id"] for row in rows]

    # Records -------------------------------------------------------------

    def record(self, record_id: str) -> dict[str, Any] | None:
        return self._by_id.get(record_id)

    def _matches_text(self, record: Mapping[str, Any], needle: str) -> bool:
        if not needle:
            return True
        category = self._categories.get(record["category"], {})
        award = self._awards.get(record["award"], {})
        haystack: list[str] = [str(record.get("person") or "")]
        for value in (
            record.get("title"),
            record.get("ceremony"),
            category.get("name"),
            award.get("name"),
        ):
            if isinstance(value, Mapping):
                haystack.extend(str(text) for text in value.values())
        return any(needle in normalize_title(text) for text in haystack)

    def query(
        self, query: AwardsQuery, watched: WatchedIndex | None = None
    ) -> list[dict[str, Any]]:
        """Matching records, newest ceremony first, winners before nominees."""
        needle = normalize_title(query.text.strip())
        group = (
            query.category[len(GROUP_PREFIX) :]
            if query.category.startswith(GROUP_PREFIX)
            else ""
        )
        rows: list[dict[str, Any]] = []
        for record in self._records:
            if record["media"] != query.media:
                continue
            if query.award and record["award"] != query.award:
                continue
            if query.kind:
                award = self._awards.get(record["award"], {})
                if award.get("kind") != query.kind:
                    continue
            if group:
                category = self._categories.get(record["category"], {})
                if category.get("group") != group:
                    continue
            elif query.category and record["category"] != query.category:
                continue
            if not query.include_nominees and record["result"] != "winner":
                continue
            if query.hide_watched and watched is not None and watched.contains(record):
                continue
            if not self._matches_text(record, needle):
                continue
            rows.append(record)
        return self._sorted(rows)

    def _sorted(self, rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
        """Newest ceremony first; then award, category order and winners first."""

        def secondary(record: Mapping[str, Any]) -> tuple:
            category = self._categories.get(record["category"], {})
            award_rank = (
                self._award_order.index(record["award"])
                if record["award"] in self._awards
                else len(self._award_order)
            )
            return (
                award_rank,
                category.get("order", 0),
                record["result"] != "winner",
                normalize_title(str(record["title"].get("original") or "")),
            )

        ordered = sorted(rows, key=secondary)
        return sorted(
            ordered,
            key=lambda record: (int(record["year"]), str(record.get("date", ""))),
            reverse=True,
        )

    def nominees(self, record: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Everyone in the same category and year, winners first."""
        rows = [
            row
            for row in self._records
            if row["category"] == record["category"] and row["year"] == record["year"]
        ]
        return self._sorted(rows)

    def ceremony_winners(self, record: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Winners of the other categories at the same award and year."""
        rows = [
            row
            for row in self._records
            if row["award"] == record["award"]
            and row["year"] == record["year"]
            and row["category"] != record["category"]
            and row["result"] == "winner"
        ]
        return self._sorted(rows)

    def other_awards(self, record: Mapping[str, Any]) -> list[dict[str, Any]]:
        """The same person's (or, for a work award, the same work's) other rows."""
        person = record.get("person")
        work = normalize_title(str(record["title"].get("original") or ""))
        rows = []
        for row in self._records:
            if row["id"] == record["id"]:
                continue
            if person:
                if row.get("person") != person:
                    continue
            elif row.get("person") or (
                normalize_title(str(row["title"].get("original") or "")) != work
                or row["media"] != record["media"]
            ):
                continue
            rows.append(row)
        return self._sorted(rows)

    def picks(
        self,
        rows: Iterable[Mapping[str, Any]],
        watched: WatchedIndex | None,
        round_index: int,
        size: int = 3,
    ) -> list[dict[str, Any]]:
        """Up to ``size`` distinct unwatched winning works, rotating per round."""
        pool: list[dict[str, Any]] = []
        seen: set[str] = set()
        for row in rows:
            if row["result"] != "winner":
                continue
            if watched is not None and watched.contains(row):
                continue
            key = normalize_title(str(row["title"].get("original") or ""))
            if key in seen:
                continue
            seen.add(key)
            pool.append(dict(row))
        if not pool:
            return []
        start = (max(round_index, 0) * size) % len(pool)
        count = min(size, len(pool))
        return [pool[(start + offset) % len(pool)] for offset in range(count)]


def _year(value: str | None) -> int:
    try:
        return int((value or "")[:4])
    except ValueError:
        return 0


def resolve_tmdb_id(client: Any, record: Mapping[str, Any]) -> int | None:
    """Find a record's TMDb id by title when the snapshot has none.

    Only an exact (normalized) title match counts, so a vague search never
    opens the wrong film. Award years trail release years, so a release up to
    two years before the ceremony (or in the same year) is preferred.
    """
    tmdb_id = record.get("tmdb_id")
    if isinstance(tmdb_id, int) and tmdb_id > 0:
        return tmdb_id
    title = record.get("title") or {}
    queries: list[str] = []
    for key in ("original", "en", "tr"):
        text = str(title.get(key) or "").strip()
        if text and text not in queries:
            queries.append(text)
    wanted = {normalize_title(text) for text in queries}
    award_year = int(record.get("year") or 0)
    is_tv = record.get("media") == "tv"
    fallback: int | None = None
    for text in queries:
        results = client.search_tv(text) if is_tv else client.search_movie(text)
        for item in getattr(results, "results", []) or []:
            if is_tv:
                names = (item.name, item.original_name)
            else:
                names = (item.title, item.original_title)
            if not any(normalize_title(name or "") in wanted for name in names):
                continue
            released = _year(item.first_air_date if is_tv else item.release_date)
            if is_tv or not award_year or award_year - 2 <= released <= award_year:
                return int(item.id)
            if fallback is None:
                fallback = int(item.id)
    return fallback
