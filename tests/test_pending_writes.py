"""What the user did is saved even when the page or the app closes at once."""

from datetime import date
from threading import Event

import pytest

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import EpisodeProgress, FollowedPerson, MediaType
from izlek.repositories.local import (
    EpisodeRepository,
    MediaRepository,
    SeasonRepository,
    UserMediaRepository,
)
from izlek.services.continue_watching import ContinueWatchingService
from izlek.services.favorites import FavoritesService
from izlek.services.movie_library import MovieLibraryService
from izlek.services.quick_library import QuickLibraryService
from izlek.services.tv_detail import TvDetailService
from izlek.ui.controllers.continue_watching_controller import ContinueWatchingController
from izlek.ui.controllers.favorites_controller import FavoritesController
from izlek.ui.controllers.movie_library_controller import MovieLibraryController
from izlek.ui.controllers.quick_library_controller import QuickLibraryController
from test_franchises_ui import _controller as series_controller
from test_franchises_ui import _seed as seed_series
from test_franchises_ui import _settle
from test_franchises_ui import _wait_for as wait_for
from test_people_ui import _controller as people_controller
from test_people_ui import _seed as seed_people
from test_tv_detail import FakeImages


def hold(controller):
    """Occupy the worker the way a slow TMDb refresh does."""
    gate = Event()
    controller._executor.submit(gate.wait, 5)
    return gate


def close(controller, gate):
    """Close while the write is still queued behind the busy worker."""
    shutdown = controller._executor.shutdown

    def release_late(**options):
        # Queued work is dropped, or kept, before the worker becomes free.
        shutdown(**{**options, "wait": False})
        gate.set()
        shutdown(wait=True)

    controller._executor.shutdown = release_late
    controller.close()


LEAVE = {
    "leave": lambda controller, gate: (controller.cancelPending(), gate.set()),
    "refresh": lambda controller, gate: (controller.refresh(), gate.set()),
    "close": close,
}


@pytest.fixture
def library(tmp_path):
    engine = initialize_database(tmp_path / "writes.sqlite3")
    yield create_session_factory(engine)
    engine.dispose()


@pytest.mark.parametrize("how", LEAVE)
def test_series_page(tmp_path, how):
    engine, factory = seed_series(tmp_path)
    controller, _ = series_controller(factory)
    try:
        controller.refresh()
        assert _settle(controller)
        controller.openDetail("collection:1241")
        gate = hold(controller)
        controller.setWatched("movie", 672, True)
        LEAVE[how](controller, gate)
        controller._executor.shutdown(wait=True)
        with factory() as session:
            media = MediaRepository(session).get_by_tmdb(672, MediaType.MOVIE)
            assert media is not None and UserMediaRepository(session).get(media.id)
    finally:
        controller.close()
        engine.dispose()


@pytest.mark.parametrize("how", LEAVE)
def test_people_page(tmp_path, how):
    engine, factory = seed_people(tmp_path)
    controller, _ = people_controller(factory)
    try:
        controller.refresh()
        assert _settle(controller)
        gate = hold(controller)
        controller.follow(137427, "Denis Villeneuve", "director", "")
        # Two quick actions: the second must not replace the first.
        controller.follow(525, "Christopher Nolan", "director", "")
        LEAVE[how](controller, gate)
        controller._executor.shutdown(wait=True)
        with factory() as session:
            assert session.query(FollowedPerson).count() == 2
    finally:
        controller.close()
        engine.dispose()


def _movie(factory):
    with factory.begin() as session:
        MediaRepository(session).upsert(603, MediaType.MOVIE, "Matrix")


def _favorites(factory):
    return [(item.kind, item.tmdb_id) for item in FavoritesService(factory).list_all()]


def test_favorite_before_closing(library):
    _movie(library)
    controller = FavoritesController(FavoritesService(library))
    gate = hold(controller)
    controller.setFavorite("movie", 603, True)
    close(controller, gate)
    assert _favorites(library) == [("movie", 603)]


def test_favorite_on_a_library_card_before_closing(library):
    _movie(library)
    controller = MovieLibraryController(MovieLibraryService(library), FakeImages())
    gate = hold(controller)
    controller.setFavorite(603, True)
    close(controller, gate)
    assert _favorites(library) == [("movie", 603)]


def test_quick_add_before_closing(library):
    controller = QuickLibraryController(QuickLibraryService(library))
    gate = hold(controller)
    controller.add({"mediaType": "movie", "id": 603, "title": "Matrix"})
    close(controller, gate)
    assert "movie:603" in QuickLibraryService(library).states()


def test_continue_watching_before_closing(library):
    with library.begin() as session:
        show = MediaRepository(session).upsert(42, MediaType.TV, "Dizi")
        season = SeasonRepository(session).upsert(show.id, 1)
        for number in (1, 2):
            EpisodeRepository(session).upsert(
                season.id, number, air_date=date(2020, 1, number)
            )
        episode_id = EpisodeRepository(session).upsert(season.id, 1).id
    TvDetailService(None, library).set_status(42, "WATCHING")
    controller = ContinueWatchingController(
        ContinueWatchingService(library), TvDetailService(None, library), FakeImages()
    )
    controller.refresh()
    assert wait_for(lambda: not controller.busy, 3000) and controller.items
    gate = hold(controller)
    controller.markWatched(42, 1, 1)
    close(controller, gate)
    with library() as session:
        assert session.get(EpisodeProgress, episode_id).watched
