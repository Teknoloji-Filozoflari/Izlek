"""Synchronise the local library with one server library.

Each round pulls and merges first, then sends what still differs from the last
agreed state. Nothing holds the database while a request is on its way, so local
edits made meanwhile are read again before anything is written.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.models import (
    MediaItem,
    MediaType,
    SyncBase,
    SyncConflict,
    SyncPending,
    SyncState,
    utc_now,
)
from izlek.services.tv_detail import TvDetailService
from izlek.sync.merge import DEFAULTS, Record, is_default, merge
from izlek.sync.protocol import (
    MAX_CHANGES,
    Change,
    RemoteRecord,
    SyncRequest,
    Transport,
)
from izlek.sync.records import (
    KNOWN_FIELDS,
    apply_records,
    kind_of,
    read_records,
    validate,
)

MAX_ROUNDS = 5
MASS_DELETE_COUNT = 20
MASS_DELETE_SHARE = 0.25
_NAME_LIMIT = {"list": 200, "tag": 80}


class SyncBusyError(RuntimeError):
    """Another synchronisation is still running."""


class MassDeletionError(RuntimeError):
    """Too many records would disappear; the user has to agree first."""

    def __init__(self, count: int, total: int, *, on_server: bool) -> None:
        where = "sunucudan" if on_server else "bu cihazdan"
        super().__init__(f"{total} kaydın {count} tanesi {where} silinecek.")
        self.count = count
        self.total = total
        self.on_server = on_server


@dataclass(frozen=True)
class SyncReport:
    sent: int
    received: int
    conflicts: int
    # False when other devices kept writing; the next run continues.
    finished: bool
    # Titles whose records or episodes changed here, such as "movie:603".
    titles: frozenset[str] = frozenset()


def _title_of(key: str) -> str | None:
    kind, _, rest = key.partition(":")
    if kind == "episode":
        return "tv:" + rest.split(":")[0]
    return rest if kind == "title" else None


@dataclass(frozen=True)
class OpenConflict:
    key: str
    field: str
    title: str
    local: int | str | None
    server: int | str | None


def _carry_unknown(kind: str, base: Record | None, local: Record | None):
    """Keep fields of a newer İzlek that this database has no column for."""
    extra = {
        name: value
        for name, value in (base or {}).items()
        if name not in KNOWN_FIELDS[kind]
    }
    if local is None:
        return {**DEFAULTS[kind], **extra} if extra and kind in DEFAULTS else None
    result = {**local, **extra}
    if kind in ("list", "tag") and base:
        before = {item["media"]: item for item in base["items"]}
        result["items"] = [
            {**before.get(item["media"], {}), **item} for item in local["items"]
        ]
    return result


class SyncEngine:
    """One device's side of the synchronisation.

    ``backup`` runs before a library is linked for the first time; if it raises,
    nothing is changed.
    """

    def __init__(
        self,
        factory: sessionmaker[Session],
        transport: Transport,
        backup: Callable[[], object],
    ) -> None:
        self._factory = factory
        self._transport = transport
        self._backup = backup
        self._running = Lock()

    # Synchronising -----------------------------------------------------------

    def sync(self, *, allow_mass_delete: bool = False) -> SyncReport:
        """Exchange changes until both sides agree, at most ``MAX_ROUNDS`` times."""
        if not self._running.acquire(blocking=False):
            raise SyncBusyError("Eşitleme zaten sürüyor.")
        try:
            sent = 0
            changed: list[str] = []
            finished = False
            for _round in range(MAX_ROUNDS):
                changed += self._pull(allow_mass_delete)
                changes = self._outgoing(allow_mass_delete)
                if not changes:
                    finished = True
                    break
                sent += self._push(changes)
            with self._factory.begin() as session:
                if finished:
                    self._state(session).last_success_at = utc_now()
                open_count = session.scalar(
                    select(func.count()).select_from(SyncConflict)
                )
            return SyncReport(
                sent,
                len(changed),
                open_count or 0,
                finished,
                frozenset(filter(None, map(_title_of, changed))),
            )
        finally:
            self._running.release()

    @staticmethod
    def _state(session: Session) -> SyncState:
        state = session.get(SyncState, 1)
        if state is None:
            state = SyncState(id=1, library_id=None, cursor=0)
            session.add(state)
            session.flush()
        return state

    def _linked(self) -> tuple[str | None, int]:
        with self._factory.begin() as session:
            state = self._state(session)
            return state.library_id, state.cursor

    def _pull(self, allow_mass_delete: bool) -> list[str]:
        library_id, cursor = self._linked()
        incoming: dict[str, RemoteRecord] = {}
        relinked = False
        while True:
            response = self._transport.exchange(SyncRequest(library_id, cursor))
            if response.library_id != library_id:
                # First link, or a server that is no longer the one we knew:
                # without a shared past both libraries are joined, not replaced.
                if relinked:
                    raise RuntimeError("Sunucu her yanıtta başka kütüphane bildiriyor.")
                relinked = True
                self._backup()
                self._forget(response.library_id)
                library_id, cursor = response.library_id, 0
                incoming.clear()
                continue
            for record in response.records:
                incoming[record.key] = record
            cursor = response.cursor
            if not response.more:
                break
        return self._merge(incoming, cursor, allow_mass_delete)

    def _forget(self, library_id: str | None) -> None:
        with self._factory.begin() as session:
            for table in (SyncBase, SyncPending, SyncConflict):
                session.execute(delete(table))
            state = self._state(session)
            state.library_id = library_id
            state.cursor = 0

    @staticmethod
    def _local(
        session: Session, base: dict[str, SyncBase]
    ) -> tuple[dict[str, Record], set[tuple[str, str]]]:
        """Local records as the merge sees them, and the fields awaiting a choice.

        A field awaiting a choice reads as the agreed value: it neither counts as
        a local change nor gets lost, since writing skips it.
        """
        found = read_records(session)
        for key, row in base.items():
            kind = kind_of(key)
            if kind is None or row.value is None:
                continue
            value = _carry_unknown(kind, row.value, found.get(key))
            if value is not None:
                found[key] = value
        waiting = set()
        for conflict in session.scalars(select(SyncConflict)):
            defaults = DEFAULTS["title"]
            row = base.get(conflict.key)
            agreed = {**defaults, **((row.value if row else None) or {})}
            local = found.get(conflict.key, defaults)
            if local[conflict.field] == agreed[conflict.field]:
                session.delete(conflict)
                continue
            waiting.add((conflict.key, conflict.field))
            value = {**local, conflict.field: agreed[conflict.field]}
            if is_default("title", value):
                found.pop(conflict.key, None)
            else:
                found[conflict.key] = value
        return found, waiting

    @staticmethod
    def _guard(count: int, total: int, *, on_server: bool) -> None:
        if count > MASS_DELETE_COUNT and count > total * MASS_DELETE_SHARE:
            raise MassDeletionError(count, total, on_server=on_server)

    def _merge(
        self, incoming: dict[str, RemoteRecord], cursor: int, allow_mass_delete: bool
    ) -> list[str]:
        """Return the keys that changed on this device."""
        with self._factory.begin() as session:
            # Take the write lock before reading, so an edit cannot slip between
            # the comparison and the write.
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            self._state(session).cursor = cursor
            base = {row.key: row for row in session.scalars(select(SyncBase))}
            news = [
                record
                for record in incoming.values()
                if record.key not in base or base[record.key].version < record.version
            ]
            if not news:
                return []
            total = sum(row.value is not None for row in base.values())
            local, waiting = self._local(session, base)
            edited_shows = {
                key.split(":")[1]
                for key in local.keys() | base.keys()
                if kind_of(key) == "episode"
                and local.get(key) != (base[key].value if key in base else None)
            }
            pending = {row.key: row for row in session.scalars(select(SyncPending))}
            fresh = {
                key for key in local if key not in base or base[key].value is None
            }
            desired: dict[str, Record | None] = {}
            deleted = 0
            for record in news:
                key, theirs, kind = record.key, record.value, kind_of(record.key)
                validate(key, theirs)
                row = base.get(key)
                agreed = row.value if row else None
                sent = pending.get(key)
                if sent is not None:
                    if sent.value == theirs:
                        # Our own write whose answer was lost.
                        agreed = theirs
                    session.delete(sent)
                if row is None:
                    session.add(
                        SyncBase(key=key, value=theirs, version=record.version)
                    )
                else:
                    row.value, row.version = theirs, record.version
                if kind is None:
                    continue
                mine = local.get(key)
                merged = merge(kind, agreed, mine, theirs)
                for name in merged.conflicts:
                    if (key, name) not in waiting:
                        session.add(SyncConflict(key=key, field=name))
                        waiting.add((key, name))
                if theirs is None or (agreed is None and mine is None):
                    fresh.add(key)
                if merged.value != mine:
                    desired[key] = merged.value
                    deleted += merged.value is None
            if not allow_mass_delete:
                self._guard(deleted, total, on_server=False)
            for kind in ("list", "tag"):
                self._settle_names(kind, local, desired, fresh)
            apply_records(session, desired, waiting)
            self._update_shows(session, desired, edited_shows)
            return list(desired)

    @staticmethod
    def _settle_names(
        kind: str,
        local: dict[str, Record],
        desired: dict[str, Record | None],
        fresh: set[str],
    ) -> None:
        """Join lists created separately under one name; number other clashes."""
        current = {
            key: value
            for key, value in {**local, **desired}.items()
            if value is not None and kind_of(key) == kind
        }
        if not any(kind_of(key) == kind for key in desired):
            return
        taken: dict[str, str] = {}
        for key in sorted(current):
            value = current[key]
            name = value["name"].casefold()
            other = taken.get(name)
            if other is None:
                taken[name] = key
                continue
            if key in fresh and other in fresh:
                joined = merge(kind, None, value, current[other]).value
                current[other] = desired[other] = joined
                desired[key] = None
                continue
            number = 2
            while True:
                suffix = f" ({number})"
                candidate = value["name"][: _NAME_LIMIT[kind] - len(suffix)] + suffix
                if candidate.casefold() not in {
                    item["name"].casefold() for item in current.values()
                }:
                    break
                number += 1
            current[key] = desired[key] = {**value, "name": candidate}
            taken[candidate.casefold()] = key

    @staticmethod
    def _update_shows(
        session: Session, desired: dict[str, Record | None], edited_shows: set[str]
    ) -> None:
        """Recount shows whose episodes changed both here and elsewhere."""
        received = {
            key.split(":")[1] for key in desired if kind_of(key) == "episode"
        }
        for tmdb_id in sorted(received & edited_shows):
            media_id = session.scalar(
                select(MediaItem.id).where(
                    MediaItem.media_type == MediaType.TV,
                    MediaItem.tmdb_id == int(tmdb_id),
                )
            )
            # Watched episodes alone must not bring a removed show back.
            if media_id is not None and TvDetailService.is_tracked(session, media_id):
                TvDetailService.sync_status(session, media_id, explicit_unwatch=False)

    def _outgoing(self, allow_mass_delete: bool) -> list[Change]:
        with self._factory.begin() as session:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            base = {row.key: row for row in session.scalars(select(SyncBase))}
            local, _waiting = self._local(session, base)
            changes = []
            for key in sorted(local.keys() | base.keys()):
                if kind_of(key) is None:
                    continue
                row = base.get(key)
                value = local.get(key)
                if value != (row.value if row else None):
                    changes.append(Change(key, value, row.version if row else 0))
            if not allow_mass_delete:
                self._guard(
                    sum(change.value is None for change in changes),
                    sum(row.value is not None for row in base.values()),
                    on_server=True,
                )
            session.execute(delete(SyncPending))
            session.add_all(
                SyncPending(key=change.key, value=change.value) for change in changes
            )
            return changes

    def waiting(self) -> int:
        """Count records the server has not seen, without asking it or writing."""
        with self._factory() as session:
            base = {row.key: row for row in session.scalars(select(SyncBase))}
            local, _waiting = self._local(session, base)
            count = sum(
                kind_of(key) is not None
                and local.get(key) != (base[key].value if key in base else None)
                for key in local.keys() | base.keys()
            )
            session.rollback()
            return count

    def _push(self, changes: list[Change]) -> int:
        """Send changes; outdated ones come back with the next pull."""
        library_id, cursor = self._linked()
        stored = 0
        for start in range(0, len(changes), MAX_CHANGES):
            part = tuple(changes[start : start + MAX_CHANGES])
            response = self._transport.exchange(
                SyncRequest(library_id, cursor, changes=part)
            )
            if response.library_id != library_id:
                return stored
            with self._factory.begin() as session:
                session.connection().exec_driver_sql("BEGIN IMMEDIATE")
                keys = [change.key for change in part]
                rows = {
                    row.key: row
                    for row in session.scalars(
                        select(SyncBase).where(SyncBase.key.in_(keys))
                    )
                }
                for change in part:
                    version = response.accepted.get(change.key)
                    if version is None:
                        continue
                    row = rows.get(change.key)
                    if row is None:
                        row = SyncBase(key=change.key)
                        session.add(row)
                    row.value, row.version = change.value, version
                    stored += 1
                session.execute(delete(SyncPending).where(SyncPending.key.in_(keys)))
        return stored

    # Choices and unlinking ---------------------------------------------------

    def conflicts(self) -> list[OpenConflict]:
        """Ratings and notes changed on two devices, with both current values."""
        with self._factory.begin() as session:
            base = {row.key: row for row in session.scalars(select(SyncBase))}
            _local, waiting = self._local(session, base)
            local = read_records(session)
            result = []
            for key, name in sorted(waiting):
                _, kind, tmdb_id = key.split(":")
                title = session.scalar(
                    select(MediaItem.original_title).where(
                        MediaItem.media_type == MediaType(kind.upper()),
                        MediaItem.tmdb_id == int(tmdb_id),
                    )
                )
                defaults = DEFAULTS["title"]
                agreed = base[key].value if key in base else None
                result.append(
                    OpenConflict(
                        key,
                        name,
                        title or key,
                        (local.get(key) or defaults)[name],
                        {**defaults, **(agreed or {})}[name],
                    )
                )
            return result

    def resolve(self, key: str, field: str, keep: str) -> None:
        """Settle one field with ``keep`` = "local" or "server"."""
        if keep not in ("local", "server"):
            raise ValueError(f"Bilinmeyen seçim: {keep}")
        with self._factory.begin() as session:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            conflict = session.get(SyncConflict, (key, field))
            if conflict is None:
                raise LookupError("Bu seçim artık gerekmiyor.")
            if keep == "server":
                row = session.get(SyncBase, key)
                defaults = DEFAULTS["title"]
                agreed = {**defaults, **((row.value if row else None) or {})}
                local = read_records(session).get(key, defaults)
                apply_records(session, {key: {**local, field: agreed[field]}})
            session.delete(conflict)

    def disconnect(self) -> None:
        """Forget the server; personal records stay on both sides."""
        if not self._running.acquire(blocking=False):
            raise SyncBusyError("Eşitleme zaten sürüyor.")
        try:
            self._forget(None)
            with self._factory.begin() as session:
                self._state(session).last_success_at = None
        finally:
            self._running.release()
