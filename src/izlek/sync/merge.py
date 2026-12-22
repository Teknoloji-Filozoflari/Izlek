"""Three-way merge of one record: last agreed value, this device, the server.

The rules are shared with the phone app through ``sync-spec/merge.json``; change
both together. Values are plain JSON and ``None`` means the record is absent.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

Record = dict[str, Any]

TITLE_DEFAULTS: Record = {
    "status": None,
    "status_is_manual": False,
    "watched_at": None,
    "rewatch_count": 0,
    "favorite": False,
    "rating": None,
    "note": "",
    "dismissed": False,
    "added_at": None,
}
EPISODE_DEFAULTS: Record = {"watched": False, "watched_at": None, "favorite": False}
DEFAULTS = {"title": TITLE_DEFAULTS, "episode": EPISODE_DEFAULTS}
# Fields only the user can decide when both sides changed them.
ASK_FIELDS = ("rating", "note")

_STATUS_RANK = {None: 0, "PLANNED": 1, "WATCHING": 2, "WATCHED": 3}


@dataclass(frozen=True)
class Merged:
    """``value`` holds the server's side of every field in ``conflicts``."""

    value: Record | None
    conflicts: tuple[str, ...] = ()


def is_default(kind: str, value: Record) -> bool:
    """A title or episode with nothing personal in it counts as absent."""
    defaults = DEFAULTS[kind]
    return all(
        name in defaults and (name == "added_at" or item == defaults[name])
        for name, item in value.items()
    )


def _earliest(mine: str | None, theirs: str | None) -> str | None:
    return min((item for item in (mine, theirs) if item), default=None)


def _latest(mine: str | None, theirs: str | None) -> str | None:
    return max((item for item in (mine, theirs) if item), default=None)


def _pick(
    base: Any, mine: Any, theirs: Any, both: Callable[[Any, Any], Any] | None = None
) -> Any:
    """Take the side that changed; ``both`` decides when both did."""
    if mine == base or mine == theirs:
        return theirs
    if theirs == base:
        return mine
    return both(mine, theirs) if both else theirs


def _other_fields(
    base: Record, mine: Record, theirs: Record, handled: set[str]
) -> Record:
    """Merge fields a newer İzlek added; a missing field equals ``None``."""
    result = {}
    for name in sorted((base.keys() | mine.keys() | theirs.keys()) - handled):
        value = _pick(base.get(name), mine.get(name), theirs.get(name))
        if value is not None:
            result[name] = value
    return result


def _title(base: Record, mine: Record, theirs: Record) -> Merged:
    watch = ("status", "status_is_manual", "watched_at")

    def both_watch(ours: tuple, others: tuple) -> tuple:
        our_rank, their_rank = _STATUS_RANK[ours[0]], _STATUS_RANK[others[0]]
        if our_rank != their_rank:
            return ours if our_rank > their_rank else others
        return (ours[0], ours[1] or others[1], _latest(ours[2], others[2]))

    def group(value: Record) -> tuple:
        return tuple(value[name] for name in watch)

    result = dict(
        zip(
            watch,
            _pick(group(base), group(mine), group(theirs), both_watch),
            strict=True,
        )
    )
    result["rewatch_count"] = _pick(
        base["rewatch_count"], mine["rewatch_count"], theirs["rewatch_count"], max
    )
    for name in ("favorite", "dismissed"):
        result[name] = _pick(
            base[name], mine[name], theirs[name], lambda a, b: a or b
        )
    conflicts = []
    for name in ASK_FIELDS:
        result[name] = _pick(base[name], mine[name], theirs[name])
        changed_twice = mine[name] != base[name] and theirs[name] != base[name]
        if changed_twice and mine[name] != theirs[name]:
            conflicts.append(name)
    result["added_at"] = _earliest(mine["added_at"], theirs["added_at"])
    result.update(_other_fields(base, mine, theirs, set(TITLE_DEFAULTS)))
    return Merged(result, tuple(conflicts))


def _episode(base: Record, mine: Record, theirs: Record) -> Merged:
    def both_watch(ours: tuple, others: tuple) -> tuple:
        if ours[0] != others[0]:
            return ours if ours[0] else others
        return (ours[0], _latest(ours[1], others[1]))

    watched, watched_at = _pick(
        *((item["watched"], item["watched_at"]) for item in (base, mine, theirs)),
        both_watch,
    )
    return Merged(
        {
            "watched": watched,
            "watched_at": watched_at,
            "favorite": _pick(
                base["favorite"], mine["favorite"], theirs["favorite"],
                lambda a, b: a or b,
            ),
            **_other_fields(base, mine, theirs, set(EPISODE_DEFAULTS)),
        }
    )


def _members(base: list, mine: list, theirs: list) -> list:
    """Apply both sides' additions and removals; keep the order that changed."""
    before, ours, others = (
        {item["media"]: item for item in side} for side in (base, mine, theirs)
    )
    removed = (before.keys() - ours.keys()) | (before.keys() - others.keys())
    first, second = (
        (ours, others) if list(others) == list(before) else (others, ours)
    )
    result = []
    for media in (*first, *(key for key in second if key not in first)):
        if media in removed:
            continue
        sides = [side[media] for side in (ours, others) if media in side]
        member = {**sides[0], **sides[-1]}
        member["added_at"] = _earliest(
            sides[0].get("added_at"), sides[-1].get("added_at")
        )
        result.append(member)
    return result


def _collection(base: Record, mine: Record, theirs: Record, *, ordered: bool) -> Merged:
    items = _members(base.get("items", []), mine["items"], theirs["items"])
    if not ordered:
        items.sort(key=lambda item: item["media"])
    return Merged(
        {
            **_other_fields(base, mine, theirs, {"items", "created_at"}),
            "created_at": _earliest(mine["created_at"], theirs["created_at"]),
            "items": items,
        }
    )


def _person(base: Record, mine: Record, theirs: Record) -> Merged:
    return Merged(
        {
            **_other_fields(base, mine, theirs, {"followed_at"}),
            "followed_at": _earliest(mine["followed_at"], theirs["followed_at"]),
        }
    )


def _order(base: Record, mine: Record, theirs: Record) -> Merged:
    known = set(theirs["ids"])
    ids = _pick(
        base.get("ids"), mine["ids"], theirs["ids"],
        lambda ours, others: others + [item for item in ours if item not in known],
    )
    return Merged({**_other_fields(base, mine, theirs, {"ids"}), "ids": ids})


def merge(
    kind: str, base: Record | None, mine: Record | None, theirs: Record | None
) -> Merged:
    """Combine what this device and the server did since ``base``."""
    if kind in DEFAULTS:
        filled = [{**DEFAULTS[kind], **(side or {})} for side in (base, mine, theirs)]
        merged = _title(*filled) if kind == "title" else _episode(*filled)
        if merged.value is not None and is_default(kind, merged.value):
            return Merged(None, merged.conflicts)
        return merged
    if mine is None or theirs is None:
        # An edit on one side is worth more than a deletion on the other.
        return Merged(_pick(base, mine, theirs, lambda a, b: a if b is None else b))
    before = base or {}
    if kind == "list":
        return _collection(before, mine, theirs, ordered=True)
    if kind == "tag":
        return _collection(before, mine, theirs, ordered=False)
    if kind == "person":
        return _person(before, mine, theirs)
    if kind == "order":
        return _order(before, mine, theirs)
    raise ValueError(f"Bilinmeyen kayıt türü: {kind}")
