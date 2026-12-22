"""An in-memory server and devices for synchronisation tests."""

import json
from dataclasses import asdict

import httpx

from izlek.db.engine import create_session_factory, initialize_database
from izlek.db.models import MediaType
from izlek.repositories.local import (
    EpisodeRepository,
    MediaRepository,
    SeasonRepository,
    UserMediaRepository,
)
from izlek.services.custom_lists import CustomListsService
from izlek.services.tags import TagsService
from izlek.sync.engine import SyncEngine
from izlek.sync.protocol import Change, RemoteRecord, SyncRequest, SyncResponse
from izlek.sync.records import read_records


class MemoryServer:
    """Stores records and versions, as the real server will."""

    def __init__(self, page=1000):
        self.library_id = "library-1"
        self.records = {}
        self.sequence = 0
        self.page = page
        self.requests = []
        self.lose_next_answer = False
        self.before_next_push = None

    def put(self, key, value):
        self.sequence += 1
        self.records[key] = (value, self.sequence)

    def values(self):
        return {key: value for key, (value, _) in self.records.items() if value}

    def exchange(self, request):
        self.requests.append(request)
        if request.library_id != self.library_id:
            return SyncResponse(self.library_id, 0)
        if request.changes:
            if self.before_next_push:
                hook, self.before_next_push = self.before_next_push, None
                hook()
            accepted = {}
            for change in request.changes:
                value = json.loads(json.dumps(change.value))
                stored, version = self.records.get(change.key, (None, 0))
                if version and stored == value:
                    accepted[change.key] = version
                elif version == change.base_version:
                    self.put(change.key, value)
                    accepted[change.key] = self.sequence
            if self.lose_next_answer:
                self.lose_next_answer = False
                raise ConnectionError("yanıt kayboldu")
            return SyncResponse(self.library_id, request.cursor, accepted)
        news = sorted(
            (version, key)
            for key, (_value, version) in self.records.items()
            if version > request.cursor
        )
        part = news[: self.page]
        return SyncResponse(
            self.library_id,
            part[-1][0] if part else request.cursor,
            records=tuple(
                RemoteRecord(key, self.records[key][0], version)
                for version, key in part
            ),
            more=len(news) > len(part),
        )


class Device:
    """One İzlek installation with shortcuts for what a user does."""

    def __init__(self, path, server):
        self.engine = initialize_database(path)
        self.factory = create_session_factory(self.engine)
        self.backups = 0
        self.sync_engine = SyncEngine(self.factory, server, self._backup)
        self.lists = CustomListsService(self.factory)
        self.tags = TagsService(self.factory)

    def _backup(self):
        self.backups += 1

    def sync(self, **options):
        return self.sync_engine.sync(**options)

    def records(self):
        with self.factory() as session:
            return read_records(session)

    def title(self, tmdb_id, kind="movie", name=None):
        with self.factory.begin() as session:
            repo = MediaRepository(session)
            media_type = MediaType(kind.upper())
            media = repo.get_by_tmdb(tmdb_id, media_type)
            if media is None or name:
                media = repo.upsert(tmdb_id, media_type, name or f"Ad {tmdb_id}")
            return media.id

    def edit(self, tmdb_id, kind="movie", **fields):
        """Set user_media columns directly."""
        media_id = self.title(tmdb_id, kind)
        with self.factory.begin() as session:
            row = UserMediaRepository(session)._get_or_create(media_id)
            for name, value in fields.items():
                setattr(row, name, value)

    def row(self, tmdb_id, kind="movie"):
        media_id = self.title(tmdb_id, kind)
        with self.factory() as session:
            return UserMediaRepository(session).get(media_id)

    def episodes(self, tmdb_id, numbers, watched=True, season=1):
        media_id = self.title(tmdb_id, "tv")
        with self.factory.begin() as session:
            row = SeasonRepository(session).upsert(media_id, season)
            repo = EpisodeRepository(session)
            for number in numbers:
                episode = repo.upsert(row.id, number)
                repo.set_watched(episode.id, watched)


class HttpServer:
    """The server's HTTP answers in memory, as an ``httpx.MockTransport`` handler."""

    def __init__(self, memory=None):
        self.memory = memory or MemoryServer()
        self.password = "gizli-parola"
        self.tokens = {}
        self.down = False
        self.requests = 0

    def __call__(self, request):
        self.requests += 1
        if self.down:
            raise httpx.ConnectError("kapalı")
        path = request.url.path
        body = json.loads(request.content) if request.content else {}
        if path == "/api/v1/info":
            return httpx.Response(200, json={"app": "izlek-server", "protocol": 1})
        if path == "/api/v1/devices" and request.method == "POST":
            if body["password"] != self.password:
                return self._refuse("password")
            token = f"anahtar-{len(self.tokens)}-{self.requests}"
            self.tokens[token] = body["name"]
            return httpx.Response(201, json={"token": token})
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        if token not in self.tokens:
            return self._refuse("signed_out")
        if request.method == "DELETE":
            self.tokens.pop(path.rpartition("/")[2], None)
            return httpx.Response(204)
        if path == "/api/v1/devices":
            rows = [
                {
                    "id": key,
                    "name": name,
                    "last_seen_at": "2026-12-22T10:00:00Z",
                    "current": key == token,
                }
                for key, name in self.tokens.items()
            ]
            return httpx.Response(200, json={"devices": rows})
        answer = self.memory.exchange(
            SyncRequest(
                body["library_id"],
                body["cursor"],
                tuple(Change(**change) for change in body["changes"]),
            )
        )
        return httpx.Response(200, json=asdict(answer))

    @staticmethod
    def _refuse(code):
        return httpx.Response(401, json={"code": code, "error": code})
