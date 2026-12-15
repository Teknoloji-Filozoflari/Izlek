"""Offline award catalogue, its snapshot file and the Wikidata snapshot script."""

import copy
import json
from types import SimpleNamespace

import httpx
import pytest
from scripts.build_awards_snapshot import main as snapshot_main

from izlek.services.awards import (
    BUNDLED_PATH,
    AwardsCatalog,
    AwardsDataError,
    AwardsQuery,
    WatchedIndex,
    format_date,
    normalize_title,
    resolve_tmdb_id,
    validate,
)
from izlek.services.awards_wikidata import (
    UpdateCancelled,
    WikidataError,
    build_snapshot,
    fetch_snapshot,
    guess_group,
    guess_media,
    run_sparql,
    short_name,
    write_snapshot,
)


@pytest.fixture(scope="module")
def raw():
    return json.loads(BUNDLED_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def catalog(raw):
    return AwardsCatalog(copy.deepcopy(raw))


def test_bundled_snapshot_is_valid_and_covers_featured_awards(raw):
    validate(raw)
    featured = [award["id"] for award in raw["awards"] if award["featured"]]
    assert featured == [
        "oscar", "golden_globe", "emmy", "bafta", "cannes", "berlin", "venice",
        "golden_orange",
    ]
    assert all(award.get("wikipedia_en") for award in raw["awards"])
    ids = [category["id"] for category in raw["categories"]]
    assert len(ids) == len(set(ids))


def test_default_query_lists_film_winners_newest_first(catalog):
    rows = catalog.query(AwardsQuery())
    assert rows
    assert {row["media"] for row in rows} == {"movie"}
    assert {row["result"] for row in rows} == {"winner"}
    years = [row["year"] for row in rows]
    assert years == sorted(years, reverse=True)
    assert rows[0]["award"] == "oscar" and rows[0]["title"]["en"] == "Anora"


def test_filters_by_award_category_kind_result_and_text(catalog):
    oscar = catalog.query(AwardsQuery(award="oscar"))
    assert oscar and {row["award"] for row in oscar} == {"oscar"}
    with_nominees = catalog.query(AwardsQuery(award="oscar", include_nominees=True))
    assert len(with_nominees) > len(oscar)
    pictures = catalog.query(AwardsQuery(award="oscar", category="oscar.best_picture"))
    assert [row["year"] for row in pictures] == [2025, 2024, 2023, 2020]
    actresses = catalog.query(AwardsQuery(category="group:actress"))
    assert {row["person"] for row in actresses} >= {"Emma Stone", "Merve Dizdar"}
    festivals = catalog.query(AwardsQuery(kind="festival"))
    assert {row["award"] for row in festivals} == {"cannes", "berlin", "venice"}
    found = catalog.query(AwardsQuery(text="dusus anatomisi"))
    assert found == []
    found = catalog.query(AwardsQuery(text="Düşüşün"))
    assert {row["title"]["en"] for row in found} == {"Anatomy of a Fall"}
    shows = catalog.query(AwardsQuery(media="tv", award="emmy"))
    assert shows[0]["title"]["en"] == "Shōgun"


def test_categories_follow_award_and_media(catalog):
    assert catalog.categories_for("", "movie")[0] == "group:picture"
    assert "group:series" in catalog.categories_for("", "tv")
    oscar = catalog.categories_for("oscar", "movie")
    assert len(oscar) == 14 and oscar[0] == "oscar.best_picture"
    assert catalog.categories_for("oscar", "tv") == []
    assert catalog.award_media("emmy") == ("tv",)
    groups = dict(catalog.award_groups())
    assert [award["id"] for award in groups["featured"]][0] == "oscar"
    assert "goya" in [award["id"] for award in groups["europe"]]
    assert "toronto" in [award["id"] for award in groups["north_america"]]


def test_detail_lists_nominees_festival_winners_and_other_awards(catalog):
    best_picture = catalog.query(
        AwardsQuery(award="oscar", category="oscar.best_picture")
    )[1]
    nominees = catalog.nominees(best_picture)
    assert nominees[0]["title"]["en"] == "Oppenheimer"
    assert nominees[0]["result"] == "winner"
    assert len(nominees) == 10
    others = {row["award"] for row in catalog.other_awards(best_picture)}
    assert others == {"bafta", "golden_globe"}

    palme = catalog.query(AwardsQuery(award="cannes", category="cannes.palme_dor"))[0]
    assert catalog.nominees(palme) == [palme]
    winners = catalog.ceremony_winners(palme)
    assert {row["category"] for row in winners} >= {
        "cannes.grand_prix", "cannes.jury_prize", "cannes.best_director",
    }
    murphy = next(
        row for row in catalog.query(AwardsQuery(text="Cillian")) if row["person"]
    )
    assert catalog.other_awards(murphy) == []


def test_watched_titles_are_hidden_and_skipped_by_picks(catalog):
    watched = WatchedIndex()
    watched.add("movie", None, "OPPENHEIMER")
    watched.add("movie", 999, None)
    everything = catalog.query(AwardsQuery())
    hidden = catalog.query(AwardsQuery(hide_watched=True), watched)
    assert len(hidden) < len(everything)
    assert all(row["title"]["en"] != "Oppenheimer" for row in hidden)
    first = catalog.picks(everything, watched, 0)
    second = catalog.picks(everything, watched, 1)
    assert len(first) == 3 and len(second) == 3
    titles = [row["title"]["original"] for row in first + second]
    assert "Oppenheimer" not in titles
    assert len(set(normalize_title(title) for title in titles)) == 6
    assert catalog.picks([], watched, 0) == []


def test_newer_user_snapshot_wins_and_broken_one_is_ignored(tmp_path, raw):
    newer = copy.deepcopy(raw)
    newer["generated"] = "2999-01-01"
    newer["sample"] = False
    (tmp_path / "awards.json").write_text(json.dumps(newer), encoding="utf-8")
    assert AwardsCatalog.load(tmp_path).sample is False
    (tmp_path / "awards.json").write_text("{broken", encoding="utf-8")
    assert AwardsCatalog.load(tmp_path).sample is True
    older = copy.deepcopy(raw)
    older["generated"] = "2000-01-01"
    older["sample"] = False
    (tmp_path / "awards.json").write_text(json.dumps(older), encoding="utf-8")
    assert AwardsCatalog.load(tmp_path).sample is True


@pytest.mark.parametrize(
    "mutate",
    [
        lambda data: data.update(schema=99),
        lambda data: data["awards"][0].update(kind="lottery"),
        lambda data: data["categories"][0].update(award="missing"),
        lambda data: data["categories"][0].update(group="nope"),
        lambda data: data["records"][0].update(result="maybe"),
        lambda data: data["records"][0].update(tmdb_id=-3),
        lambda data: data["records"][0].update(year="2024"),
    ],
)
def test_validation_rejects_broken_snapshots(raw, mutate):
    data = copy.deepcopy(raw)
    mutate(data)
    with pytest.raises(AwardsDataError):
        validate(data)


def test_dates_and_title_keys():
    months = [f"M{number}" for number in range(1, 13)]
    assert format_date("2024-03-10", months) == "10 M3 2024"
    assert format_date("2024-05", months) == "M5 2024"
    assert format_date("2024", months) == "2024"
    assert normalize_title("Bir Düşüşün Anatomisi!") == "birdususunanatomisi"
    assert normalize_title("IŞIK") == normalize_title("ışık")


class _SearchClient:
    def __init__(self, movies=(), shows=()):
        self.movies = list(movies)
        self.shows = list(shows)
        self.queries = []

    def search_movie(self, query):
        self.queries.append(("movie", query))
        return SimpleNamespace(results=self.movies)

    def search_tv(self, query):
        self.queries.append(("tv", query))
        return SimpleNamespace(results=self.shows)


def _movie(item_id, title, release, original=None):
    return SimpleNamespace(
        id=item_id, title=title, original_title=original or title, release_date=release
    )


def test_tmdb_lookup_needs_an_exact_title_and_prefers_the_award_window():
    record = {
        "media": "movie",
        "year": 2024,
        "tmdb_id": None,
        "title": {"tr": "Zavallılar", "en": "Poor Things", "original": "Poor Things"},
    }
    client = _SearchClient(
        movies=[
            _movie(1, "Poor Things", "1990-01-01"),
            _movie(2, "Poor Things 2", "2023-12-08"),
            _movie(3, "Poor Things", "2023-12-08"),
        ]
    )
    assert resolve_tmdb_id(client, record) == 3
    assert client.queries[0] == ("movie", "Poor Things")
    only_old = _SearchClient(movies=[_movie(1, "Poor Things", "1990-01-01")])
    assert resolve_tmdb_id(only_old, record) == 1
    nothing = _SearchClient(movies=[_movie(5, "Something Else", "2023-01-01")])
    assert resolve_tmdb_id(nothing, record) is None
    assert resolve_tmdb_id(nothing, {**record, "tmdb_id": 77}) == 77
    show = {"media": "tv", "year": 2024, "tmdb_id": None, "title": {"en": "Shōgun"}}
    tv_client = _SearchClient(
        shows=[SimpleNamespace(id=9, name="Shōgun", original_name="SHOGUN",
                               first_air_date="2024-02-27")]
    )
    assert resolve_tmdb_id(tv_client, show) == 9


def test_snapshot_script_helpers():
    assert short_name("Academy Award for Best Picture") == "Best Picture"
    bear = "Silver Bear for Best Director"
    assert short_name(bear) == bear
    supporting = "Academy Award for Best Supporting Actress"
    assert guess_group(supporting) == "supporting_actress"
    assert guess_group("Volpi Cup for Best Actor") == "actor"
    assert guess_group("Golden Lion") == "picture"
    assert guess_group("Academy Award for Best Cinematography") == "craft"
    limited = "Primetime Emmy Award for Outstanding Limited Series"
    assert guess_group(limited) == "limited"
    series = "Golden Globe Award for Best Television Series"
    assert guess_media(series, ["movie", "tv"]) == "tv"
    assert guess_media("Palme d'Or", ["movie"]) == "movie"


def test_snapshot_script_turns_sparql_rows_into_a_valid_snapshot(raw):
    wd = "http://www.wikidata.org/entity/"
    snapshot = build_snapshot(
        raw,
        {"Academy Awards": "Q19020", "Cannes Film Festival": "Q42369"},
        [
            {"award": wd + "Q19020", "cat": wd + "Q102427",
             "en": "Academy Award for Best Picture", "tr": "En İyi Film Oscarı"},
            {"award": wd + "Q19020", "cat": wd + "Q103916",
             "en": "Academy Award for Best Actor"},
            {"award": wd + "Q19020", "cat": wd + "Q500",
             "en": "Academy Award for Best Visual Effects"},
            {"award": wd + "Q42369", "cat": wd + "Q179808", "en": "Palme d'Or"},
            {"award": wd + "Q1", "cat": wd + "Q2", "en": "Unrelated"},
        ],
        [
            {"cat": wd + "Q102427", "subject": wd + "Q10", "result": "winner",
             "time": "2024-01-01T00:00:00Z", "ceremony": wd + "Q99"},
            {"cat": wd + "Q102427", "subject": wd + "Q11", "result": "nominee",
             "time": "2024-01-01T00:00:00Z"},
            {"cat": wd + "Q102427", "subject": wd + "Q10", "result": "nominee",
             "time": "2024-01-01T00:00:00Z"},
            {"cat": wd + "Q103916", "subject": wd + "Q20", "result": "winner",
             "time": "2024-01-01T00:00:00Z", "work": wd + "Q10"},
            {"cat": wd + "Q103916", "subject": wd + "Q21", "result": "winner",
             "time": "2024-01-01T00:00:00Z"},
            {"cat": wd + "Q179808", "subject": wd + "Q12", "result": "winner",
             "time": "1960-01-01T00:00:00Z"},
            {"cat": wd + "Q500", "subject": wd + "Q10", "result": "nominee"},
        ],
        [
            {"item": wd + "Q10", "en": "Oppenheimer", "title": "Oppenheimer",
             "movie": "872585"},
            {"item": wd + "Q11", "en": "Barbie", "tr": "Barbie"},
            {"item": wd + "Q12", "en": "La Dolce Vita", "title": "La dolce vita"},
            {"item": wd + "Q20", "en": "Cillian Murphy", "human": "true"},
            {"item": wd + "Q21", "en": "Somebody", "human": "true"},
            {"item": wd + "Q99", "en": "96th Academy Awards",
             "tr": "96. Akademi Ödülleri", "when": "2024-03-10T00:00:00Z"},
        ],
        today="2026-12-15",
        since=1990,
    )
    assert snapshot["sample"] is False
    oscar = next(award for award in snapshot["awards"] if award["id"] == "oscar")
    assert oscar["wikidata"] == "Q19020"
    categories = {category["id"]: category for category in snapshot["categories"]}
    assert set(categories) == {"oscar.best_picture", "oscar.best_actor"}
    assert categories["oscar.best_picture"]["name"]["tr"] == "En İyi Film"
    records = snapshot["records"]
    assert len(records) == 3
    winner = next(
        row for row in records
        if row["category"] == "oscar.best_picture" and row["result"] == "winner"
    )
    assert winner["tmdb_id"] == 872585
    assert winner["date"] == "2024-03-10"
    assert winner["ceremony"]["tr"] == "96. Akademi Ödülleri"
    nominee = next(row for row in records if row["title"]["en"] == "Barbie")
    assert nominee["ceremony"]["en"] == "Oscars 2024" and nominee["date"] == "2024"
    actor = next(row for row in records if row["category"] == "oscar.best_actor")
    assert actor["person"] == "Cillian Murphy"
    assert actor["title"]["original"] == "Oppenheimer"
    catalog = AwardsCatalog(snapshot)
    assert catalog.query(AwardsQuery(award="oscar"))


WD = "http://www.wikidata.org/entity/"


def _fake_sparql(records=True):
    calls = []

    def sparql(query):
        calls.append(query)
        if "schema:about" in query:
            return [{"title": "Academy Awards", "item": WD + "Q19020"}]
        if "FILTER EXISTS" in query:
            return [
                {"award": WD + "Q19020", "cat": WD + "Q102427",
                 "en": "Academy Award for Best Picture"}
            ]
        if "pq:P585" in query:
            if not records:
                return []
            return [
                {"cat": WD + "Q102427", "subject": WD + "Q10",
                 "result": "winner", "time": "2024-01-01T00:00:00Z"}
            ]
        if "wdt:P1476" in query:
            return [
                {"item": WD + "Q10", "en": "Oppenheimer",
                 "title": "Oppenheimer", "movie": "872585"}
            ]
        raise AssertionError(query)

    sparql.calls = calls
    return sparql


def test_fetch_snapshot_reports_progress_and_builds_a_catalog(raw):
    steps = []
    sparql = _fake_sparql()
    snapshot, missing = fetch_snapshot(
        raw,
        sparql,
        today="2026-12-15",
        progress=lambda step, total: steps.append((step, total)),
        sleep=lambda _seconds: None,
    )
    assert steps == [(1, 4), (2, 4), (3, 4), (4, 4)]
    assert len(sparql.calls) == 4
    assert "Academy Awards" not in missing and "Golden Globe Awards" in missing
    assert snapshot["sample"] is False and snapshot["generated"] == "2026-12-15"
    catalog = AwardsCatalog(snapshot)
    assert catalog.record_count == 1
    assert catalog.query(AwardsQuery(award="oscar"))[0]["tmdb_id"] == 872585


def test_fetch_snapshot_stops_when_cancelled_or_empty(raw):
    asked = []

    def cancelled():
        asked.append(True)
        return len(asked) > 2

    sparql = _fake_sparql()
    with pytest.raises(UpdateCancelled):
        fetch_snapshot(raw, sparql, cancelled=cancelled, sleep=lambda _s: None)
    assert len(sparql.calls) == 2
    with pytest.raises(WikidataError):
        fetch_snapshot(raw, _fake_sparql(records=False), sleep=lambda _s: None)
    with pytest.raises(WikidataError):
        fetch_snapshot(raw, lambda _query: [], sleep=lambda _s: None)


def test_run_sparql_retries_politely_and_reports_failures():
    seen = []
    waits = []

    def handler(request):
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(
            200,
            json={"results": {"bindings": [{"item": {"value": WD + "Q1"}}]}},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    rows = run_sparql("SELECT 1", client=client, sleep=waits.append)
    assert rows == [{"item": WD + "Q1"}]
    assert waits == [7.0]
    assert seen[0].headers["User-Agent"].startswith("izlek")
    assert b"format=json" in seen[0].content

    refused = httpx.Client(
        transport=httpx.MockTransport(lambda _request: httpx.Response(400))
    )
    with pytest.raises(WikidataError):
        run_sparql("SELECT 1", client=refused, sleep=waits.append)

    def offline(_request):
        raise httpx.ConnectError("offline")

    down = httpx.Client(transport=httpx.MockTransport(offline))
    with pytest.raises(WikidataError):
        run_sparql("SELECT 1", retries=1, client=down, sleep=lambda _s: None)


def test_write_snapshot_replaces_the_file_in_one_step(tmp_path, raw):
    target = tmp_path / "nested" / "awards.json"
    write_snapshot(raw, target)
    assert json.loads(target.read_text(encoding="utf-8")) == raw
    assert not list(target.parent.glob("*.tmp"))


def test_snapshot_script_writes_the_downloaded_file(tmp_path, capsys):
    output = tmp_path / "awards.json"
    code = snapshot_main(
        ["--output", str(output)], sparql=_fake_sparql(), sleep=lambda _s: None
    )
    assert code == 0
    written = json.loads(output.read_text(encoding="utf-8"))
    assert written["sample"] is False and len(written["records"]) == 1
    assert "oscar: 1" in capsys.readouterr().out
