"""Logging creates only its own directory when configured."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from izlek.core.logging import configure_logging
from izlek.core.paths import app_paths


def test_configure_logging_is_repeatable(tmp_path: Path):
    paths = app_paths(env={}, home=tmp_path)
    logger = configure_logging(paths)
    assert configure_logging(paths) is logger
    assert sum(isinstance(item, RotatingFileHandler) for item in logger.handlers) == 1
    logger.info("phase zero ready")
    assert "phase zero ready" in (paths.logs / "izlek.log").read_text()

    for handler in logger.handlers[:]:
        if isinstance(handler, RotatingFileHandler):
            logger.removeHandler(handler)
            handler.close()
    logger.setLevel(logging.NOTSET)


def test_app_start_opens_log_and_records_uncaught_errors(tmp_path, monkeypatch):
    import logging
    import sys

    from izlek import app

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setattr(sys, "excepthook", lambda *args: None)
    app._start_logging()
    try:
        error = RuntimeError("deneme")
        sys.excepthook(RuntimeError, error, None)
        for handler in logging.getLogger("izlek").handlers:
            handler.flush()
        text = (tmp_path / "izlek/logs/izlek.log").read_text(encoding="utf-8")
        assert "başlatılıyor" in text
        assert "Yakalanmamış hata" in text and "deneme" in text
    finally:
        logger = logging.getLogger("izlek")
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()
