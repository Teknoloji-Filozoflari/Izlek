"""Build the awards snapshot from Wikidata (CC0).

Award definitions (names, notes, regions) come from the bundled snapshot;
categories, winners, nominees and TMDb ids come from Wikidata. Category names
and groups that were curated by hand are kept when Wikidata finds the same
category again. Used by the in-app "Update awards" button and by
``scripts/build_awards_snapshot.py``.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Iterable, Mapping
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from izlek.services.awards import SCHEMA_VERSION, normalize_title, validate

ENDPOINT = "https://query.wikidata.org/sparql"
# Wikimedia asks automated clients to identify themselves; no personal data.
USER_AGENT = (
    "izlek-awards-snapshot/1.0 (https://github.com/Teknoloji-Filozoflari/izlek)"
)
BATCH = 25
LINK = "wdt:P31|wdt:P279|wdt:P361|wdt:P1027"

Sparql = Callable[[str], list[dict[str, Any]]]


# Network -------------------------------------------------------------------


class WikidataError(RuntimeError):
    """Wikidata could not be reached or returned an unusable answer."""


class UpdateCancelled(RuntimeError):
    """The caller stopped the update before it finished."""


def run_sparql(
    query: str,
    retries: int = 4,
    client: httpx.Client | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict[str, Any]]:
    """POST one query; back off politely on rate limits and server errors."""
    owned = client is None
    http = client or httpx.Client(timeout=90, follow_redirects=False)
    delay = 5.0
    try:
        for attempt in range(retries + 1):
            try:
                response = http.post(
                    ENDPOINT,
                    data={"query": query, "format": "json"},
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/sparql-results+json",
                    },
                )
            except httpx.HTTPError as exc:
                if attempt == retries:
                    raise WikidataError(str(exc)) from exc
                wait = delay
            else:
                if response.status_code == 200:
                    try:
                        payload = response.json()
                    except ValueError as exc:
                        raise WikidataError("invalid JSON") from exc
                    return [
                        {key: cell.get("value", "") for key, cell in row.items()}
                        for row in payload.get("results", {}).get("bindings", [])
                    ]
                retryable = response.status_code in (429, 500, 502, 503, 504)
                if not retryable or attempt == retries:
                    raise WikidataError(f"HTTP {response.status_code}")
                retry_after = response.headers.get("Retry-After", "")
                wait = float(retry_after) if retry_after.isdigit() else delay
            sleep(wait)
            delay *= 2
    finally:
        if owned:
            http.close()
    return []


def _qid(uri: str) -> str:
    return uri.rsplit("/", 1)[-1] if uri else ""


def _chunks(items: list[str], size: int = BATCH) -> Iterable[list[str]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _values(qids: Iterable[str]) -> str:
    return " ".join(f"wd:{qid}" for qid in qids if re.fullmatch(r"Q\d+", qid))


def _literal(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


# Queries -------------------------------------------------------------------


def query_awards(titles: list[str], sparql: Sparql) -> dict[str, str]:
    """English Wikipedia article title -> Wikidata QID."""
    values = " ".join(f"{_literal(title)}@en" for title in titles)
    rows = sparql(
        f"""
        SELECT ?title ?item WHERE {{
          VALUES ?title {{ {values} }}
          ?article schema:about ?item ;
                   schema:isPartOf <https://en.wikipedia.org/> ;
                   schema:name ?title .
        }}"""
    )
    return {row["title"]: _qid(row["item"]) for row in rows}


def query_categories(award_qids: list[str], sparql: Sparql) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for chunk in _chunks(award_qids, 5):
        rows.extend(
            sparql(
                f"""
                SELECT DISTINCT ?award ?cat ?en ?tr WHERE {{
                  VALUES ?award {{ {_values(chunk)} }}
                  ?cat ({LINK})/({LINK})? ?award .
                  FILTER EXISTS {{ ?winner wdt:P166 ?cat }}
                  OPTIONAL {{ ?cat rdfs:label ?en FILTER(LANG(?en) = "en") }}
                  OPTIONAL {{ ?cat rdfs:label ?tr FILTER(LANG(?tr) = "tr") }}
                }}"""
            )
        )
    return rows


def query_records(
    category_qids: list[str],
    sparql: Sparql,
    pause: Callable[[float], None] = time.sleep,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for chunk in _chunks(category_qids):
        rows.extend(
            sparql(
                f"""
                SELECT ?cat ?subject ?result ?time ?work ?ceremony WHERE {{
                  VALUES ?cat {{ {_values(chunk)} }}
                  VALUES (?p ?ps ?result) {{
                    (p:P166 ps:P166 "winner") (p:P1411 ps:P1411 "nominee")
                  }}
                  ?subject ?p ?statement . ?statement ?ps ?cat .
                  OPTIONAL {{ ?statement pq:P585 ?time }}
                  OPTIONAL {{ ?statement pq:P1686 ?work }}
                  OPTIONAL {{ ?statement pq:P805 ?ceremony }}
                }}"""
            )
        )
        pause(1)
    return rows


def query_entities(
    qids: list[str],
    sparql: Sparql,
    pause: Callable[[float], None] = time.sleep,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for chunk in _chunks(qids, 200):
        rows.extend(
            sparql(
                f"""
                SELECT ?item ?en ?tr ?title ?movie ?tv ?human ?when WHERE {{
                  VALUES ?item {{ {_values(chunk)} }}
                  OPTIONAL {{ ?item rdfs:label ?en FILTER(LANG(?en) = "en") }}
                  OPTIONAL {{ ?item rdfs:label ?tr FILTER(LANG(?tr) = "tr") }}
                  OPTIONAL {{ ?item wdt:P1476 ?title }}
                  OPTIONAL {{ ?item wdt:P4947 ?movie }}
                  OPTIONAL {{ ?item wdt:P4983 ?tv }}
                  OPTIONAL {{ ?item wdt:P585 ?when }}
                  BIND(EXISTS {{ ?item wdt:P31 wd:Q5 }} AS ?human)
                }}"""
            )
        )
        pause(1)
    return rows


# Pure transform (unit-tested) -----------------------------------------------

_GROUP_RULES: tuple[tuple[tuple[str, ...], tuple[str, ...], str], ...] = (
    (("supporting",), ("actress",), "supporting_actress"),
    (("supporting",), ("actor",), "supporting_actor"),
    (("actress",), (), "actress"),
    (("actor",), (), "actor"),
    (("performance",), (), "performance"),
    (("direct",), (), "director"),
    (("screenplay",), (), "screenplay"),
    (("writing",), (), "screenplay"),
    (("international",), (), "international"),
    (("foreign",), (), "international"),
    (("not in the english",), (), "international"),
    (("animated",), (), "animated"),
    (("documentary",), (), "documentary"),
    (("limited",), (), "limited"),
    (("miniseries",), (), "limited"),
    (("series",), (), "series"),
)
_CRAFT = (
    "cinematography", "editing", "score", "song", "sound", "visual effects",
    "production design", "costume", "makeup",
)
_PICTURE = (
    "picture", "best film", "palme d'or", "golden lion", "golden bear",
    "golden orange", "golden boll", "golden shell", "outstanding drama series",
)


def guess_group(label: str) -> str:
    text = label.lower()
    for needed, also, group in _GROUP_RULES:
        if all(word in text for word in needed) and all(word in text for word in also):
            return group
    if any(word in text for word in _CRAFT):
        return "craft"
    if any(word in text for word in _PICTURE):
        return "picture"
    return "other"


def guess_media(label: str, award_media: list[str]) -> str:
    text = label.lower()
    if award_media == ["tv"] or any(
        word in text for word in ("series", "television", " tv ", "miniseries")
    ):
        return "tv"
    return "movie"


def short_name(label: str) -> str:
    """``Academy Award for Best Picture`` -> ``Best Picture``."""
    prefix, separator, rest = label.partition(" for ")
    if separator and re.search(r"\b(award|prize|emmy|globe)\b", prefix, re.I):
        return rest[:1].upper() + rest[1:]
    return label


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:60] or "category"


def _year(value: str) -> int:
    match = re.match(r"^[+]?(\d{4})", value or "")
    return int(match.group(1)) if match else 0


def _day(value: str) -> str:
    match = re.match(r"^[+]?(\d{4}-\d{2}-\d{2})", value or "")
    return match.group(1) if match else ""


def _tmdb(value: str) -> int | None:
    return int(value) if value and value.isdigit() and int(value) > 0 else None


def build_snapshot(
    base: Mapping[str, Any],
    award_qids: Mapping[str, str],
    category_rows: list[dict[str, str]],
    record_rows: list[dict[str, str]],
    entity_rows: list[dict[str, str]],
    today: str,
    since: int = 0,
) -> dict[str, Any]:
    """Turn raw SPARQL rows into a validated snapshot."""
    awards = [dict(award) for award in base["awards"]]
    by_title = {award.get("wikipedia_en"): award for award in awards}
    award_of_qid: dict[str, dict[str, Any]] = {}
    for title, qid in award_qids.items():
        award = by_title.get(title)
        if award is not None:
            award["wikidata"] = qid
            award_of_qid[qid] = award

    curated: dict[str, list[dict[str, Any]]] = {}
    for category in base["categories"]:
        curated.setdefault(category["award"], []).append(category)

    categories: dict[str, dict[str, Any]] = {}
    category_of_qid: dict[str, str] = {}
    for row in category_rows:
        award = award_of_qid.get(_qid(row.get("award", "")))
        cat_qid = _qid(row.get("cat", ""))
        label = row.get("en") or ""
        if award is None or not cat_qid or not label or cat_qid in category_of_qid:
            continue
        key = normalize_title(label)
        match = None
        for candidate in curated.get(award["id"], []):
            name = normalize_title(candidate["name"].get("en", ""))
            if name and name in key and (
                match is None
                or len(name) > len(normalize_title(match["name"].get("en", "")))
            ):
                match = candidate
        if match is not None and match["id"] not in categories:
            category = dict(match)
        else:
            english = short_name(label)
            category = {
                "id": f"{award['id']}.{_slug(english)}_{cat_qid.lower()}",
                "award": award["id"],
                "name": {"tr": row.get("tr") or english, "en": english},
                "media": guess_media(label, list(award.get("media") or [])),
                "group": guess_group(label),
                "order": 100 + len(categories),
            }
        category["wikidata"] = cat_qid
        categories[category["id"]] = category
        category_of_qid[cat_qid] = category["id"]

    entities: dict[str, dict[str, str]] = {}
    for row in entity_rows:
        qid = _qid(row.get("item", ""))
        if not qid:
            continue
        merged = entities.setdefault(qid, {})
        for key, value in row.items():
            if value and not merged.get(key):
                merged[key] = value

    def label(qid: str) -> dict[str, str]:
        entity = entities.get(qid, {})
        english = entity.get("en") or entity.get("title") or ""
        return {"tr": entity.get("tr") or english, "en": english}

    records: dict[tuple, dict[str, Any]] = {}
    for row in record_rows:
        category_id = category_of_qid.get(_qid(row.get("cat", "")))
        if category_id is None:
            continue
        category = categories[category_id]
        subject = _qid(row.get("subject", ""))
        subject_info = entities.get(subject, {})
        is_person = subject_info.get("human") == "true"
        work = _qid(row.get("work", "")) if is_person else subject
        if not work or not label(work)["en"]:
            continue
        ceremony = _qid(row.get("ceremony", ""))
        ceremony_info = entities.get(ceremony, {}) if ceremony else {}
        year = _year(row.get("time", "")) or _year(ceremony_info.get("when", ""))
        if not year or year < since:
            continue
        work_info = entities.get(work, {})
        tv_id = _tmdb(work_info.get("tv", ""))
        movie_id = _tmdb(work_info.get("movie", ""))
        media = "tv" if tv_id else "movie" if movie_id else category["media"]
        if media != category["media"]:
            continue
        title = label(work)
        title["original"] = work_info.get("title") or title["en"]
        award = next(
            item for item in awards if item["id"] == category["award"]
        )
        ceremony_name = label(ceremony) if ceremony else {}
        if not ceremony_name.get("en"):
            ceremony_name = {
                code: f"{award['name'].get(code) or award['name']['en']} {year}"
                for code in ("tr", "en")
            }
        record = {
            "award": award["id"],
            "category": category_id,
            "year": year,
            "date": _day(ceremony_info.get("when", "")) or str(year),
            "ceremony": ceremony_name,
            "media": media,
            "title": title,
            "person": label(subject)["en"] if is_person else None,
            "result": row.get("result", "winner"),
            "tmdb_id": tv_id if media == "tv" else movie_id,
        }
        key = (category_id, year, work, record["person"] or "")
        previous = records.get(key)
        if previous is None or (
            previous["result"] == "nominee" and record["result"] == "winner"
        ):
            records[key] = record

    used = {record["category"] for record in records.values()}
    kept_categories = [
        category for category in categories.values() if category["id"] in used
    ]
    kept_categories.sort(key=lambda row: (row["award"], row.get("order", 0)))
    ordered = sorted(
        records.values(),
        key=lambda row: (row["date"], row["category"], row["result"]),
    )
    snapshot = {
        "schema": SCHEMA_VERSION,
        "source": "Wikidata (CC0 1.0)",
        "sample": False,
        "generated": today,
        "awards": awards,
        "categories": kept_categories,
        "records": ordered,
    }
    return validate(snapshot)


# Command line --------------------------------------------------------------


Progress = Callable[[int, int], None]
STEPS = 4


def fetch_snapshot(
    base: Mapping[str, Any],
    sparql: Sparql = run_sparql,
    *,
    today: str | None = None,
    since: int = 0,
    progress: Progress | None = None,
    cancelled: Callable[[], bool] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> tuple[dict[str, Any], list[str]]:
    """Download awards from Wikidata and return ``(snapshot, missing_titles)``.

    ``progress(step, STEPS)`` is called before each of the four query steps and
    ``cancelled()`` is checked between them.
    """

    def step(number: int) -> None:
        if cancelled is not None and cancelled():
            raise UpdateCancelled
        if progress is not None:
            progress(number, STEPS)

    def pause(seconds: float) -> None:
        if cancelled is not None and cancelled():
            raise UpdateCancelled
        sleep(seconds)

    base = validate(base)
    titles = [award["wikipedia_en"] for award in base["awards"]]
    step(1)
    award_qids = query_awards(titles, sparql)
    if not award_qids:
        raise WikidataError("no awards found")
    missing = sorted(set(titles) - set(award_qids))
    step(2)
    category_rows = query_categories(sorted(set(award_qids.values())), sparql)
    category_qids = sorted({_qid(row["cat"]) for row in category_rows})
    step(3)
    record_rows = query_records(category_qids, sparql, pause)
    entity_qids = sorted(
        {
            _qid(row.get(key, ""))
            for row in record_rows
            for key in ("subject", "work", "ceremony")
            if row.get(key)
        }
    )
    step(4)
    entity_rows = query_entities(entity_qids, sparql, pause)
    if cancelled is not None and cancelled():
        raise UpdateCancelled
    snapshot = build_snapshot(
        base,
        award_qids,
        category_rows,
        record_rows,
        entity_rows,
        today=today or date.today().isoformat(),
        since=since,
    )
    if not snapshot["records"]:
        raise WikidataError("no records found")
    return snapshot, missing


def write_snapshot(snapshot: Mapping[str, Any], path: Path) -> None:
    """Write ``snapshot`` atomically so a half-written file is never read."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    temporary.replace(path)
