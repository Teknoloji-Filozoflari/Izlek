"""IMDb CSV exports are matched through TMDb /find and merged upgrade-only."""

import threading
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import (
    CustomList,
    CustomListItem,
    EpisodeProgress,
    MediaItem,
    MediaType,
    TmdbCacheEntry,
    TrackingStatus,
    UserMedia,
)
from izlek.services.imdb_import import (
    ImdbCancelled,
    ImdbLookupError,
    ImdbMatch,
    ImdbOptions,
    ImdbResolver,
    imdb_to_export,
    looks_like_imdb_csv,
    parse_imdb_csv,
    pick_match,
)
from izlek.services.transfer import TransferError, TransferService
from izlek.tmdb.client import NetworkError, NotFoundError
from izlek.tmdb.models import FindResults

RATINGS_CSV = (
    "Const,Your Rating,Date Rated,Title,Original Title,URL,Title Type,"
    "IMDb Rating,Runtime (mins),Year,Genres,Num Votes,Release Date,Directors\n"
    "tt0372784,9,2024-05-01,Batman Begins,Batman Begins,"
    "https://www.imdb.com/title/tt0372784/,Movie,8.2,140,2005,Action,1,"
    "2005-06-15,Christopher Nolan\n"
    "tt0903747,10,2024-06-02,Breaking Bad,Breaking Bad,"
    "https://www.imdb.com/title/tt0903747/,TV Series,9.5,49,2008,Drama,1,"
    "2008-01-20,\n"
    "tt0959621,8,2024-06-03,Pilot,Pilot,https://www.imdb.com/title/tt0959621/,"
    "TV Episode,8.2,58,2008,Drama,1,2008-01-20,Vince Gilligan\n"
    "tt9999999,7,2024-06-04,Unknown Film,Unknown Film,,Movie,7,90,2020,,1,,\n"
    "tt1234567,6,2024-06-05,Some Game,Some Game,,Video Game,7,,2019,,1,,\n"
    "nm0000001,5,2024-06-06,Not A Title,,,Movie,,,,,,,\n"
)

LIST_HEADER = (
    "Position,Const,Created,Modified,Description,Title,Original Title,URL,"
    "Title Type,IMDb Rating,Runtime (mins),Year,Genres,Num Votes,Release Date,"
    "Directors,Your Rating,Date Rated\n"
)
WATCHLIST_CSV = (
    LIST_HEADER
    + "2,tt0903747,2024-01-02,2024-01-02,,Breaking Bad,,,TV Series,9.5,49,2008,"
    ",1,,,,\n"
    + "1,tt0372784,2024-01-01,2024-01-01,,Batman Begins,,,Movie,8.2,140,2005,"
    ",1,,,,\n"
)

FIND = {
    "tt0372784": {"movie_results": [{"id": 272, "title": "Batman Begins"}]},
    "tt0903747": {"tv_results": [{"id": 1396, "name": "Breaking Bad"}]},
    "tt0959621": {
        "tv_episode_results": [
            {
                "id": 62085,
                "show_id": 1396,
                "season_number": 1,
                "episode_number": 1,
                "name": "Pilot",
            }
        ]
    },
}


class FakeClient:
    def __init__(self, answers=None, fail_on=None):
        self.answers = FIND if answers is None else answers
        self.fail_on = fail_on
        self.calls: list[str] = []
        self._lock = threading.Lock()

    def find_by_imdb(self, imdb_id):
        with self._lock:
            self.calls.append(imdb_id)
        if imdb_id == self.fail_on:
            raise NetworkError("offline")
        if imdb_id not in self.answers:
            return FindResults()
        return FindResults.model_validate(self.answers[imdb_id])


@pytest.fixture
def sessions(tmp_path):
    engine = initialize_database(tmp_path / "imdb.sqlite3")
    try:
        yield create_session_factory(engine)
    finally:
        engine.dispose()


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_detects_imdb_header_but_not_letterboxd():
    assert looks_like_imdb_csv(RATINGS_CSV.encode())
    assert looks_like_imdb_csv(("﻿" + WATCHLIST_CSV).encode())
    assert not looks_like_imdb_csv(b"Date,Name,Year,Letterboxd URI,Rating\n")
    assert not looks_like_imdb_csv(b"")


