"""Movie detail metadata and local state with mocked TMDb HTTP."""

from concurrent.futures import Future
from datetime import timedelta
from pathlib import Path
from threading import Event

import httpx
import pytest
from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from sqlalchemy.exc import OperationalError

from izlek.app import create_application
from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaType, TrackingStatus, utc_now
from izlek.repositories.local import MediaRepository
from izlek.services.movie_detail import MovieDetailService
from izlek.tmdb.client import TmdbClient
from izlek.ui.controllers.movie_detail_controller import MovieDetailController
from izlek.ui.controllers.token_controller import TokenController
from test_tv_detail import ExistingTokenStore


def test_movie_detail_photo_cards_and_responsive_lower_layout(tmp_path):
    app = QGuiApplication.instance() or QGuiApplication([])
    payload = responses()
    payload["/3/movie/42/credits"]["cast"][0]["profile_path"] = "/actor.jpg"
    db = initialize_database(tmp_path / "layout.sqlite3")
    warnings = []

    def collect(kind, context, message):
        if kind in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg):
            warnings.append(message)

    def find_visual(item, name):
        if item.objectName() == name:
            return item
        for child in item.childItems():
            found = find_visual(child, name)
            if found is not None:
                return found
        return None

    previous = qInstallMessageHandler(collect)
    with httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload[request.url.path])
    )) as http:
        movie = MovieDetailController(
            MovieDetailService(TmdbClient(http, token="test-only"),
                               create_session_factory(db)),
            images=FakeImages(),
        )
        app, qml, window = create_application(
            token_controller=TokenController(store=ExistingTokenStore()),
            movie_controller=movie,
        )
        try:
            window.openMediaDetail("movie", 42)
            wait_for(app, lambda: not movie.busy
                     and bool(movie.detail["cast"][0].get("poster")))
            cast = window.findChild(QQuickItem, "movieCastGrid")
            photo = find_visual(cast, "movieActorPhoto")
            assert photo.property("source").toString()
            assert movie.detail["cast"][0]["profilePath"] == "/actor.jpg"
            info = window.findChild(QQuickItem, "movieProductionInfo")
            related = window.findChild(QQuickItem, "movieRelatedGrid")
            for width, height in ((1366, 768), (1920, 1080)):
                window.resize(width, height)
                app.processEvents()
                assert info.property("columns") == 3
                strip = find_visual(related, "movieRelatedStrip")
                assert strip.property("count") == 1
                assert strip.width() == related.width()
                assert strip.property("items")[0]["title"] == "Recommended Original"
            window.resize(900, 768)
            app.processEvents()
            assert info.property("columns") == 1
            movie.setStatus("PLANNED")
            wait_for(app, lambda: not movie.saving)
            assert movie.detail["cast"][0]["poster"]
            assert not warnings
        finally:
            window.close()
            movie.close()
            app.processEvents()
            qInstallMessageHandler(previous)
    db.dispose()


def responses():
    movie = {
        "id": 42,
        "title": "Türkçe Başlık",
        "original_title": "Original Film",
        "original_language": "en",
        "release_date": "2024-02-03",
        "runtime": 124,
        "vote_average": 7.6,
        "overview": "A film.",
        "poster_path": "/poster.jpg",
        "backdrop_path": "/backdrop.jpg",
        "genres": [{"id": 18, "name": "Dram"}],
        "production_companies": [{"id": 7, "name": "Studio"}],
        "production_countries": [{"iso_3166_1": "US", "name": "ABD"}],
    }
    return {
        "/3/movie/42": movie,
        "/3/movie/42/credits": {
            "id": 42,
            "cast": [{"id": 1, "name": "Actor", "character": "Lead", "order": 0}],
            "crew": [{"id": 2, "name": "Director", "job": "Director"}],
        },
        "/3/movie/42/videos": {
            "id": 42,
            "results": [
                {
                    "key": "abc_DEF-12",
                    "site": "YouTube",
                    "type": "Trailer",
                    "name": "Official Trailer",
                    "official": True,
                }
            ],
        },
        "/3/movie/42/similar": {
            "page": 1,
            "total_pages": 1,
            "total_results": 1,
            "results": [
                {"id": 10, "title": "Çeviri", "original_title": "Similar Original"}
            ],
        },
        "/3/movie/42/recommendations": {
            "page": 1,
            "total_pages": 1,
            "total_results": 1,
            "results": [
                {"id": 11, "title": "Çeviri", "original_title": "Recommended Original"}
            ],
        },
        "/3/movie/42/watch/providers": {
            "id": 42,
            "results": {
                "TR": {
                    "link": "https://www.themoviedb.org/movie/42/watch?locale=TR",
                    "flatrate": [{"provider_id": 8, "provider_name": "Stream A"}],
                }
            },
        },
    }


