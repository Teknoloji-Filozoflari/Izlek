"""The link between this device's library and the user's own server."""

from __future__ import annotations

import platform
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import SyncState
from izlek.security.token_store import ServerKeyStore
from izlek.sync.engine import OpenConflict, SyncEngine, SyncReport
from izlek.sync.http import HttpTransport, ServerError, connect, parse_address


class BackupFailedError(RuntimeError):
    """The library could not be copied, so nothing was joined."""

    # True when this was the first link, which is then given up.
    undone = False


class ServerLink:
    """Keep the server's address and key, and synchronise through them.

    ``backup`` copies the library before it is joined with a server's. Every
    method may block on the network or the keyring; call them from one worker.
    """

    def __init__(
        self,
        backup: Callable[[], object],
        session_factory: sessionmaker[Session] | None = None,
        *,
        store: ServerKeyStore | None = None,
        http: Any = None,
    ) -> None:
        self._backup = backup
        self._factory = session_factory
        self._owned_engine: Engine | None = None
        self._store = store
        self._http = http
        self._transport: HttpTransport | None = None
        self._engine: SyncEngine | None = None

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    def database(self) -> str:
        return str(self._sessions().kw["bind"].url.database)

    def _keys(self) -> ServerKeyStore:
        if self._store is None:
            self._store = ServerKeyStore()
        return self._store

    def _open(self, address: str, key: str) -> None:
        self._drop()
        self._transport = HttpTransport(address, key, transport=self._http)
        self._engine = SyncEngine(self._sessions(), self._transport, self._copy)

    def _drop(self) -> None:
        if self._transport is not None:
            self._transport.close()
        self._transport = self._engine = None

    def _copy(self) -> None:
        try:
            self._backup()
        except Exception as exc:
            raise BackupFailedError(str(exc)) from exc

    def _ready(self) -> SyncEngine:
        if self._engine is None:
            raise ServerError("signed_out", "Sunucuya bağlı değil.")
        return self._engine

    # Linking -----------------------------------------------------------------

    def load(self) -> str:
        """Use the saved link; return its address, or "" without one."""
        stored = self._keys().load()
        address, separator, key = (stored.value if stored else "").partition("|")
        if not separator or not key:
            return ""
        self._open(address, key)
        return address

    def connect(self, address: str, password: str) -> str:
        """Sign this device in and save the link; return the full address."""
        origin = parse_address(address)
        name = platform.node() or "İzlek"
        key = connect(origin, password, name, transport=self._http)
        self._keys().save(f"{origin}|{key}")
        self._open(origin, key)
        return origin

    def disconnect(self) -> None:
        """Forget the server; records stay on both sides."""
        if self._transport is not None:
            try:
                for device in self._transport.devices():
                    if device["current"]:
                        self._transport.remove_device(device["id"])
            except (ServerError, KeyError, TypeError):
                pass  # Out of reach: the user can remove it from another device.
        self._keys().forget()
        if self._engine is not None:
            self._engine.disconnect()
        self._drop()

    # Synchronising -----------------------------------------------------------

    def sync(self, *, allow_mass_delete: bool = False) -> SyncReport:
        engine = self._ready()
        try:
            return engine.sync(allow_mass_delete=allow_mass_delete)
        except BackupFailedError as exc:
            with self._sessions()() as session:
                state = session.get(SyncState, 1)
                first = state is None or state.library_id is None
            if first:
                self.disconnect()
                exc.undone = True
            raise

    def waiting(self) -> int:
        return self._ready().waiting()

    def last_success(self) -> datetime | None:
        """Naive UTC time of the last complete synchronisation."""
        with self._sessions()() as session:
            state = session.get(SyncState, 1)
            return state.last_success_at if state else None

    def conflicts(self) -> list[OpenConflict]:
        return self._ready().conflicts()

    def resolve(self, key: str, field: str, keep: str) -> None:
        try:
            self._ready().resolve(key, field, keep)
        except LookupError:
            pass  # Settled meanwhile; the list is read again anyway.

    def devices(self) -> list[dict[str, Any]]:
        self._ready()
        assert self._transport is not None
        return self._transport.devices()

    def remove_device(self, device_id: str) -> None:
        self._ready()
        assert self._transport is not None
        self._transport.remove_device(device_id)

    def close(self) -> None:
        self._drop()
        if self._owned_engine is not None:
            self._owned_engine.dispose()
