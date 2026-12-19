"""Versioned, full-fidelity local JSON import and export."""

import json
import os
import tempfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import (
    FollowedPerson,
    MediaTag,
    MediaType,
    TrackingStatus,
    utc_now,
)
from izlek.repositories.local import (
    CustomListRepository,
    EpisodeRepository,
    MediaRepository,
    SeasonRepository,
    TagRepository,
    TransferRepository,
    UserMediaRepository,
)
from izlek.services.imdb_import import (
    MAX_UNMATCHED_TITLES,
    ImdbCancelled,
    ImdbOptions,
    ImdbResolver,
    imdb_to_export,
    looks_like_imdb_csv,
    parse_imdb_csv,
)
from izlek.services.import_adapters import (
    ExternalImport,
    ExternalImportError,
    detect_trakt_payload,
    letterboxd_to_export,
    load_json_payload,
    trakt_to_export,
)
from izlek.services.metadata_retention import (
    MetadataRetentionService,
    is_metadata_expired,
    placeholder_title,
)
from izlek.services.transfer_schema import (
    SCHEMA_VERSION,
    EpisodeMetadata,
    IzlekExport,
    MediaExport,
    SeasonMetadata,
)

_MAX_IMPORT_BYTES = 64 * 1024 * 1024
_CSV_SUFFIXES = {".csv"}
_SCHEMA_MIGRATIONS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    1: lambda payload: dict(payload),  # v1 has no personal card order.
    2: lambda payload: dict(payload),  # v2 has no personal reviews/dismissals.
    3: lambda payload: dict(payload),  # v3 has no watched_at / rewatch_count.
    4: lambda payload: dict(payload),  # v4 has no user tags.
    5: lambda payload: dict(payload),  # v5 has no favourite episodes.
}
_BLOCKED_METADATA_KEYS = {
    "access_token",
    "authorization",
    "cache_path",
    "cachepath",
    "local_path",
    "localpath",
    "backdrop",
    "poster",
    "still",
    "token",
}


class TransferError(ValueError):
    """A safe validation or file-format error for the import UI."""


class TransferCancelled(TransferError):
    """The user stopped a long import step; nothing was changed."""


def _app_version() -> str:
    try:
        return version("izlek")
    except PackageNotFoundError:
        return "1.0.0"


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def _clean_metadata(value: Any) -> Any:
    """Drop secret/local-path keys while retaining portable TMDb JSON."""
    if isinstance(value, dict):
        return {
            str(key): _clean_metadata(item)
            for key, item in value.items()
            if str(key).casefold() not in _BLOCKED_METADATA_KEYS
        }
    if isinstance(value, list):
        return [_clean_metadata(item) for item in value]
    return value


def _migrate_schema(payload: dict[str, Any]) -> dict[str, Any]:
    """Apply sequential migrations before validating the current schema."""
    raw_version = payload.get("schema_version")
    if isinstance(raw_version, bool) or not isinstance(raw_version, int):
        raise TransferError("schema_version eksik veya geçersiz")
    if raw_version > SCHEMA_VERSION:
        raise TransferError(
            f"Bu dosya daha yeni bir İzlek şeması kullanıyor: {raw_version}"
        )
    migrated = dict(payload)
    while raw_version < SCHEMA_VERSION:
        migration = _SCHEMA_MIGRATIONS.get(raw_version)
        if migration is None:
            raise TransferError(
                f"Şema {raw_version} için import migration'ı bulunamadı"
            )
        migrated = migration(migrated)
        raw_version += 1
        migrated["schema_version"] = raw_version
    return migrated


def _prefer_imported(imported_at: datetime | None, local_at: datetime | None) -> bool:
    imported = _naive(imported_at)
    local = _naive(local_at)
    if local is None:
        return True
    return imported is not None and imported >= local


def _validation_message(exc: ValidationError) -> str:
    first = exc.errors(include_url=False)[0]
    location = ".".join(str(part) for part in first["loc"])
    return f"Şema doğrulanamadı: {location or 'root'} — {first['msg']}"