class FakeImages:
    def _done(self):
        future = Future()
        future.set_result(
            Path(__file__).resolve().parents[1]
            / "src/izlek/resources/images/poster-placeholder.svg"
        )
        return future

    def poster(self, path, size="grid"):
        return self._done()

    def backdrop(self, path):
        return self._done()

    def profile(self, path):
        return self._done()


def wait_for(application, predicate):
    for _ in range(100):
        application.processEvents()
        if predicate():
            return
        QTest.qWait(10)
    raise AssertionError("Timed out waiting for movie state")


def test_movie_database_failure_releases_loading_and_saving(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])

    class BrokenService:
        def cached(self, movie_id):
            raise OperationalError("SELECT", {}, Exception("locked"))

        load = cached

        def set_favorite(self, movie_id, value):
            return self.cached(movie_id)

        def close(self):
            pass

    controller = MovieDetailController(service=BrokenService(), images=FakeImages())
    try:
        controller.loadMovie(42)
        wait_for(application, lambda: not controller.busy)
        assert controller.error
        controller._detail = {"id": 42}
        controller.setFavorite(True)
        wait_for(application, lambda: not controller.saving)
        assert controller.feedback == "Değişiklik kaydedilemedi."
    finally:
        controller.close()


def test_switch_movie_while_saving_unlocks_new_page(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    QGuiApplication.instance() or QGuiApplication([])
    class Service:
        def close(self):
            pass

    controller = MovieDetailController(service=Service(), images=FakeImages())
    monkeypatch.setattr(controller, "_submit", lambda *args: None)
    try:
        controller._saving = True
        controller.loadMovie(42)
        assert not controller.saving
    finally:
        controller.close()


def test_movie_sections_save_metadata_and_personal_state_survives_restart(tmp_path):
    payloads = responses()
    paths = []
    online = True

    def respond(request):
        paths.append(request.url.path)
        if not online:
            raise httpx.ConnectError("offline")
        return httpx.Response(200, json=payloads[request.url.path])

    database_file = tmp_path / "izlek.sqlite3"
    engine = initialize_database(database_file)
    with httpx.Client(transport=httpx.MockTransport(respond)) as http_client:
        service = MovieDetailService(
            TmdbClient(http_client, token="test-only"),
            create_session_factory(engine),
        )
        detail = service.load(42)
        assert set(paths) == set(payloads)
        assert len(paths) == 6
        assert detail["title"] == "Original Film"
        assert detail["runtime"] == 124
        assert detail["genres"] == ["Dram"]
        assert detail["score"] == 7.6
        assert detail["cast"] == [
            {"id": 1, "name": "Actor", "character": "Lead", "profilePath": ""}
        ]
        assert detail["directors"] == ["Director"]
        assert detail["directorPeople"] == [
            {"id": 2, "name": "Director", "profilePath": ""}
        ]
        assert detail["companies"] == ["Studio"]
        assert detail["countries"] == ["ABD"]
        assert detail["providers"]["Abonelik"] == ["Stream A"]
        assert detail["trailerUrl"] == "https://www.youtube.com/watch?v=abc_DEF-12"
        assert detail["similar"][0]["title"] == "Similar Original"
        assert detail["recommendations"][0]["title"] == "Recommended Original"
        assert detail["status"] == ""
        assert detail["favorite"] is False

        assert service.set_favorite(42, True)["status"] == ""
        assert service.set_status(42, "PLANNED")["status"] == "PLANNED"
        assert service.set_status(42, "WATCHING")["status"] == "WATCHING"
        watched = service.set_status(42, "WATCHED")
        assert watched["status"] == "WATCHED"
        assert watched["rewatchCount"] == 0
        assert watched["watchedAt"]
        rewatched = service.set_status(42, "WATCHED")
        assert rewatched["rewatchCount"] == 1
        assert service.cached(42)["favorite"] is True
        assert service.add_to_list(42, "Hafta Sonu")["lists"] == ["Hafta Sonu"]
        assert service.add_to_list(42, "hafta sonu")["lists"] == ["Hafta Sonu"]

        payloads["/3/movie/42"]["original_title"] = "Renamed Original"
        refreshed = service.load(42)
        assert refreshed["title"] == "Renamed Original"
        assert refreshed["status"] == "WATCHED"
        assert refreshed["favorite"] is True
        assert refreshed["lists"] == ["Hafta Sonu"]
        with create_session_factory(engine)() as session:
            media = MediaRepository(session).get_by_tmdb(42, MediaType.MOVIE)
            assert media.last_synced_at is not None
            assert media.metadata_json["detail"]["original_title"] == "Renamed Original"
        service.close()
    engine.dispose()

    reopened_engine = initialize_database(database_file)
    with httpx.Client(transport=httpx.MockTransport(respond)) as http_client:
        reopened = MovieDetailService(
            TmdbClient(http_client, token="test-only"),
            create_session_factory(reopened_engine),
        )
        online = False
        cached = reopened.load(42)
        assert cached["title"] == "Renamed Original"
        assert cached["status"] == "WATCHED"
        assert cached["favorite"] is True
        assert cached["lists"] == ["Hafta Sonu"]
        reopened.close()
    reopened_engine.dispose()


def test_movie_controller_actions_update_qml_state(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])
    payloads = responses()
    engine = initialize_database(tmp_path / "izlek.sqlite3")
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=payloads[request.url.path])
        )
    ) as http_client:
        service = MovieDetailService(
            TmdbClient(http_client, token="test-only"),
            create_session_factory(engine),
        )
        controller = MovieDetailController(service=service, images=FakeImages())
        try:
            controller.loadMovie(42)
            wait_for(application, lambda: not controller.busy)
            assert controller.detail["title"] == "Original Film"
            assert controller.detail["providerLink"] == (
                "https://www.themoviedb.org/movie/42/watch?locale=TR"
            )
            controller.setStatus("PLANNED")
            wait_for(application, lambda: not controller.saving)
            assert controller.detail["status"] == "PLANNED"
            controller.setFavorite(True)
            wait_for(application, lambda: not controller.saving)
            assert controller.detail["favorite"] is True
            controller.addToList("My List")
            wait_for(application, lambda: not controller.saving)
            assert controller.detail["lists"] == ["My List"]
            controller.removeFromLibrary()
            wait_for(application, lambda: not controller.saving)
            assert not controller.detail["status"]
            assert controller.detail["favorite"] is True
            assert controller.detail["lists"] == ["My List"]
            assert service.cached(42)["status"] == ""
            controller.setStatus("PLANNED")
            wait_for(application, lambda: not controller.saving)
            assert controller.detail["status"] == "PLANNED"
            opened = []
            monkeypatch.setattr(
                QDesktopServices, "openUrl", lambda url: opened.append(url.toString())
            )
            controller.openTrailer()
            assert opened == ["https://www.youtube.com/watch?v=abc_DEF-12"]
            controller.openProviderLink()
            assert opened[-1] == "https://www.themoviedb.org/movie/42/watch?locale=TR"
        finally:
            controller.close()
    engine.dispose()


