"""Episode list: models, favourites, TMDb episode ratings and fast marking."""

import json

import httpx
from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QGuiApplication
from sqlalchemy import inspect, select

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import EpisodeProgress
from izlek.services.continue_watching import ContinueWatchingService
from izlek.services.transfer import TransferService
from izlek.services.tv_detail import TvDetailService
from izlek.tmdb.client import TmdbClient
from izlek.ui.controllers.episode_models import (
    FILTER_UNWATCHED,
    FILTER_WATCHED,
    EpisodeFilterModel,
    EpisodeListModel,
    episode_code,
    summarize,
)
from izlek.ui.controllers.tv_detail_controller import TvDetailController
from test_tv_detail import FakeImages, payloads, wait_for


def _rated_payloads():
    data = payloads()
    season = data["/3/tv/77/season/1"]
    season["episodes"][0].update(vote_average=8.44, vote_count=120, runtime=45)
    season["episodes"][1].update(vote_average=7.0, vote_count=0, runtime=50)
    return data


def _service(engine, data):
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=data[request.url.path])
        )
    )
    service = TvDetailService(
        TmdbClient(client, token="test-only"), create_session_factory(engine)
    )
    return service, client


def _rows():
    return [
        {"season": 1, "number": 1, "name": "Pilot", "aired": True, "runtime": 40,
         "rating": 8.0, "votes": 10, "watched": True},
        {"season": 1, "number": 2, "name": "Second", "aired": True, "runtime": 45,
         "rating": 9.2, "votes": 12, "favorite": True},
        {"season": 1, "number": 3, "name": "Future", "aired": False, "runtime": 50},
    ]


def test_episode_code_pads_season_and_number():
    assert episode_code(1, 5) == "S01E05"
    assert episode_code(0, 1) == "S00E01"
    assert episode_code(12, 104) == "S12E104"


def test_list_model_updates_rows_in_place_without_reset():
    QCoreApplication.instance() or QGuiApplication([])
    model = EpisodeListModel()
    model.set_items(_rows())
    resets, changes = [], []
    model.modelReset.connect(lambda: resets.append(True))
    model.dataChanged.connect(lambda first, last, roles: changes.append(first.row()))
    updated = _rows()
    updated[1]["watched"] = True
    model.set_items(updated)
    assert not resets
    assert changes == [1]
    assert model.update_item(1, 3, watched=True)
    assert changes == [1, 2]
    assert model.update_item(1, 3, watched=True)
    assert changes == [1, 2]  # an unchanged value sends no update
    assert not model.update_item(4, 1, watched=True)
    assert model.find(1, 3)["watched"] is True
    assert model.find(1, 3)["code"] == "S01E03"
    model.set_items(_rows()[:2])
    assert resets and model.count == 2


def test_filter_model_modes_and_search():
    QCoreApplication.instance() or QGuiApplication([])
    model = EpisodeListModel()
    model.set_items(_rows())
    proxy = EpisodeFilterModel(model)
    assert proxy.count == 3
    proxy.setMode(FILTER_WATCHED)
    assert proxy.count == 1
    proxy.setMode(FILTER_UNWATCHED)
    assert proxy.count == 2
    proxy.setMode(0)
    proxy.setSearch("sec")
    assert proxy.count == 1
    proxy.setSearch("s01e03")
    assert proxy.count == 1
    proxy.setSearch("")
    assert proxy.count == 3


def test_summary_uses_only_rated_and_aired_episodes():
    QCoreApplication.instance() or QGuiApplication([])
    model = EpisodeListModel()
    model.set_items(_rows())
    summary = summarize(model.items())
    assert summary["total"] == 3
    assert summary["watched"] == 1
    assert summary["favorites"] == 1
    assert summary["watchedMinutes"] == 40
    # Only the aired, unwatched second episode counts as time left.
    assert summary["remainingMinutes"] == 45
    assert summary["averageRating"] == 8.6
    assert summary["topRated"]["code"] == "S01E02"
    assert summarize([])["topRated"] is None