def _has_media_payload(record: MediaExport) -> bool:
    return any(
        (
            record.overview,
            record.poster_path,
            record.backdrop_path,
            record.release_date,
            record.first_air_date,
            record.runtime,
            record.original_language,
            record.metadata,
        )
    )


def _has_season_payload(season: SeasonMetadata) -> bool:
    return any(
        (
            season.tmdb_season_id,
            season.name,
            season.overview,
            season.poster_path,
            season.air_date,
            season.last_synced_at,
        )
    )


def _has_episode_payload(episode: EpisodeMetadata) -> bool:
    return any(
        (
            episode.tmdb_episode_id,
            episode.name,
            episode.overview,
            episode.air_date,
            episode.runtime,
            episode.still_path,
            episode.last_synced_at,
        )
    )


def _strip_expired_media(
    record: MediaExport, *, now: datetime
) -> tuple[MediaExport, int]:
    """Drop TMDb fields older than retention; keep identity rows for personal data."""
    skipped = 0
    media_expired = is_metadata_expired(
        record.last_synced_at, fallback=record.created_at, now=now
    )
    seasons: list[SeasonMetadata] = []
    for season in record.seasons:
        season_expired = (
            is_metadata_expired(
                season.last_synced_at, fallback=record.created_at, now=now
            )
            if season.last_synced_at is not None or _has_season_payload(season)
            else media_expired
        )
        episodes: list[EpisodeMetadata] = []
        for episode in season.episodes:
            episode_age = episode.last_synced_at or season.last_synced_at
            episode_expired = (
                is_metadata_expired(
                    episode_age, fallback=record.created_at, now=now
                )
                if episode_age is not None or _has_episode_payload(episode)
                else season_expired
            )
            if episode_expired and _has_episode_payload(episode):
                skipped += 1
                episodes.append(
                    EpisodeMetadata(episode_number=episode.episode_number)
                )
            else:
                episodes.append(episode)
        if season_expired and (_has_season_payload(season) or season.episodes):
            if _has_season_payload(season):
                skipped += 1
            seasons.append(
                SeasonMetadata(
                    season_number=season.season_number,
                    episodes=episodes,
                )
            )
        else:
            seasons.append(season.model_copy(update={"episodes": episodes}))
    updates: dict[str, Any] = {"seasons": seasons}
    if media_expired and _has_media_payload(record):
        skipped += 1
        updates.update(
            {
                "original_title": placeholder_title(
                    record.media_type, record.tmdb_id
                ),
                "original_language": None,
                "overview": None,
                "poster_path": None,
                "backdrop_path": None,
                "release_date": None,
                "first_air_date": None,
                "runtime": None,
                "metadata": None,
                "last_synced_at": None,
            }
        )
    return record.model_copy(update=updates), skipped


def prepare_document_for_import(
    document: IzlekExport, *, now: datetime | None = None
) -> tuple[IzlekExport, int]:
    """Strip expired TMDb metadata while preserving personal sections."""
    current = now or datetime.now(UTC)
    media: list[MediaExport] = []
    skipped = 0
    for record in document.media:
        cleaned, count = _strip_expired_media(record, now=current)
        media.append(cleaned)
        skipped += count
    return document.model_copy(update={"media": media}), skipped


_STATUS_RANK = {
    TrackingStatus.PLANNED: 1,
    TrackingStatus.WATCHING: 2,
    TrackingStatus.WATCHED: 3,
}


def _upgrade_tracking(state: Any, record: Any) -> None:
    """Apply an external row without ever lowering what the user has locally."""
    incoming = TrackingStatus(record.status) if record.status else None
    current = state.status
    if incoming is not None and (
        current is None or _STATUS_RANK[incoming] > _STATUS_RANK[current]
    ):
        state.status = incoming
        state.status_is_manual = bool(record.status_is_manual)
        state.updated_at = max(
            state.updated_at, _naive(record.updated_at) or state.updated_at
        )
    if record.personal_rating is not None and state.personal_rating is None:
        state.personal_rating = record.personal_rating
    if record.personal_note and not state.personal_note:
        state.personal_note = record.personal_note
    imported_added = _naive(record.added_at)
    if imported_added is not None:
        state.added_at = min(state.added_at, imported_added)