def test_optional_movie_section_failure_keeps_main_detail(tmp_path):
    payloads = responses()

    def respond(request):
        if request.url.path.endswith("/credits"):
            return httpx.Response(503)
        return httpx.Response(200, json=payloads[request.url.path])

    engine = initialize_database(tmp_path / "izlek.sqlite3")
    with httpx.Client(transport=httpx.MockTransport(respond)) as http_client:
        service = MovieDetailService(
            TmdbClient(http_client, token="test-only"),
            create_session_factory(engine),
        )
        try:
            detail = service.load(42)
            assert detail["title"] == "Original Film"
            assert detail["cast"] == []
            assert detail["trailerUrl"]
        finally:
            service.close()
    engine.dispose()


def test_movie_controller_uses_fresh_cache_then_refreshes_stale_in_background(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])
    payloads = responses()
    paths = []
    block_refresh = False
    release_refresh = Event()

    def respond(request):
        paths.append(request.url.path)
        if block_refresh:
            assert release_refresh.wait(timeout=2)
        return httpx.Response(200, json=payloads[request.url.path])

    engine = initialize_database(tmp_path / "izlek.sqlite3")
    factory = create_session_factory(engine)
    with httpx.Client(transport=httpx.MockTransport(respond)) as http_client:
        service = MovieDetailService(
            TmdbClient(http_client, token="test-only"), factory
        )
        service.load(42)
        service.set_status(42, "WATCHED")
        service.set_favorite(42, True)
        controller = MovieDetailController(service=service, images=FakeImages())
        try:
            paths.clear()
            controller.loadMovie(42)
            wait_for(
                application,
                lambda: (
                    not controller.busy
                    and controller.detail.get("title") == "Original Film"
                ),
            )
            QTest.qWait(50)
            assert paths == []

            with factory.begin() as session:
                media = MediaRepository(session).get_by_tmdb(42, MediaType.MOVIE)
                media.last_synced_at = utc_now() - timedelta(hours=25)
            payloads["/3/movie/42"]["original_title"] = "Background Refresh"
            block_refresh = True
            controller.loadMovie(42)
            wait_for(
                application,
                lambda: (
                    not controller.busy
                    and controller.detail.get("title") == "Original Film"
                ),
            )
            assert controller.detail["status"] == TrackingStatus.WATCHED
            assert controller.detail["favorite"] is True
            release_refresh.set()
            wait_for(
                application,
                lambda: controller.detail.get("title") == "Background Refresh",
            )
            assert paths
            assert controller.detail["status"] == TrackingStatus.WATCHED
            assert controller.detail["favorite"] is True
        finally:
            release_refresh.set()
            controller.close()
    engine.dispose()