def test_parse_ratings_skips_games_and_bad_ids(tmp_path):
    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    parsed = parse_imdb_csv(path, path.read_bytes())
    assert parsed.kind == "ratings"
    assert parsed.skipped == 2
    assert [row.imdb_id for row in parsed.rows] == [
        "tt0372784",
        "tt0903747",
        "tt0959621",
        "tt9999999",
    ]
    first = parsed.rows[0]
    assert first.rating == 9
    assert first.year == 2005
    assert first.rated_at is not None and first.rated_at.date().isoformat() == (
        "2024-05-01"
    )


def test_parse_watchlist_and_list_kinds_follow_position(tmp_path):
    watchlist = write(tmp_path, "WATCHLIST.csv", WATCHLIST_CSV)
    parsed = parse_imdb_csv(watchlist, watchlist.read_bytes())
    assert parsed.kind == "watchlist"
    assert [row.imdb_id for row in parsed.rows] == ["tt0372784", "tt0903747"]

    other = write(tmp_path, "Favoriler.csv", WATCHLIST_CSV)
    assert parse_imdb_csv(other, other.read_bytes()).kind == "list"


def test_pick_match_prefers_the_title_type():
    both = FindResults.model_validate(
        {
            "movie_results": [{"id": 1, "title": "Film"}],
            "tv_results": [{"id": 2, "name": "Show"}],
        }
    )
    assert pick_match(both, "Movie") == ImdbMatch("MOVIE", 1, "Film")
    assert pick_match(both, "TV Mini Series") == ImdbMatch("TV", 2, "Show")
    episode = FindResults.model_validate(FIND["tt0959621"])
    assert pick_match(episode, "TV Episode") == ImdbMatch(
        "EPISODE", 1396, "Pilot", season=1, episode=1
    )
    assert pick_match(FindResults(), "Movie") is None


def test_resolver_caches_hits_and_misses(tmp_path, sessions):
    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    rows = parse_imdb_csv(path, path.read_bytes()).rows
    client = FakeClient()
    progress: list[tuple[int, int]] = []
    matches = ImdbResolver(client, sessions).resolve(
        rows, progress=lambda done, total: progress.append((done, total))
    )
    assert matches["tt0372784"] == ImdbMatch("MOVIE", 272, "Batman Begins")
    assert matches["tt9999999"] is None
    assert sorted(client.calls) == sorted(row.imdb_id for row in rows)
    assert progress[0] == (0, 4)
    assert progress[-1] == (4, 4)

    again = FakeClient()
    assert ImdbResolver(again, sessions).resolve(rows) == matches
    assert again.calls == []


def test_resolver_retries_old_misses(tmp_path, sessions):
    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    rows = parse_imdb_csv(path, path.read_bytes()).rows
    ImdbResolver(FakeClient(), sessions).resolve(rows)
    later = datetime.now() + timedelta(days=8)
    client = FakeClient()
    ImdbResolver(client, sessions, clock=lambda: later).resolve(rows)
    assert client.calls == ["tt9999999"]


def test_resolver_keeps_progress_when_tmdb_fails(tmp_path, sessions):
    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    rows = parse_imdb_csv(path, path.read_bytes()).rows
    with pytest.raises(ImdbLookupError):
        ImdbResolver(FakeClient(fail_on="tt0959621"), sessions, workers=1).resolve(
            rows
        )
    with sessions() as session:
        keys = set(session.scalars(select(TmdbCacheEntry.key)))
    assert {"imdb:tt0372784", "imdb:tt0903747"} <= keys
    assert "imdb:tt0959621" not in keys


def test_resolver_treats_not_found_as_miss(tmp_path):
    class Missing(FakeClient):
        def find_by_imdb(self, imdb_id):
            raise NotFoundError("missing")

    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    rows = parse_imdb_csv(path, path.read_bytes()).rows
    matches = ImdbResolver(Missing()).resolve(rows)
    assert set(matches.values()) == {None}


def test_resolver_can_be_cancelled(tmp_path, sessions):
    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    rows = parse_imdb_csv(path, path.read_bytes()).rows
    with pytest.raises(ImdbCancelled):
        ImdbResolver(FakeClient(), sessions, workers=1).resolve(
            rows, cancelled=lambda: True
        )


