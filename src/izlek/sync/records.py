"""Read personal data as portable records and write merged records back.

Keys use TMDb identities and list/tag UUIDs, never local row numbers. TMDb text
and image paths are left out: every device fetches those with its own token.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Set
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from izlek.db.models import (
    CustomList,
    CustomListItem,
    Episode,
    EpisodeProgress,
    FollowedPerson,
    MediaItem,
    MediaTag,
    MediaType,
    Season,
    Tag,
    TrackingStatus,
    UserMedia,
    utc_now,
)
from izlek.services.metadata_fill import person_placeholder
from izlek.services.metadata_retention import placeholder_title
from izlek.sync.merge import DEFAULTS, Record, is_default

_NUMBER = r"[1-9]\d{0,17}"
_UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_MEDIA = rf"(?:movie|tv):{_NUMBER}"
_TIME = r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z"
_KEYS = {
    "title": re.compile(rf"title:{_MEDIA}"),
    "episode": re.compile(rf"episode:{_NUMBER}:\d{{1,6}}:\d{{1,6}}"),
    "list": re.compile(rf"list:{_UUID}"),
    "tag": re.compile(rf"tag:{_UUID}"),
    "person": re.compile(rf"person:{_NUMBER}"),
    "order": re.compile(r"order:(?:movie|tv|lists)"),
}
_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S.%fZ"


class SyncDataError(ValueError):
    """The server sent a record this İzlek cannot store."""


class _Value(BaseModel):
    # Fields of a newer İzlek are allowed and preserved, but never interpreted.
    model_config = ConfigDict(extra="allow", strict=True)


class _Title(_Value):
    status: Literal["PLANNED", "WATCHING", "WATCHED"] | None
    status_is_manual: bool
    watched_at: str | None = Field(pattern=_TIME)
    rewatch_count: int = Field(ge=0, le=1_000_000)
    favorite: bool
    rating: int | None = Field(ge=1, le=10)
    note: str = Field(max_length=2000)
    dismissed: bool
    added_at: str | None = Field(pattern=_TIME)


class _Episode(_Value):
    watched: bool
    watched_at: str | None = Field(pattern=_TIME)
    favorite: bool


class _Member(_Value):
    media: str = Field(pattern=rf"^{_MEDIA}$")
    added_at: str = Field(pattern=_TIME)


class _List(_Value):
    name: str = Field(min_length=1, max_length=200)
    is_universe: bool
    created_at: str = Field(pattern=_TIME)
    items: list[_Member]


class _Tag(_Value):
    name: str = Field(min_length=1, max_length=80)
    created_at: str = Field(pattern=_TIME)
    items: list[_Member]


class _Person(_Value):
    role: Literal["actor", "director"]
    followed_at: str = Field(pattern=_TIME)


class _Order(_Value):
    ids: list[str]


_MODELS: dict[str, type[_Value]] = {
    "title": _Title,
    "episode": _Episode,
    "list": _List,
    "tag": _Tag,
    "person": _Person,
    "order": _Order,
}
KNOWN_FIELDS = {kind: set(model.model_fields) for kind, model in _MODELS.items()}


def kind_of(key: str) -> str | None:
    """Return the record kind, or ``None`` for one this version does not know."""
    kind = key.partition(":")[0]
    pattern = _KEYS.get(kind)
    return kind if pattern is not None and pattern.fullmatch(key) else None


def validate(key: str, value: Record | None) -> None:
    """Refuse a value that would break or silently corrupt the local library."""
    kind = kind_of(key)
    if kind is None or value is None:
        return
    try:
        model = _MODELS[kind].model_validate(value)
        for name in ("watched_at", "added_at", "created_at", "followed_at"):
            _parse(getattr(model, name, None))
        members = [item.media for item in getattr(model, "items", ())]
        for item in getattr(model, "items", ()):
            _parse(item.added_at)
    except ValueError as exc:
        fields = (
            ", ".join(str(error["loc"][0]) for error in exc.errors())
            if isinstance(exc, ValidationError)
            else "zaman"
        )
        raise SyncDataError(f"Sunucudaki kayıt okunamadı: {key} ({fields})") from None
    ids = members or getattr(model, "ids", [])
    if len(ids) != len(set(ids)):
        raise SyncDataError(f"Sunucudaki kayıt okunamadı: {key} (yinelenen öğe)")


def _text(value: datetime | None) -> str | None:
    return value.strftime(_TIME_FORMAT) if value is not None else None


def _parse(value: str | None) -> datetime | None:
    return datetime.strptime(value, _TIME_FORMAT) if value else None


def _media_name(media_type: MediaType, tmdb_id: int) -> str:
    return f"{media_type.value.lower()}:{tmdb_id}"


def read_records(session: Session) -> dict[str, Record]:
    """Return everything personal in the library, keyed for synchronisation."""
    records: dict[str, Record] = {}
    names = {
        row.id: _media_name(row.media_type, row.tmdb_id)
        for row in session.execute(
            select(MediaItem.id, MediaItem.media_type, MediaItem.tmdb_id)
        )
    }
    ordered: dict[str, list[tuple[int, str]]] = {"movie": [], "tv": []}
    for user in session.scalars(select(UserMedia)):
        name = names[user.media_id]
        value = {
            "status": user.status.value if user.status else None,
            "status_is_manual": user.status_is_manual,
            "watched_at": _text(user.watched_at),
            "rewatch_count": user.rewatch_count,
            "favorite": user.favorite,
            "rating": user.personal_rating,
            "note": user.personal_note,
            "dismissed": user.dismissed,
            "added_at": _text(user.added_at),
        }
        if not is_default("title", value):
            records[f"title:{name}"] = value
        if user.status is not None and user.sort_order is not None:
            ordered[name.partition(":")[0]].append((user.sort_order, name))
    for media_type, rows in ordered.items():
        if rows:
            records[f"order:{media_type}"] = {"ids": [name for _, name in sorted(rows)]}

    for tmdb_id, season, episode, progress in session.execute(
        select(
            MediaItem.tmdb_id,
            Season.season_number,
            Episode.episode_number,
            EpisodeProgress,
        )
        .join(Season, Season.media_id == MediaItem.id)
        .join(Episode, Episode.season_id == Season.id)
        .join(EpisodeProgress, EpisodeProgress.episode_id == Episode.id)
    ):
        value = {
            "watched": progress.watched,
            "watched_at": _text(progress.watched_at),
            "favorite": progress.favorite,
        }
        if not is_default("episode", value):
            records[f"episode:{tmdb_id}:{season}:{episode}"] = value

    members: dict[int, list[Record]] = {}
    for item in session.scalars(
        select(CustomListItem).order_by(
            CustomListItem.sort_order, CustomListItem.media_id
        )
    ):
        members.setdefault(item.list_id, []).append(
            {"media": names[item.media_id], "added_at": _text(item.added_at)}
        )
    lists = list(
        session.scalars(
            select(CustomList).order_by(CustomList.sort_order, CustomList.id)
        )
    )
    for row in lists:
        records[f"list:{row.sync_id}"] = {
            "name": row.name,
            "is_universe": row.is_universe,
            "created_at": _text(row.created_at),
            "items": members.get(row.id, []),
        }
    if lists:
        records["order:lists"] = {"ids": [row.sync_id for row in lists]}

    tagged: dict[int, list[Record]] = {}
    for link in session.scalars(select(MediaTag)):
        tagged.setdefault(link.tag_id, []).append(
            {"media": names[link.media_id], "added_at": _text(link.added_at)}
        )
    for row in session.scalars(select(Tag)):
        records[f"tag:{row.sync_id}"] = {
            "name": row.name,
            "created_at": _text(row.created_at),
            "items": sorted(tagged.get(row.id, []), key=lambda item: item["media"]),
        }
    for person in session.scalars(select(FollowedPerson)):
        records[f"person:{person.tmdb_id}"] = {
            "role": person.role,
            "followed_at": _text(person.followed_at),
        }
    return records


class _Writer:
    """Apply records with one lookup table per kind instead of a query per row."""

    def __init__(self, session: Session) -> None:
        self.session = session
        self.media = {
            _media_name(item.media_type, item.tmdb_id): item
            for item in session.scalars(select(MediaItem))
        }

    def media_for(self, names: Set[str]) -> None:
        """Create a placeholder for each title this device has not seen yet."""
        for name in sorted(names - self.media.keys()):
            kind, _, number = name.partition(":")
            media_type = MediaType(kind.upper())
            item = MediaItem(
                tmdb_id=int(number),
                media_type=media_type,
                original_title=placeholder_title(media_type, int(number)),
            )
            self.session.add(item)
            self.media[name] = item
        self.session.flush()

    def titles(
        self, changes: Mapping[str, Record | None], keep: Set[tuple[str, str]]
    ) -> None:
        self.media_for({key.removeprefix("title:") for key, v in changes.items() if v})
        users = {row.media_id: row for row in self.session.scalars(select(UserMedia))}
        for key, given in changes.items():
            media = self.media.get(key.removeprefix("title:"))
            if media is None:
                continue
            user = users.get(media.id)
            if user is None:
                if given is None:
                    continue
                user = UserMedia(media_id=media.id)
                self.session.add(user)
            value = given or DEFAULTS["title"]
            status = value["status"]
            user.status = TrackingStatus(status) if status else None
            user.status_is_manual = value["status_is_manual"]
            user.watched_at = _parse(value["watched_at"])
            user.rewatch_count = value["rewatch_count"]
            user.favorite = value["favorite"]
            user.dismissed = value["dismissed"]
            if (key, "rating") not in keep:
                user.personal_rating = value["rating"]
            if (key, "note") not in keep:
                user.personal_note = value["note"]
            if value["added_at"]:
                user.added_at = _parse(value["added_at"])
        self.session.flush()

    def episodes(self, changes: Mapping[str, Record | None]) -> None:
        session = self.session
        wanted = {}
        for key, value in changes.items():
            show, season, episode = key.split(":")[1:]
            wanted[key] = (f"tv:{show}", int(season), int(episode), value)
        self.media_for({row[0] for row in wanted.values() if row[3]})
        seasons = {
            (row.media_id, row.season_number): row
            for row in session.scalars(select(Season))
        }
        for name, season_number, _episode, value in wanted.values():
            if value is None:
                continue
            media_id = self.media[name].id
            if (media_id, season_number) not in seasons:
                row = Season(media_id=media_id, season_number=season_number)
                session.add(row)
                seasons[media_id, season_number] = row
        session.flush()
        episodes = {
            (season_id, number): episode_id
            for season_id, number, episode_id in session.execute(
                select(Episode.season_id, Episode.episode_number, Episode.id)
            )
        }
        created = []
        for name, season_number, number, value in wanted.values():
            if value is None:
                continue
            season_id = seasons[self.media[name].id, season_number].id
            if (season_id, number) not in episodes:
                created.append(Episode(season_id=season_id, episode_number=number))
        session.add_all(created)
        session.flush()
        episodes.update(
            {(row.season_id, row.episode_number): row.id for row in created}
        )
        progress = {
            row.episode_id: row for row in session.scalars(select(EpisodeProgress))
        }
        for name, season_number, number, given in wanted.values():
            media = self.media.get(name)
            season = seasons.get((media.id, season_number)) if media else None
            episode_id = episodes.get((season.id, number)) if season else None
            if episode_id is None:
                continue
            row = progress.get(episode_id)
            if row is None:
                if given is None:
                    continue
                row = EpisodeProgress(episode_id=episode_id)
                session.add(row)
            value = given or DEFAULTS["episode"]
            row.watched = value["watched"]
            row.watched_at = _parse(value["watched_at"])
            row.favorite = value["favorite"]
        session.flush()

    def collections(
        self, model: type[CustomList] | type[Tag], changes: Mapping[str, Record | None]
    ) -> None:
        """Apply lists or tags; names are freed first so two can be swapped."""
        session = self.session
        link, owner = (
            (CustomListItem, "list_id")
            if model is CustomList
            else (MediaTag, "tag_id")
        )
        rows = {row.sync_id: row for row in session.scalars(select(model))}
        for key, value in changes.items():
            row = rows.get(key.partition(":")[2])
            if row is None:
                continue
            if value is None:
                session.delete(row)
            elif model is Tag and row.name != value["name"]:
                row.name = row.sync_id
        session.flush()
        self.media_for(
            {item["media"] for value in changes.values() if value
             for item in value["items"]}
        )
        position = max(
            (row.sort_order for row in rows.values()), default=-1
        ) if model is CustomList else -1
        for key, value in changes.items():
            if value is None:
                continue
            sync_id = key.partition(":")[2]
            row = rows.get(sync_id)
            if row is None:
                row = model(sync_id=sync_id)
                if model is CustomList:
                    position += 1
                    row.sort_order = position
                session.add(row)
            row.name = value["name"]
            row.created_at = _parse(value["created_at"])
            if model is CustomList:
                row.is_universe = value["is_universe"]
            session.flush()
            existing = {
                item.media_id: item
                for item in session.scalars(
                    select(link).where(getattr(link, owner) == row.id)
                )
            }
            for index, member in enumerate(value["items"]):
                media_id = self.media[member["media"]].id
                item = existing.pop(media_id, None)
                if item is None:
                    item = link(**{owner: row.id, "media_id": media_id})
                    session.add(item)
                item.added_at = _parse(member["added_at"])
                if model is CustomList:
                    item.sort_order = index
            for item in existing.values():
                session.delete(item)
        session.flush()

    def people(self, changes: Mapping[str, Record | None]) -> None:
        for key, value in changes.items():
            tmdb_id = int(key.removeprefix("person:"))
            person = self.session.get(FollowedPerson, tmdb_id)
            if value is None:
                if person is not None:
                    self.session.delete(person)
                continue
            if person is None:
                # The name is fetched later, the works when the People page opens.
                person = FollowedPerson(
                    tmdb_id=tmdb_id, name=person_placeholder(tmdb_id)
                )
                self.session.add(person)
            person.role = value["role"]
            person.followed_at = _parse(value["followed_at"]) or utc_now()
        self.session.flush()

    def orders(self, changes: Mapping[str, Record | None]) -> None:
        for key, value in changes.items():
            name = key.removeprefix("order:")
            place = {item: at for at, item in enumerate(value["ids"] if value else [])}
            if name == "lists":
                query = select(CustomList).order_by(
                    CustomList.sort_order, CustomList.id
                )
                rows = list(self.session.scalars(query))
                rows.sort(key=lambda row: place.get(row.sync_id, len(place)))
                for at, row in enumerate(rows):
                    row.sort_order = at
                continue
            for user, tmdb_id in self.session.execute(
                select(UserMedia, MediaItem.tmdb_id)
                .join(MediaItem, MediaItem.id == UserMedia.media_id)
                .where(MediaItem.media_type == MediaType(name.upper()))
            ):
                user.sort_order = place.get(f"{name}:{tmdb_id}")
        self.session.flush()


def apply_records(
    session: Session,
    changes: Mapping[str, Record | None],
    keep: Set[tuple[str, str]] = frozenset(),
) -> None:
    """Write validated records; ``None`` removes one.

    ``keep`` names the rating/note fields whose local value waits for the user.
    """
    grouped: dict[str, dict[str, Any]] = {}
    for key, value in changes.items():
        validate(key, value)
        kind = kind_of(key)
        if kind is None:
            raise SyncDataError(f"Bilinmeyen kayıt: {key}")
        grouped.setdefault(kind, {})[key] = value
    writer = _Writer(session)
    if "title" in grouped:
        writer.titles(grouped["title"], keep)
    if "episode" in grouped:
        writer.episodes(grouped["episode"])
    if "list" in grouped:
        writer.collections(CustomList, grouped["list"])
    if "tag" in grouped:
        writer.collections(Tag, grouped["tag"])
    if "person" in grouped:
        writer.people(grouped["person"])
    if "order" in grouped:
        writer.orders(grouped["order"])