def test_ratings_and_favourites_are_stored_with_the_season(tmp_path):
    engine = initialize_database(tmp_path / "izlek.sqlite3")
    columns = {column["name"] for column in inspect(engine).get_columns("episode")}
    assert {"vote_average", "vote_count"} <= columns
    service, client = _service(engine, _rated_payloads())
    try:
        service.load(77)
        service.load_season(77, 1)
        first, second = service.cached_season(77, 1)
        assert (first["rating"], first["votes"], first["runtime"]) == (8.4, 120, 45)
        # A score with no votes is no rating at all.
        assert (second["rating"], second["votes"]) == (0, 0)
        service.set_episode_favorite(77, 1, 2, True)
        first, second = service.cached_season(77, 1)
        assert second["favorite"] is True and second["watched"] is False
        assert first["favorite"] is False
        service.set_episode_watched(77, 1, 2, True)
        assert service.cached_season(77, 1)[1]["favorite"] is True
        # A favourite alone does not put a planned show on Continue Watching.
        service.set_episode_watched(77, 1, 2, False)
        service.set_status(77, "PLANNED")
        assert ContinueWatchingService(create_session_factory(engine)).list_next() == []
    finally:
        service.close()
        client.close()
        engine.dispose()


def test_favourite_episode_survives_export_and_import(tmp_path):
    source_engine = initialize_database(tmp_path / "source.sqlite3")
    target_engine = initialize_database(tmp_path / "target.sqlite3")
    service, client = _service(source_engine, _rated_payloads())
    source = TransferService(create_session_factory(source_engine))
    target = TransferService(create_session_factory(target_engine))
    path = tmp_path / "backup.json"
    try:
        service.load(77)
        service.load_season(77, 1)
        service.set_episode_favorite(77, 1, 1, True)
        source.export_file(path)
        rows = json.loads(path.read_text(encoding="utf-8"))["episodes"]
        assert [row["favorite"] for row in rows] == [True]
        target.import_file(path)
        with create_session_factory(target_engine)() as session:
            progress = session.scalars(select(EpisodeProgress)).all()
            assert [(row.favorite, row.watched) for row in progress] == [(True, False)]
    finally:
        service.close()
        client.close()
        source.close()
        target.close()
        source_engine.dispose()
        target_engine.dispose()


def test_marks_apply_at_once_and_library_refresh_is_batched(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])
    engine = initialize_database(tmp_path / "izlek.sqlite3")
    service, client = _service(engine, _rated_payloads())
    controller = TvDetailController(service=service, images=FakeImages())
    refreshes = []
    controller.libraryChanged.connect(lambda: refreshes.append(True))
    try:
        controller.loadTv(77)
        wait_for(application, lambda: not controller.busy and not controller.seasonBusy)
        assert controller.episodes[0]["rating"] == 8.4
        controller.markEpisode(1, 1, True)
        controller.markEpisode(1, 2, True)
        # Both marks show before any write has finished.
        assert [item["watched"] for item in controller.episodes] == [True, True]
        assert controller.userState["watchedRegularEpisodeCount"] == 2
        assert not controller.saving
        controller.setEpisodeFavorite(1, 2, True)
        assert controller.episodes[1]["favorite"] is True
        assert controller.episodeSummary["favorites"] == 1
        wait_for(application, lambda: bool(refreshes))
        for _ in range(80):
            application.processEvents()
            QCoreApplication.processEvents()
        assert len(refreshes) == 1
        stored = service.cached_season(77, 1)
        assert [item["watched"] for item in stored] == [True, True]
        assert stored[1]["favorite"] is True
    finally:
        controller.close()
        client.close()
        engine.dispose()


def test_all_seasons_view_lists_every_season_in_order(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])
    engine = initialize_database(tmp_path / "izlek.sqlite3")
    service, client = _service(engine, _rated_payloads())
    controller = TvDetailController(service=service, images=FakeImages())
    try:
        controller.loadTv(77)
        wait_for(application, lambda: not controller.busy and not controller.seasonBusy)
        controller.selectAllSeasons()
        assert controller.showingAllSeasons
        wait_for(
            application,
            lambda: not controller.seasonBusy and len(controller.episodes) == 3,
        )
        assert [(item["season"], item["number"]) for item in controller.episodes] == [
            (1, 1), (1, 2), (2, 1)
        ]
        controller.markEpisode(2, 1, True)
        assert controller.episodes[2]["watched"] is True
        controller.selectSeason(2)
        assert not controller.showingAllSeasons
        wait_for(application, lambda: not controller.seasonBusy)
        assert [item["watched"] for item in controller.episodes] == [True]
    finally:
        controller.close()
        client.close()
        engine.dispose()
