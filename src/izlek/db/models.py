"""Persistence models for local metadata and personal tracking data."""

from datetime import UTC, date, datetime
from enum import StrEnum
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy import (
    Enum as SqlEnum,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    """Return naive UTC for SQLite's timezone-free datetime storage."""
    return datetime.now(UTC).replace(tzinfo=None)


def new_sync_id() -> str:
    """Identify a list or tag the same way on every device."""
    return str(uuid4())


class MediaType(StrEnum):
    MOVIE = "MOVIE"
    TV = "TV"


class TrackingStatus(StrEnum):
    PLANNED = "PLANNED"
    WATCHING = "WATCHING"
    WATCHED = "WATCHED"


class Base(DeclarativeBase):
    pass


class MediaItem(Base):
    """TMDb metadata; never stores personal tracking state."""

    __tablename__ = "media_item"
    __table_args__ = (UniqueConstraint("tmdb_id", "media_type"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    tmdb_id: Mapped[int] = mapped_column(Integer, nullable=False)
    media_type: Mapped[MediaType] = mapped_column(
        SqlEnum(MediaType, native_enum=False, create_constraint=True), nullable=False
    )
    original_title: Mapped[str] = mapped_column(String(500), nullable=False)
    original_language: Mapped[str | None] = mapped_column(String(20))
    overview: Mapped[str | None] = mapped_column(Text)
    poster_path: Mapped[str | None] = mapped_column(String(500))
    backdrop_path: Mapped[str | None] = mapped_column(String(500))
    release_date: Mapped[date | None] = mapped_column(Date)
    first_air_date: Mapped[date | None] = mapped_column(Date)
    runtime: Mapped[int | None] = mapped_column(Integer)
    metadata_json: Mapped[dict | None] = mapped_column("metadata", JSON)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


class UserMedia(Base):
    """One user's status and favorite flag for a media item."""

    __tablename__ = "user_media"
    __table_args__ = (CheckConstraint(
        "personal_rating IS NULL OR personal_rating BETWEEN 1 AND 10",
        name="ck_user_personal_rating",
    ),)

    media_id: Mapped[int] = mapped_column(
        ForeignKey("media_item.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[TrackingStatus | None] = mapped_column(
        SqlEnum(TrackingStatus, native_enum=False, create_constraint=True)
    )
    status_is_manual: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    favorite: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    sort_order: Mapped[int | None] = mapped_column(Integer)
    personal_rating: Mapped[int | None] = mapped_column(Integer)
    personal_note: Mapped[str] = mapped_column(
        Text, default="", server_default=text("''"), nullable=False
    )
    dismissed: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    watched_at: Mapped[datetime | None] = mapped_column(DateTime)
    rewatch_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0"), nullable=False
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        onupdate=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


class Season(Base):
    """TMDb season metadata for a TV item."""

    __tablename__ = "season"
    __table_args__ = (
        UniqueConstraint("media_id", "season_number"),
        UniqueConstraint("media_id", "tmdb_season_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    media_id: Mapped[int] = mapped_column(
        ForeignKey("media_item.id", ondelete="CASCADE"), nullable=False
    )
    tmdb_season_id: Mapped[int | None] = mapped_column(Integer)
    season_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(String(500))
    overview: Mapped[str | None] = mapped_column(Text)
    poster_path: Mapped[str | None] = mapped_column(String(500))
    air_date: Mapped[date | None] = mapped_column(Date)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)


class Episode(Base):
    """TMDb episode metadata, independent of watched state."""

    __tablename__ = "episode"
    __table_args__ = (
        UniqueConstraint("season_id", "episode_number"),
        UniqueConstraint("season_id", "tmdb_episode_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(
        ForeignKey("season.id", ondelete="CASCADE"), nullable=False
    )
    tmdb_episode_id: Mapped[int | None] = mapped_column(Integer)
    episode_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(String(500))
    overview: Mapped[str | None] = mapped_column(Text)
    air_date: Mapped[date | None] = mapped_column(Date)
    runtime: Mapped[int | None] = mapped_column(Integer)
    still_path: Mapped[str | None] = mapped_column(String(500))
    vote_average: Mapped[float | None] = mapped_column(Float)
    vote_count: Mapped[int | None] = mapped_column(Integer)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime)


class EpisodeProgress(Base):
    """Local episode progress; metadata refreshes must leave it intact."""

    __tablename__ = "episode_progress"

    episode_id: Mapped[int] = mapped_column(
        ForeignKey("episode.id", ondelete="CASCADE"), primary_key=True
    )
    watched: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )
    watched_at: Mapped[datetime | None] = mapped_column(DateTime)
    favorite: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )


class CustomList(Base):
    """A user-created ordered collection."""

    __tablename__ = "custom_list"

    id: Mapped[int] = mapped_column(primary_key=True)
    sync_id: Mapped[str] = mapped_column(
        String(36), default=new_sync_id, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )
    is_universe: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("0"), nullable=False
    )


class CustomListItem(Base):
    """One media item in one custom list, with its own position."""

    __tablename__ = "custom_list_item"

    list_id: Mapped[int] = mapped_column(
        ForeignKey("custom_list.id", ondelete="CASCADE"), primary_key=True
    )
    media_id: Mapped[int] = mapped_column(
        ForeignKey("media_item.id", ondelete="CASCADE"), primary_key=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    added_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


class Tag(Base):
    """A user-defined label that can be attached to local media."""

    __tablename__ = "tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    sync_id: Mapped[str] = mapped_column(
        String(36), default=new_sync_id, unique=True, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


class MediaTag(Base):
    """Many-to-many link between a tag and a media item."""

    __tablename__ = "media_tag"

    tag_id: Mapped[int] = mapped_column(
        ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True
    )
    media_id: Mapped[int] = mapped_column(
        ForeignKey("media_item.id", ondelete="CASCADE"), primary_key=True
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


class TmdbCacheEntry(Base):
    """A cached TMDb response, such as a collection or a title lookup."""

    __tablename__ = "tmdb_cache"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    payload: Mapped[dict | list] = mapped_column(JSON, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now, nullable=False
    )


class FollowedPerson(Base):
    """An actor or director the user follows, with their saved filmography.

    ``credits`` holds the works the follow service picked, with their language; it is
    metadata only, so watched state always comes from ``user_media``.
    """

    __tablename__ = "followed_person"
    __table_args__ = (CheckConstraint(
        "role IN ('actor', 'director')", name="ck_followed_person_role"
    ),)

    tmdb_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    profile_path: Mapped[str | None] = mapped_column(String(500))
    credits: Mapped[dict | None] = mapped_column(JSON)
    credits_synced_at: Mapped[datetime | None] = mapped_column(DateTime)
    followed_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )


class SyncBase(Base):
    """The value of one record as this device and the server last agreed on it.

    A deleted record stays here with an empty value, so a re-created one is sent
    with the version the server expects.
    """

    __tablename__ = "sync_base"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    value: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    version: Mapped[int] = mapped_column(Integer, nullable=False)


class SyncPending(Base):
    """A value sent to the server whose answer has not arrived yet."""

    __tablename__ = "sync_pending"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    value: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))


class SyncConflict(Base):
    """A field the user has to choose; the local value stays in its own table."""

    __tablename__ = "sync_conflict"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    field: Mapped[str] = mapped_column(String(40), primary_key=True)


class SyncState(Base):
    """The one server library this device is linked to."""

    __tablename__ = "sync_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    library_id: Mapped[str | None] = mapped_column(String(64))
    cursor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime)