def test_list_can_go_to_a_named_list(tmp_path):
    path = write(tmp_path, "Favoriler.csv", WATCHLIST_CSV)
    parsed = parse_imdb_csv(path, path.read_bytes())
    matches = ImdbResolver(FakeClient()).resolve(parsed.rows)
    planned = imdb_to_export(parsed, matches)
    assert {record.status for record in planned.external.document.tracking} == {
        "PLANNED"
    }
    assert planned.suggested_list_name == "IMDb: Favoriler"

    listed = imdb_to_export(
        parsed, matches, ImdbOptions(destination="list", list_name="Klasikler")
    )
    document = listed.external.document
    assert document.tracking == []
    assert [item.name for item in document.lists] == ["Klasikler"]
    assert len(document.lists[0].items) == 2


def test_nothing_matched_is_an_error(tmp_path):
    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    parsed = parse_imdb_csv(path, path.read_bytes())
    with pytest.raises(Exception, match="hiçbiri TMDb'de eşleşmedi"):
        imdb_to_export(parsed, {})


def service_for(sessions, client=None):
    client = client or FakeClient()
    return TransferService(
        sessions, imdb_resolver_factory=lambda factory: ImdbResolver(client, factory)
    )


def test_preview_and_import_ratings(tmp_path, sessions):
    path = write(tmp_path, "ratings.csv", RATINGS_CSV)
    service = service_for(sessions)
    preview = service.preview_file(path)
    assert preview["source"] == "imdb"
    assert preview["imdb_kind"] == "ratings"
    assert preview["movies"] == 1
    assert preview["shows"] == 1
    assert preview["unmatched"] == 1
    assert preview["unmatched_titles"] == ["Unknown Film · 2020 · Movie"]
    assert preview["skipped"] == 2
    assert preview["rows"] == 6

    service.import_file(path)
    with sessions() as session:
        film = session.scalar(select(MediaItem).where(MediaItem.tmdb_id == 272))
        assert film is not None and film.media_type == MediaType.MOVIE
        state = session.get(UserMedia, film.id)
        assert state.status == TrackingStatus.WATCHED
        assert state.personal_rating == 9
        assert session.scalar(select(EpisodeProgress)) is not None


def test_import_never_lowers_a_watched_title(tmp_path, sessions):
    service = service_for(sessions)
    service.import_file(write(tmp_path, "ratings.csv", RATINGS_CSV))
    with sessions.begin() as session:
        film = session.scalar(select(MediaItem).where(MediaItem.tmdb_id == 272))
        state = session.get(UserMedia, film.id)
        state.personal_note = "Kendi notum"
        state.personal_rating = 7

    service.import_file(write(tmp_path, "WATCHLIST.csv", WATCHLIST_CSV))
    with sessions() as session:
        film = session.scalar(select(MediaItem).where(MediaItem.tmdb_id == 272))
        state = session.get(UserMedia, film.id)
        assert state.status == TrackingStatus.WATCHED
        assert state.personal_rating == 7
        assert state.personal_note == "Kendi notum"


def test_import_into_a_list(tmp_path, sessions):
    service = service_for(sessions)
    path = write(tmp_path, "Favoriler.csv", WATCHLIST_CSV)
    service.import_file(
        path, imdb_options=ImdbOptions(destination="list", list_name="Klasikler")
    )
    with sessions() as session:
        custom = session.scalar(
            select(CustomList).where(CustomList.name == "Klasikler")
        )
        assert custom is not None
        items = session.scalars(
            select(CustomListItem).where(CustomListItem.list_id == custom.id)
        ).all()
        assert len(items) == 2
        assert session.scalar(select(UserMedia.status)) is None


def test_imdb_needs_a_tmdb_token(tmp_path, sessions):
    service = TransferService(sessions, imdb_resolver_factory=lambda factory: None)
    with pytest.raises(TransferError, match="TMDb"):
        service.preview_file(write(tmp_path, "ratings.csv", RATINGS_CSV))


def test_letterboxd_csv_still_goes_to_letterboxd(tmp_path, sessions):
    path = write(
        tmp_path,
        "watched.csv",
        "Date,Name,Year,Letterboxd URI\n2024-01-01,Heat,1995,https://boxd.it/x\n",
    )
    with pytest.raises(TransferError) as error:
        service_for(sessions).preview_file(path)
    assert "IMDb" not in str(error.value)
