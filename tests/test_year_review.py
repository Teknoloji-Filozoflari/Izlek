"""Year in review: local aggregation by calendar year."""

from datetime import UTC, date, datetime, timedelta, timezone

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaType, TrackingStatus
from izlek.repositories.local import (
    EpisodeRepository,
    MediaRepository,
    SeasonRepository,
    UserMediaRepository,
)
from izlek.services.year_review import YearReviewService


def _credits(cast=(), directors=()):
    return {
        "id": 1,
        "cast": [{"id": i, "name": name, "order": i} for i, name in enumerate(cast)],
        "crew": [{"id": 90, "name": name, "job": "Director"} for name in directors],
    }


def _meta(genres=(), cast=(), directors=()):
    return {
        "detail": {"genres": [{"name": name} for name in genres]},
        "credits": _credits(cast, directors),
    }


def _movie(session, tmdb_id, title, when, *, runtime=100, rating=None, **meta):
    media = MediaRepository(session).upsert(
        tmdb_id,
        MediaType.MOVIE,
        title,
        runtime=runtime,
        original_language=meta.pop("language", "en"),
        metadata_json=_meta(**meta),
    )
    users = UserMediaRepository(session)
    state = users.set_status(media.id, TrackingStatus.WATCHED)
    state.watched_at = when
    if rating:
        users.set_personal(media.id, rating, "")
    return media


def _show(session, tmdb_id, title, watches, *, runtime=50, **meta):
    media = MediaRepository(session).upsert(
        tmdb_id,
        MediaType.TV,
        title,
        original_language=meta.pop("language", "en"),
        metadata_json=_meta(**meta),
    )
    season = SeasonRepository(session).upsert(media.id, 1)
    episodes = EpisodeRepository(session)
    for number, when in enumerate(watches, start=1):
        episode = episodes.upsert(season.id, number, runtime=runtime)
        progress = episodes.set_watched(episode.id, True)
        progress.watched_at = when
    return media


def _factory(tmp_path):
    engine = initialize_database(tmp_path / "year.sqlite3")
    return engine, create_session_factory(engine)


def test_review_counts_only_the_chosen_year(tmp_path):
    engine, factory = _factory(tmp_path)
    with factory.begin() as session:
        _movie(
            session, 1, "Early", datetime(2026, 1, 3, 20), rating=8,
            genres=["Dram"], cast=["Ada", "Ben"], directors=["Kim"],
        )
        _movie(
            session, 2, "Late", datetime(2026, 12, 12, 21), rating=10,
            genres=["Dram", "Gerilim"], cast=["Ada"], directors=["Kim"],
            language="ko",
        )
        _movie(session, 3, "Old", datetime(2025, 6, 1, 20), rating=10)
        _movie(session, 4, "Unknown length", datetime(2026, 3, 1), runtime=None)
        _movie(session, 5, "Undated", None)
        _show(
            session, 10, "Alpha",
            [datetime(2026, 3, 8, 18, minute) for minute in range(0, 45, 5)]
            + [datetime(2025, 12, 30, 20)],
            genres=["Komedi"], cast=["Ada"],
        )
        _show(session, 11, "Beta", [datetime(2026, 3, 9, 20)], runtime=30)
        _show(session, 12, "Gamma", [None])
    try:
        service = YearReviewService(factory, zone=UTC)
        review = service.review(2026)
        assert (review.movies, review.episodes, review.shows) == (3, 10, 2)
        assert review.new_shows == 1  # Alpha started in 2025
        assert review.movie_minutes == 200
        assert review.episode_minutes == 9 * 50 + 30
        assert review.total_minutes == 680
        assert review.missing_runtime == 1
        assert review.month_minutes[2] == 9 * 50 + 30
        assert review.month_minutes[0] == 100 and review.month_minutes[11] == 100
        assert [show.title for show in review.top_shows] == ["Alpha", "Beta"]
        assert review.top_shows[0].episodes == 9
        assert [film.title for film in review.top_films] == ["Late", "Early"]
        assert review.first_film.title == "Early"
        assert review.last_film.title == "Late"
        assert review.genres[0][0] == "Dram"
        assert round(sum(share for _, share in review.genres), 2) == 1.0
        assert review.top_actor.name == "Ada" and review.top_actor.titles == 3
        assert review.top_director.name == "Kim" and review.top_director.titles == 2
        assert review.busiest_day.day == date(2026, 3, 8)
        assert review.busiest_day.episodes == 9
        assert review.busiest_day.show_title == "Alpha"
        assert review.longest_streak.days == 2
        assert review.longest_streak.start == date(2026, 3, 8)
        assert review.languages == [("en", 4), ("ko", 1)]
        assert review.undated_movies == 1 and review.undated_episodes == 1

        older = service.review(2025)
        assert (older.movies, older.episodes) == (1, 1)
        assert older.top_actor is None  # one title is not a pattern
        assert service.years(today=date(2026, 12, 15)) == [2026, 2025]
    finally:
        engine.dispose()


def test_review_groups_by_local_day_and_handles_an_empty_year(tmp_path):
    engine, factory = _factory(tmp_path)
    with factory.begin() as session:
        # 31 Dec 22:30 UTC is already 1 January in Istanbul.
        _movie(session, 1, "New year film", datetime(2025, 12, 31, 22, 30))
    try:
        istanbul = timezone(timedelta(hours=3))
        local = YearReviewService(factory, zone=istanbul)
        assert local.review(2026).movies == 1
        assert local.review(2025).movies == 0
        assert local.years(today=date(2026, 5, 1)) == [2026]

        empty = YearReviewService(factory, zone=UTC).review(2024)
        assert not empty.has_activity
        assert empty.first_film is None and empty.busiest_day is None
        assert empty.month_minutes == [0] * 12
    finally:
        engine.dispose()


def test_featured_year_moves_back_in_january():
    assert YearReviewService.featured_year(date(2027, 1, 10)) == 2026
    assert YearReviewService.featured_year(date(2026, 12, 15)) == 2026