def test_movie_controller_ignores_result_after_page_cancel(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])
    started = Event()
    release = Event()

    class SlowService:
        client = object()

        def cached(self, movie_id):
            return None

        def load(self, movie_id):
            started.set()
            assert release.wait(timeout=2)
            return {"id": movie_id, "title": "Geç gelen sonuç"}

        def close(self):
            pass

    controller = MovieDetailController(service=SlowService(), images=FakeImages())
    try:
        controller.loadMovie(42)
        assert started.wait(timeout=1)
        controller.cancelPending()
        release.set()
        QTest.qWait(50)
        application.processEvents()
        assert controller.detail == {}
        assert controller.busy is False
    finally:
        release.set()
        controller.close()


@pytest.mark.parametrize("failure", ["offline", "timeout", "not-found"])
def test_stale_movie_cache_survives_refresh_failure(tmp_path, monkeypatch, failure):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    application = QGuiApplication.instance() or QGuiApplication([])
    payloads = responses()
    failing = False

    def respond(request):
        if failing:
            if failure == "offline":
                raise httpx.ConnectError("offline")
            if failure == "timeout":
                raise httpx.ReadTimeout("timeout")
            return httpx.Response(404)
        return httpx.Response(200, json=payloads[request.url.path])

    engine = initialize_database(tmp_path / f"{failure}.sqlite3")
    factory = create_session_factory(engine)
    with httpx.Client(transport=httpx.MockTransport(respond)) as http_client:
        service = MovieDetailService(
            TmdbClient(http_client, token="test-only"), factory
        )
        service.load(42)
        with factory.begin() as session:
            media = MediaRepository(session).get_by_tmdb(42, MediaType.MOVIE)
            media.last_synced_at = utc_now() - timedelta(hours=25)
        failing = True
        controller = MovieDetailController(service=service, images=FakeImages())
        try:
            controller.loadMovie(42)
            wait_for(
                application,
                lambda: not controller.busy and bool(controller.detail),
            )
            QTest.qWait(100)
            application.processEvents()
            assert controller.detail["title"] == "Original Film"
            assert controller.error == ""
        finally:
            controller.close()
    engine.dispose()


def test_trailer_prefers_ui_language_then_official():
    from izlek.services.movie_detail import _trailer_url
    from izlek.tmdb.models import MovieVideos

    videos = MovieVideos.model_validate({"id": 1, "results": [
        {"key": "enOfficial", "site": "YouTube", "type": "Trailer", "name": "a",
         "official": True, "iso_639_1": "en"},
        {"key": "trTrailer", "site": "YouTube", "type": "Trailer", "name": "b",
         "iso_639_1": "tr"},
    ]})
    assert _trailer_url(videos, "tr-TR").endswith("trTrailer")
    assert _trailer_url(videos, "de-DE").endswith("enOfficial")


def test_empty_localized_overview_uses_english():
    from izlek.services.movie_detail import with_overview_fallback
    from izlek.tmdb.client import NetworkError
    from izlek.tmdb.models import MovieDetail

    local = MovieDetail.model_validate(
        {"id": 5, "title": "Başlık", "original_title": "Title", "overview": ""}
    )
    calls = []

    def english(movie_id, *, language):
        calls.append((movie_id, language))
        return local.model_copy(update={"overview": "English story"})

    assert with_overview_fallback(local, english, "tr-TR").overview == "English story"
    assert calls == [(5, "en-US")]
    assert with_overview_fallback(local, english, "en-US").overview == ""

    def offline(movie_id, *, language):
        raise NetworkError("offline")

    assert with_overview_fallback(local, offline, "tr-TR").overview == ""
