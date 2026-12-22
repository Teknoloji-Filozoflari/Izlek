"""Reach the user's own server over HTTP.

Plain HTTP is accepted only for private addresses (home network, VPN), because
the password and the notes would otherwise be readable on the way.
"""

from __future__ import annotations

import ipaddress
import json
import re
from typing import Any

import httpx

from izlek.sync.protocol import Change, RemoteRecord, SyncRequest, SyncResponse

PROTOCOL = 1
DEFAULT_PORT = 8095
# The server accepts 5 MB; the rest leaves room for the envelope.
MAX_PART_BYTES = 4 * 1024 * 1024

_ADDRESS = re.compile(
    r"(?:(https?)://)?(\[[0-9a-f:.]+\]|[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?)"
    r"(?::(\d{1,5}))?/?"
)
_PRIVATE_SUFFIXES = (".local", ".lan", ".internal", ".home.arpa", ".ts.net")
_PRIVATE_NETWORKS = [
    ipaddress.ip_network(item)
    for item in (
        "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
        "169.254.0.0/16", "100.64.0.0/10", "::1/128", "fc00::/7", "fe80::/10",
    )
]


class ServerError(RuntimeError):
    """A readable problem; ``code`` tells the interface what to offer.

    Codes: address, unreachable, not_izlek, outdated_app, outdated_server,
    password, too_many, signed_out, server.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _is_private(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return "." not in host or host.endswith(_PRIVATE_SUFFIXES)
    return any(address in network for network in _PRIVATE_NETWORKS)


def parse_address(text: str) -> str:
    """Return the origin, such as ``https://izlek.ornek.com``."""
    match = _ADDRESS.fullmatch(text.strip().lower())
    port = int(match[3]) if match and match[3] else 0
    valid = match is not None and port <= 65535 and ".." not in match[2]
    if valid and re.fullmatch(r"\[.*\]|[\d.]+", match[2]):
        try:
            ipaddress.ip_address(match[2].strip("[]"))
        except ValueError:
            valid = False
    if not valid:
        raise ServerError(
            "address",
            "Adres anlaşılamadı. Örnek: 192.168.1.20 ya da https://izlek.ornek.com",
        )
    scheme, host = match[1], match[2]
    private = _is_private(host)
    if scheme == "http" and not private:
        raise ServerError(
            "address",
            "İnternetteki bir sunucuya şifresiz (http) bağlanılmaz; "
            "https:// ile başlayan adresi kullan.",
        )
    protocol = scheme or ("http" if private else "https")
    # Typed without a scheme, a home address means the port the server uses.
    port = port or (DEFAULT_PORT if not scheme and private else 0)
    usual = 443 if protocol == "https" else 80
    return f"{protocol}://{host}" + (f":{port}" if port and port != usual else "")


class _Client:
    def __init__(
        self,
        address: str,
        token: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.address = parse_address(address)
        host = httpx.URL(self.address).host
        self._http = httpx.Client(
            base_url=self.address,
            headers={"Authorization": f"Bearer {token}"} if token else {},
            timeout=httpx.Timeout(30, connect=10),
            transport=transport,
            # A system proxy cannot reach a server inside the home network.
            trust_env=not _is_private(host),
        )

    def close(self) -> None:
        self._http.close()

    def request(self, method: str, path: str, body: dict | None = None) -> Any:
        try:
            answer = self._http.request(
                method,
                path,
                json={"protocol": PROTOCOL, **body} if body is not None else None,
            )
        except (httpx.TransportError, httpx.DecodingError):
            raise ServerError(
                "unreachable",
                f"{self.address} adresine ulaşılamadı. Sunucunun açık olduğunu ve "
                "bu cihazın aynı ağda olduğunu kontrol et.",
            ) from None
        if answer.status_code == 204:
            return None
        try:
            value = answer.json()
        except ValueError:
            value = None
        if answer.is_success and isinstance(value, dict):
            return value
        code = value.get("code") if isinstance(value, dict) else None
        if code in ("password", "too_many", "signed_out"):
            raise ServerError(code, str(value.get("error")))
        if code == "protocol":
            raise self.outdated(answer.headers.get("x-izlek-protocol", ""))
        raise ServerError(
            "server", f"Sunucu isteği yerine getiremedi (HTTP {answer.status_code})."
        )

    @staticmethod
    def outdated(server_protocol: Any) -> ServerError:
        newer = str(server_protocol).isdigit() and int(server_protocol) > PROTOCOL
        return ServerError(
            "outdated_app" if newer else "outdated_server",
            "Sunucu daha yeni; İzlek'i güncelle."
            if newer
            else "Sunucunun sürümü eski; sunucuyu güncelle.",
        )


def connect(
    address: str,
    password: str,
    device_name: str,
    *,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """Check the server, sign this device in and return its key."""
    client = _Client(address, transport=transport)
    try:
        try:
            info = client.request("GET", "/api/v1/info")
        except ServerError as exc:
            if exc.code == "unreachable":
                raise
            info = {}
        if info.get("app") != "izlek-server":
            raise ServerError(
                "not_izlek", f"{client.address} adresinde İzlek sunucusu bulunamadı."
            )
        if info.get("protocol") != PROTOCOL:
            raise client.outdated(info.get("protocol"))
        answer = client.request(
            "POST", "/api/v1/devices", {"password": password, "name": device_name}
        )
        return answer["token"]
    finally:
        client.close()


class HttpTransport(_Client):
    """The engine's ``Transport`` plus the list of linked devices."""

    def exchange(self, request: SyncRequest) -> SyncResponse:
        accepted: dict[str, int] = {}
        for part in self._parts(request.changes):
            answer = self.request(
                "POST",
                "/api/v1/sync",
                {
                    "library_id": request.library_id,
                    "cursor": request.cursor,
                    "changes": part,
                },
            )
            try:
                accepted.update(answer["accepted"])
                response = SyncResponse(
                    library_id=answer["library_id"],
                    cursor=answer["cursor"],
                    accepted=accepted,
                    records=tuple(
                        RemoteRecord(item["key"], item["value"], item["version"])
                        for item in answer["records"]
                    ),
                    more=answer["more"],
                )
            except (KeyError, TypeError, ValueError):
                raise ServerError("server", "Sunucunun yanıtı okunamadı.") from None
            if response.library_id != request.library_id:
                break
        return response

    @staticmethod
    def _parts(changes: tuple[Change, ...]) -> list[list[dict]]:
        parts: list[list[dict]] = [[]]
        size = 0
        for change in changes:
            item = {
                "key": change.key,
                "value": change.value,
                "base_version": change.base_version,
            }
            length = len(json.dumps(item, ensure_ascii=False).encode())
            if parts[-1] and size + length > MAX_PART_BYTES:
                parts.append([])
                size = 0
            parts[-1].append(item)
            size += length
        return parts

    def devices(self) -> list[dict[str, Any]]:
        return self.request("GET", "/api/v1/devices")["devices"]

    def remove_device(self, device_id: str) -> None:
        self.request("DELETE", f"/api/v1/devices/{device_id}")
