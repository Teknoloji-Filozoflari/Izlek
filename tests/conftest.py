"""Suite-wide guards that keep tests deterministic and CI-safe."""

import socket
import time

import pytest

from izlek.db.engine import create_session_factory, initialize_database

try:
    from PySide6.QtTest import QTest
except ImportError:
    # Packaging checks also run on machines without the libraries Qt needs.
    QTest = None


@pytest.fixture
def initialized_factory(tmp_path):
    """Exclude schema setup from tests measuring asynchronous response timing."""
    engine = initialize_database(tmp_path / "ready.sqlite3")
    try:
        yield create_session_factory(engine)
    finally:
        engine.dispose()


@pytest.fixture(autouse=True)
def isolate_user_storage(tmp_path, monkeypatch):
    """Keep default controllers away from real libraries and keyring secrets."""
    for name, directory in (
        ("XDG_CONFIG_HOME", "config"),
        ("XDG_DATA_HOME", "data"),
        ("XDG_CACHE_HOME", "cache"),
        ("XDG_STATE_HOME", "state"),
    ):
        monkeypatch.setenv(name, str(tmp_path / "xdg" / directory))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("QT_QUICK_BACKEND", "software")
    # Unlike a Python patch, this also isolates subprocess smoke tests.
    monkeypatch.setenv("PYTHON_KEYRING_BACKEND", "keyring.backends.null.Keyring")
    monkeypatch.setattr("izlek.security.token_store._system_keyring", lambda: None)


@pytest.fixture(autouse=True)
def block_external_network(monkeypatch):
    """Fail fast if a test tries to open a real TCP network connection."""
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def guarded_connect(sock, address):
        if isinstance(address, tuple):
            pytest.fail(f"Gerçek ağ bağlantısı engellendi: {address!r}")
        return real_connect(sock, address)

    def guarded_connect_ex(sock, address):
        if isinstance(address, tuple):
            pytest.fail(f"Gerçek ağ bağlantısı engellendi: {address!r}")
        return real_connect_ex(sock, address)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect_ex)


@pytest.fixture(autouse=True)
def let_workers_run_while_waiting(monkeypatch):
    """QTest.qWait keeps the GIL, so a worker crawled and slow runners timed out."""
    if QTest is None:
        return
    process_events = QTest.qWait

    def wait(milliseconds):
        deadline = time.monotonic() + milliseconds / 1000
        while True:
            process_events(0)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(remaining, 0.005))

    monkeypatch.setattr(QTest, "qWait", staticmethod(wait))
