"""The HTTP side: sign a device in, exchange records, manage devices."""

from __future__ import annotations

import hmac
import json
import time
from collections.abc import Callable
from typing import Any

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from izlek_server import PROTOCOL, VERSION
from izlek_server.store import InvalidChange, Store

MAX_BODY_BYTES = 5 * 1024 * 1024
MAX_LOGIN_BYTES = 4096
MIN_PASSWORD = 8
MAX_PASSWORD = 256
WINDOW_SECONDS = 600
DEVICE_ATTEMPTS = 8
TOTAL_ATTEMPTS = 40


class Refused(Exception):
    """An answer the apps can explain: a stable code and a readable message."""

    def __init__(
        self, status: int, code: str, message: str, headers: dict | None = None
    ) -> None:
        super().__init__(message)
        self.response = JSONResponse(
            {"code": code, "error": message}, status, headers=headers
        )


class Attempts:
    """Wrong passwords of the last ten minutes, per address and in total."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._failures: list[tuple[float, str]] = []

    def wait(self, client: str) -> int:
        now = self._clock()
        self._failures = [
            item for item in self._failures if now - item[0] < WINDOW_SECONDS
        ]
        mine = [at for at, name in self._failures if name == client]
        blocking = []
        if len(mine) >= DEVICE_ATTEMPTS:
            blocking.append(mine[-DEVICE_ATTEMPTS])
        if len(self._failures) >= TOTAL_ATTEMPTS:
            blocking.append(self._failures[-TOTAL_ATTEMPTS][0])
        if not blocking:
            return 0
        return max(1, int(max(blocking) + WINDOW_SECONDS - now) + 1)

    def failed(self, client: str) -> None:
        self._failures.append((self._clock(), client))

    def succeeded(self, client: str) -> None:
        self._failures = [item for item in self._failures if item[1] != client]


def _no_constant(name: str) -> None:
    # NaN and Infinity are not JSON; stored, they would break every later answer.
    raise ValueError(name)


async def _json(request: Request, limit: int) -> dict[str, Any]:
    # A web page cannot send this type to another site without asking first.
    kind = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if kind != "application/json":
        raise Refused(415, "format", "İstek JSON olmalı.")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise Refused(413, "too_large", "İstek çok büyük.")
    try:
        value = json.loads(body, parse_constant=_no_constant)
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict):
        raise Refused(400, "format", "İstek okunamadı.")
    if value.get("protocol") != PROTOCOL:
        raise Refused(
            409,
            "protocol",
            f"Uygulama ile sunucu sürümü uyuşmuyor (sunucu: {PROTOCOL}).",
            {"X-Izlek-Protocol": str(PROTOCOL)},
        )
    return value


def create_app(
    store: Store,
    password: str,
    *,
    trust_proxy: bool = False,
    clock: Callable[[], float] = time.monotonic,
) -> Starlette:
    """Build the application; ``trust_proxy`` reads the client from Caddy."""
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise ValueError(
            f"Parola {MIN_PASSWORD}–{MAX_PASSWORD} karakter olmalı (IZLEK_PASSWORD)."
        )
    attempts = Attempts(clock)

    def client_of(request: Request) -> str:
        # The proxy appends the address it saw; earlier ones are the client's.
        forwarded = request.headers.get("x-forwarded-for", "") if trust_proxy else ""
        last = forwarded.rpartition(",")[2].strip()
        return last or (request.client.host if request.client else "?")

    async def signed_in(request: Request) -> str:
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        device = None
        if scheme.lower() == "bearer" and token:
            device = await run_in_threadpool(store.device_for, token.strip())
        if device is None:
            raise Refused(
                401,
                "signed_out",
                "Bu cihazın bağlantısı kaldırılmış; yeniden bağlan.",
                {"WWW-Authenticate": "Bearer"},
            )
        return device

    async def health(_request: Request) -> Response:
        await run_in_threadpool(store.ping)
        return JSONResponse({"ok": True})

    async def info(_request: Request) -> Response:
        return JSONResponse(
            {"app": "izlek-server", "version": VERSION, "protocol": PROTOCOL}
        )

    async def devices(request: Request) -> Response:
        if request.method == "GET":
            current = await signed_in(request)
            rows = await run_in_threadpool(store.devices)
            return JSONResponse(
                {"devices": [{**row, "current": row["id"] == current} for row in rows]}
            )
        body = await _json(request, MAX_LOGIN_BYTES)
        client = client_of(request)
        wait = attempts.wait(client)
        if wait:
            raise Refused(
                429,
                "too_many",
                "Çok fazla hatalı deneme. Biraz bekleyip tekrar dene.",
                {"Retry-After": str(wait)},
            )
        given, name = body.get("password"), body.get("name")
        if not isinstance(given, str) or not isinstance(name, str):
            raise Refused(400, "format", "Parola ve cihaz adı gerekli.")
        if not hmac.compare_digest(
            given.encode(errors="replace"), password.encode(errors="replace")
        ):
            attempts.failed(client)
            raise Refused(401, "password", "Parola yanlış.")
        attempts.succeeded(client)
        name = " ".join("".join(c if c.isprintable() else " " for c in name).split())
        token = await run_in_threadpool(store.add_device, name[:80] or "Adsız cihaz")
        return JSONResponse({"token": token}, 201)

    async def device(request: Request) -> Response:
        await signed_in(request)
        if not await run_in_threadpool(
            store.remove_device, request.path_params["device_id"]
        ):
            raise Refused(404, "not_found", "Cihaz bulunamadı.")
        return Response(status_code=204)

    async def sync(request: Request) -> Response:
        await signed_in(request)
        body = await _json(request, MAX_BODY_BYTES)
        try:
            answer = await run_in_threadpool(
                store.exchange,
                body.get("library_id"),
                body.get("cursor"),
                body.get("changes"),
            )
        except InvalidChange as exc:
            raise Refused(400, "invalid", str(exc)) from None
        return JSONResponse(answer)

    async def refused(_request: Request, exc: Exception) -> Response:
        assert isinstance(exc, Refused)
        return exc.response

    async def http_error(_request: Request, exc: Exception) -> Response:
        assert isinstance(exc, HTTPException)
        return JSONResponse(
            {"code": "http", "error": "Desteklenmeyen istek."},
            exc.status_code,
            headers=exc.headers,
        )

    async def failure(_request: Request, _exc: Exception) -> Response:
        return JSONResponse({"code": "server", "error": "Sunucu hatası."}, 500)

    return Starlette(
        routes=[
            Route("/api/health", health),
            Route("/api/v1/info", info),
            Route("/api/v1/devices", devices, methods=["GET", "POST"]),
            Route("/api/v1/devices/{device_id}", device, methods=["DELETE"]),
            Route("/api/v1/sync", sync, methods=["POST"]),
        ],
        exception_handlers={
            Refused: refused, HTTPException: http_error, Exception: failure
        },
    )