def write_private_file(target: Path, content: str) -> None:
    """Replace ``target`` atomically with owner-only (0600) permissions."""
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        descriptor, name = tempfile.mkstemp(
            prefix=f".{target.name}.", dir=target.parent
        )
        temporary = Path(name)
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(0o600)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class TransferService:
    """Export and merge portable user data using one local transaction."""

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        *,
        imdb_resolver_factory: Callable[[sessionmaker[Session]], ImdbResolver | None]
        | None = None,
    ) -> None:
        self._factory = session_factory
        self._owned_engine: Engine | None = None
        self._imdb_resolver_factory = imdb_resolver_factory

    def _sessions(self) -> sessionmaker[Session]:
        if self._factory is None:
            self._owned_engine = initialize_database()
            self._factory = create_session_factory(self._owned_engine)
        return self._factory

    def build_export(self, *, exported_at: datetime | None = None) -> IzlekExport:
        """Build one portable document without tokens or image-cache paths."""
        with self._sessions()() as session:
            # SQLite's legacy transaction mode does not begin on SELECT.
            # All seven tables must come from one consistent backup snapshot.
            session.connection().exec_driver_sql("BEGIN")
            records = TransferRepository(session)
            media_rows = records.media()
            tracking_rows = records.tracking()
            season_rows = records.seasons()
            episode_rows = records.episodes()
            progress_rows = records.episode_progress()
            list_rows = records.lists()
            list_item_rows = records.list_items()
            tag_rows = records.tags()
            tag_item_rows = records.tag_items()
            people_rows = records.followed_people()

            media_by_id = {item.id: item for item in media_rows}
            seasons_by_id = {item.id: item for item in season_rows}
            episodes_by_id = {item.id: item for item in episode_rows}
            episodes_by_season: dict[int, list] = defaultdict(list)
            seasons_by_media: dict[int, list] = defaultdict(list)
            for season in season_rows:
                seasons_by_media[season.media_id].append(season)
            for episode in episode_rows:
                episodes_by_season[episode.season_id].append(episode)

            media = []
            for item in media_rows:
                seasons = []
                for season in seasons_by_media[item.id]:
                    seasons.append(
                        {
                            "season_number": season.season_number,
                            "tmdb_season_id": season.tmdb_season_id,
                            "name": season.name,
                            "overview": season.overview,
                            "poster_path": season.poster_path,
                            "air_date": season.air_date,
                            "last_synced_at": _aware(season.last_synced_at),
                            "episodes": [
                                {
                                    "episode_number": episode.episode_number,
                                    "tmdb_episode_id": episode.tmdb_episode_id,
                                    "name": episode.name,
                                    "overview": episode.overview,
                                    "air_date": episode.air_date,
                                    "runtime": episode.runtime,
                                    "still_path": episode.still_path,
                                    "last_synced_at": _aware(episode.last_synced_at),
                                }
                                for episode in episodes_by_season[season.id]
                            ],
                        }
                    )
                media.append(
                    {
                        "tmdb_id": item.tmdb_id,
                        "media_type": item.media_type.value,
                        "original_title": item.original_title,
                        "original_language": item.original_language,
                        "overview": item.overview,
                        "poster_path": item.poster_path,
                        "backdrop_path": item.backdrop_path,
                        "release_date": item.release_date,
                        "first_air_date": item.first_air_date,
                        "runtime": item.runtime,
                        "metadata": _clean_metadata(item.metadata_json),
                        "last_synced_at": _aware(item.last_synced_at),
                        "created_at": _aware(item.created_at),
                        "updated_at": _aware(item.updated_at),
                        "seasons": seasons,
                    }
                )

            tracking = []
            favorites = []
            for state in tracking_rows:
                item = media_by_id[state.media_id]
                identity = {
                    "tmdb_id": item.tmdb_id,
                    "media_type": item.media_type.value,
                }
                tracking.append(
                    {
                        **identity,
                        "status": state.status.value if state.status else None,
                        "status_is_manual": state.status_is_manual,
                        "sort_order": state.sort_order,
                        "personal_rating": state.personal_rating,
                        "personal_note": state.personal_note,
                        "dismissed": state.dismissed,
                        "watched_at": _aware(state.watched_at),
                        "rewatch_count": state.rewatch_count or 0,
                        "added_at": _aware(state.added_at),
                        "updated_at": _aware(state.updated_at),
                    }
                )
                if state.favorite:
                    favorites.append(identity)

            progress = []
            for state in progress_rows:
                episode = episodes_by_id[state.episode_id]
                season = seasons_by_id[episode.season_id]
                item = media_by_id[season.media_id]
                progress.append(
                    {
                        "tmdb_id": item.tmdb_id,
                        "media_type": "TV",
                        "season_number": season.season_number,
                        "episode_number": episode.episode_number,
                        "watched": state.watched,
                        "watched_at": _aware(state.watched_at),
                        "favorite": bool(state.favorite),
                    }
                )

            items_by_list: dict[int, list] = defaultdict(list)
            for member in list_item_rows:
                item = media_by_id[member.media_id]
                items_by_list[member.list_id].append(
                    {
                        "tmdb_id": item.tmdb_id,
                        "media_type": item.media_type.value,
                        "sort_order": member.sort_order,
                        "added_at": _aware(member.added_at),
                    }
                )
            lists = [
                {
                    "name": custom_list.name,
                    "sort_order": custom_list.sort_order,
                    "created_at": _aware(custom_list.created_at),
                    "is_universe": custom_list.is_universe,
                    "items": items_by_list[custom_list.id],
                }
                for custom_list in list_rows
            ]
            items_by_tag: dict[int, list] = defaultdict(list)
            for member in tag_item_rows:
                item = media_by_id[member.media_id]
                items_by_tag[member.tag_id].append(
                    {
                        "tmdb_id": item.tmdb_id,
                        "media_type": item.media_type.value,
                        "added_at": _aware(member.added_at),
                    }
                )
            tags = [
                {
                    "name": tag.name,
                    "created_at": _aware(tag.created_at),
                    "items": items_by_tag[tag.id],
                }
                for tag in tag_rows
            ]
            followed_people = [
                {
                    "tmdb_id": person.tmdb_id,
                    "name": person.name,
                    "role": person.role,
                    "profile_path": person.profile_path,
                    "followed_at": _aware(person.followed_at),
                }
                for person in people_rows
            ]

        return IzlekExport.model_validate(
            {
                "schema_version": SCHEMA_VERSION,
                "exported_at": _aware(exported_at or datetime.now(UTC)),
                "app_version": _app_version(),
                "media": media,
                "tracking": tracking,
                "episodes": progress,
                "favorites": favorites,
                "lists": lists,
                "tags": tags,
                "followed_people": followed_people,
            }
        )

    def export_file(self, path: Path) -> dict[str, int | str]:
        document = self.build_export()
        target = path.with_suffix(".json") if not path.suffix else path
        content = (
            json.dumps(document.model_dump(mode="json"), ensure_ascii=False, indent=2)
            + "\n"
        )
        write_private_file(target, content)
        return {**self.summary(document), "bytes": len(content.encode("utf-8"))}

    def _read_bytes(self, path: Path) -> bytes:
        try:
            if path.stat().st_size > _MAX_IMPORT_BYTES:
                raise TransferError("Import dosyası 64 MiB sınırını aşıyor")
            with path.open("rb") as stream:
                content = stream.read(_MAX_IMPORT_BYTES + 1)
            if len(content) > _MAX_IMPORT_BYTES:
                raise TransferError("Import dosyası 64 MiB sınırını aşıyor")
            return content
        except FileNotFoundError:
            raise TransferError("Import dosyası bulunamadı") from None
        except OSError:
            raise TransferError("Import dosyası okunamadı") from None

    def _parse_imdb(
        self,
        path: Path,
        content: bytes,
        options: ImdbOptions | None,
        progress: Callable[[int, int], None] | None,
        cancelled: Callable[[], bool] | None,
    ) -> ExternalImport:
        try:
            imdb_file = parse_imdb_csv(path, content)
        except ExternalImportError as exc:
            raise TransferError(str(exc)) from None
        if not imdb_file.rows:
            raise TransferError("IMDb dosyasında içe aktarılabilir satır yok")
        factory = self._imdb_resolver_factory
        resolver = factory(self._sessions()) if factory is not None else None
        if resolver is None:
            raise TransferError(
                "IMDb dosyası için TMDb bağlantısı gerekli. Önce TMDb tokenını ekle."
            )
        try:
            matches = resolver.resolve(
                imdb_file.rows, progress=progress, cancelled=cancelled
            )
            result = imdb_to_export(imdb_file, matches, options)
        except ImdbCancelled:
            raise TransferCancelled("IMDb eşleştirmesi durduruldu") from None
        except ExternalImportError as exc:
            raise TransferError(str(exc)) from None
        except ValidationError as exc:
            raise TransferError(_validation_message(exc)) from None
        finally:
            resolver.close()
        return replace(
            result.external,
            details={
                "imdb_kind": result.kind,
                "unmatched": len(result.unmatched),
                "unmatched_titles": result.unmatched[:MAX_UNMATCHED_TITLES],
                "suggested_list_name": result.suggested_list_name,
                "rows": len(imdb_file.rows) + imdb_file.skipped,
            },
        )

    def parse_import(
        self,
        path: Path,
        *,
        imdb_options: ImdbOptions | None = None,
        progress: Callable[[int, int], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> ExternalImport:
        """Detect İzlek/Trakt JSON, Letterboxd or IMDb CSV and normalize."""
        content = self._read_bytes(path)
        suffix = path.suffix.casefold()
        if suffix in _CSV_SUFFIXES and looks_like_imdb_csv(content):
            return self._parse_imdb(path, content, imdb_options, progress, cancelled)
        if suffix in _CSV_SUFFIXES:
            try:
                return letterboxd_to_export(path, content)
            except ExternalImportError as exc:
                raise TransferError(str(exc)) from None
            except ValidationError as exc:
                raise TransferError(_validation_message(exc)) from None
        try:
            raw = load_json_payload(content)
        except ExternalImportError as exc:
            raise TransferError(str(exc)) from None
        except UnicodeError:
            raise TransferError("Import dosyası okunamadı") from None
        if detect_trakt_payload(raw):
            try:
                return trakt_to_export(raw)
            except ExternalImportError as exc:
                raise TransferError(str(exc)) from None
            except ValidationError as exc:
                raise TransferError(_validation_message(exc)) from None
        if not isinstance(raw, dict):
            raise TransferError(
                "İzlek export JSON object veya Trakt export dizisi olmalı"
            )
        try:
            document = IzlekExport.model_validate(_migrate_schema(raw))
        except TransferError:
            raise
        except ValidationError as exc:
            raise TransferError(_validation_message(exc)) from None
        return ExternalImport(document=document, source="izlek", skipped=0)

    def read_file(self, path: Path) -> IzlekExport:
        return self.parse_import(path).document

    @staticmethod
    def summary(
        document: IzlekExport,
        *,
        source: str = "izlek",
        skipped: int = 0,
        metadata_skipped: int = 0,
    ) -> dict[str, int | str]:
        media_keys = {(item.media_type, item.tmdb_id) for item in document.media}
        list_names = {item.name.casefold() for item in document.lists}
        return {
            "schema_version": document.schema_version,
            "app_version": document.app_version,
            "source": source,
            "skipped": skipped,
            "metadata_skipped": metadata_skipped,
            "media": len(media_keys),
            "movies": sum(kind == "MOVIE" for kind, _ in media_keys),
            "shows": sum(kind == "TV" for kind, _ in media_keys),
            "tracking": len(document.tracking),
            "episode_progress": len(document.episodes),
            "favorites": len(document.favorites),
            "lists": len(list_names),
            "list_items": sum(len(item.items) for item in document.lists),
            "duplicate_media": len(document.media) - len(media_keys),
            "duplicate_lists": len(document.lists) - len(list_names),
            "tags": len({item.name.casefold() for item in document.tags}),
            "tag_items": sum(len(item.items) for item in document.tags),
        }

    def preview_file(
        self,
        path: Path,
        *,
        imdb_options: ImdbOptions | None = None,
        progress: Callable[[int, int], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        parsed = self.parse_import(
            path, imdb_options=imdb_options, progress=progress, cancelled=cancelled
        )
        _, metadata_skipped = prepare_document_for_import(parsed.document)
        summary: dict[str, Any] = dict(
            self.summary(
                parsed.document,
                source=parsed.source,
                skipped=parsed.skipped,
                metadata_skipped=metadata_skipped,
            )
        )
        if parsed.details:
            summary.update(parsed.details)
        return summary

    def import_file(
        self,
        path: Path,
        *,
        imdb_options: ImdbOptions | None = None,
        progress: Callable[[int, int], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> dict[str, int]:
        parsed = self.parse_import(
            path, imdb_options=imdb_options, progress=progress, cancelled=cancelled
        )
        document, metadata_skipped = prepare_document_for_import(parsed.document)
        report = {
            "media_created": 0,
            "media_merged": 0,
            "tracking_merged": 0,
            "episode_progress_merged": 0,
            "lists_created": 0,
            "lists_merged": 0,
            "list_items_added": 0,
            "list_items_existing": 0,
            "tags_created": 0,
            "tags_merged": 0,
            "tag_items_added": 0,
            "people_followed": 0,
            "skipped": parsed.skipped,
            "metadata_skipped": metadata_skipped,
        }
        with self._sessions().begin() as session:
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
            self._import_document(
                session, document, report, upgrade_only=parsed.source == "imdb"
            )
        # Absolute age may still leave edge cases; prune never resurrects fields.
        MetadataRetentionService(self._sessions()).prune()
        if parsed.source == "imdb":
            report["imdb_titles"] = len(document.media)
            report["imdb_unmatched"] = int((parsed.details or {}).get("unmatched", 0))
        return report

    def _import_document(
        self,
        session: Session,
        document: IzlekExport,
        report: dict[str, int],
        *,
        upgrade_only: bool = False,
    ) -> None:
        """Merge ``document``; ``upgrade_only`` never lowers a local status.

        Upgrade-only merges (IMDb) also never clear a local rating or note: an
        IMDb watchlist row must not turn a watched film back into planned.
        """
        media_repo = MediaRepository(session)
        season_repo = SeasonRepository(session)
        episode_repo = EpisodeRepository(session)
        user_repo = UserMediaRepository(session)
        list_repo = CustomListRepository(session)
        media_by_key = {}
        episode_by_key = {}

        for record in document.media:
            media_type = MediaType(record.media_type)
            existing = media_repo.get_by_tmdb(record.tmdb_id, media_type)
            if existing is None or _prefer_imported(
                record.last_synced_at, existing.last_synced_at
            ):
                item = media_repo.upsert(
                    record.tmdb_id,
                    media_type,
                    record.original_title,
                    original_language=record.original_language,
                    overview=record.overview,
                    poster_path=record.poster_path,
                    backdrop_path=record.backdrop_path,
                    release_date=record.release_date,
                    first_air_date=record.first_air_date,
                    runtime=record.runtime,
                    metadata_json=_clean_metadata(record.metadata),
                    last_synced_at=_naive(record.last_synced_at),
                )
            else:
                item = existing
            if existing is None:
                report["media_created"] += 1
                item.created_at = _naive(record.created_at) or item.created_at
                item.updated_at = _naive(record.updated_at) or item.updated_at
            else:
                report["media_merged"] += 1
                imported_created = _naive(record.created_at)
                if imported_created is not None:
                    item.created_at = min(item.created_at, imported_created)
                imported_updated = _naive(record.updated_at)
                if imported_updated is not None:
                    item.updated_at = max(item.updated_at, imported_updated)
            media_by_key[(record.media_type, record.tmdb_id)] = item

            local_seasons = {
                season.season_number: season
                for season in season_repo.list_for_media(item.id)
            }
            for season_data in record.seasons:
                local_season = local_seasons.get(season_data.season_number)
                prefer_season = local_season is None or _prefer_imported(
                    season_data.last_synced_at, local_season.last_synced_at
                )
                if prefer_season:
                    season = season_repo.upsert(
                        item.id,
                        season_data.season_number,
                        tmdb_season_id=season_data.tmdb_season_id,
                        name=season_data.name,
                        overview=season_data.overview,
                        poster_path=season_data.poster_path,
                        air_date=season_data.air_date,
                        last_synced_at=_naive(season_data.last_synced_at),
                    )
                else:
                    season = local_season
                local_seasons[season_data.season_number] = season
                local_episodes = {
                    episode.episode_number: episode
                    for episode in episode_repo.list_for_season(season.id)
                }
                for episode_data in season_data.episodes:
                    local_episode = local_episodes.get(episode_data.episode_number)
                    episode = local_episode
                    if prefer_season or local_episode is None:
                        episode = episode_repo.upsert(
                            season.id,
                            episode_data.episode_number,
                            tmdb_episode_id=episode_data.tmdb_episode_id
                            if episode_data.tmdb_episode_id is not None
                            else getattr(local_episode, "tmdb_episode_id", None),
                            name=episode_data.name
                            if episode_data.name is not None
                            else getattr(local_episode, "name", None),
                            overview=episode_data.overview
                            if episode_data.overview is not None
                            else getattr(local_episode, "overview", None),
                            air_date=episode_data.air_date
                            if episode_data.air_date is not None
                            else getattr(local_episode, "air_date", None),
                            runtime=episode_data.runtime
                            if episode_data.runtime is not None
                            else getattr(local_episode, "runtime", None),
                            still_path=episode_data.still_path
                            if episode_data.still_path is not None
                            else getattr(local_episode, "still_path", None),
                            last_synced_at=_naive(episode_data.last_synced_at)
                            if episode_data.last_synced_at is not None
                            else getattr(local_episode, "last_synced_at", None),
                        )
                    local_episodes[episode_data.episode_number] = episode
                    episode_by_key[
                        (
                            record.tmdb_id,
                            season_data.season_number,
                            episode_data.episode_number,
                        )
                    ] = episode

        applied_tracking: set[tuple[str, int]] = set()
        for record in document.tracking:
            media = media_by_key[(record.media_type, record.tmdb_id)]
            state = user_repo.get(media.id)
            missing_state = state is None
            if state is None:
                state = user_repo.set_favorite(media.id, False)
            if upgrade_only and not missing_state:
                _upgrade_tracking(state, record)
                report["tracking_merged"] += 1
                continue
            if missing_state or _prefer_imported(record.updated_at, state.updated_at):
                state.status = TrackingStatus(record.status) if record.status else None
                state.status_is_manual = record.status_is_manual and bool(record.status)
                if record.sort_order is not None:
                    state.sort_order = record.sort_order
                if "personal_rating" in record.model_fields_set:
                    state.personal_rating = record.personal_rating
                if record.personal_note is not None:
                    state.personal_note = record.personal_note
                if record.dismissed is not None:
                    state.dismissed = record.dismissed
                if "watched_at" in record.model_fields_set:
                    state.watched_at = _naive(record.watched_at)
                if "rewatch_count" in record.model_fields_set:
                    state.rewatch_count = record.rewatch_count
                state.added_at = min(
                    state.added_at, _naive(record.added_at) or state.added_at
                )
                state.updated_at = _naive(record.updated_at) or state.updated_at
                applied_tracking.add((record.media_type, record.tmdb_id))
            report["tracking_merged"] += 1

        for record in document.favorites:
            media = media_by_key[(record.media_type, record.tmdb_id)]
            user_repo.set_favorite(media.id, True)

        for record in document.tracking:
            key = (record.media_type, record.tmdb_id)
            if key not in applied_tracking:
                continue
            media = media_by_key[key]
            state = user_repo.get(media.id)
            assert state is not None
            state.added_at = min(
                state.added_at, _naive(record.added_at) or state.added_at
            )
            state.updated_at = _naive(record.updated_at) or state.updated_at

        for record in document.episodes:
            episode = episode_by_key[
                (record.tmdb_id, record.season_number, record.episode_number)
            ]
            progress = episode_repo.get_progress(episode.id)
            if progress is None:
                progress = episode_repo.set_watched(episode.id, record.watched)
                progress.watched_at = _naive(record.watched_at)
            elif record.watched and not progress.watched:
                progress = episode_repo.set_watched(episode.id, True)
                progress.watched_at = _naive(record.watched_at)
            elif record.watched and record.watched_at is not None:
                imported_at = _naive(record.watched_at)
                if progress.watched_at is None or (
                    imported_at is not None and imported_at > progress.watched_at
                ):
                    progress.watched_at = imported_at
            if record.favorite and not progress.favorite:
                progress.favorite = True
            report["episode_progress_merged"] += 1

        lists_by_name = {
            custom_list.name.casefold(): custom_list
            for custom_list in list_repo.list_all()
        }
        for record in document.lists:
            key = record.name.strip().casefold()
            custom_list = lists_by_name.get(key)
            if custom_list is None:
                custom_list = list_repo.create(record.name.strip(), record.sort_order)
                custom_list.created_at = (
                    _naive(record.created_at) or custom_list.created_at
                )
                lists_by_name[key] = custom_list
                report["lists_created"] += 1
            else:
                report["lists_merged"] += 1
            if record.is_universe:
                custom_list.is_universe = True
            existing_members = {
                member.media_id: member
                for member in list_repo.list_items(custom_list.id)
            }
            for member_data in record.items:
                media = media_by_key[(member_data.media_type, member_data.tmdb_id)]
                if media.id in existing_members:
                    report["list_items_existing"] += 1
                    continue
                member = list_repo.add_item(
                    custom_list.id, media.id, member_data.sort_order
                )
                member.added_at = _naive(member_data.added_at) or member.added_at
                existing_members[media.id] = member
                report["list_items_added"] += 1

        tag_repo = TagRepository(session)
        tags_by_name = {tag.name.casefold(): tag for tag in tag_repo.list_all()}
        for record in document.tags:
            key = record.name.casefold()
            tag = tags_by_name.get(key)
            if tag is None:
                tag = tag_repo.create(record.name)
                tag.created_at = _naive(record.created_at) or tag.created_at
                tags_by_name[key] = tag
                report["tags_created"] += 1
            else:
                report["tags_merged"] += 1
            for member_data in record.items:
                media = media_by_key[(member_data.media_type, member_data.tmdb_id)]
                if session.get(MediaTag, (tag.id, media.id)) is not None:
                    continue
                link = tag_repo.attach(tag.id, media.id)
                link.added_at = _naive(member_data.added_at) or link.added_at
                report["tag_items_added"] += 1

        for record in document.followed_people:
            # Credits are not exported; the People page fetches them again.
            if session.get(FollowedPerson, record.tmdb_id) is not None:
                continue
            session.add(FollowedPerson(
                tmdb_id=record.tmdb_id,
                name=record.name,
                role=record.role,
                profile_path=record.profile_path,
                followed_at=_naive(record.followed_at) or utc_now(),
            ))
            report["people_followed"] += 1

        session.flush()

    def close(self) -> None:
        if self._owned_engine is not None:
            self._owned_engine.dispose()
