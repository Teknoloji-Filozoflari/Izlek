"""What a device and the server say to each other, independent of HTTP."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from izlek.sync.merge import Record

MAX_CHANGES = 500


@dataclass(frozen=True)
class Change:
    """A value to store, valid only on top of ``base_version`` (0 = none yet)."""

    key: str
    value: Record | None
    base_version: int


@dataclass(frozen=True)
class RemoteRecord:
    key: str
    value: Record | None
    version: int


@dataclass(frozen=True)
class SyncRequest:
    """Either sends ``changes`` or, with none, asks for news after ``cursor``."""

    library_id: str | None
    cursor: int
    changes: tuple[Change, ...] = ()


@dataclass(frozen=True)
class SyncResponse:
    """``accepted`` maps stored keys to their versions; the rest were outdated.

    A ``library_id`` other than the requested one means nothing was stored: the
    server holds another library, or was restored from a backup.
    """

    library_id: str
    cursor: int
    accepted: dict[str, int] = field(default_factory=dict)
    records: tuple[RemoteRecord, ...] = ()
    more: bool = False


class Transport(Protocol):
    def exchange(self, request: SyncRequest) -> SyncResponse: ...
