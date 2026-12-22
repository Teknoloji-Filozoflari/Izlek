"""The desktop's HTTP client: addresses, errors and splitting."""

import json

import httpx
import pytest

from izlek.sync.http import HttpTransport, ServerError, connect, parse_address
from izlek.sync.protocol import Change, RemoteRecord, SyncRequest

INFO = {"app": "izlek-server", "version": "1", "protocol": 1}
EMPTY = {"library_id": "a", "cursor": 0, "accepted": {}, "records": [], "more": False}


@pytest.mark.parametrize("text, expected", [
    ("192.168.1.20", "http://192.168.1.20:8095"),
    (" HTTP://192.168.1.20:9000/ ", "http://192.168.1.20:9000"),
    ("http://sunucu", "http://sunucu"),
    ("sunucu.local", "http://sunucu.local:8095"),
    ("100.101.102.103", "http://100.101.102.103:8095"),
    ("[fd00::1]", "http://[fd00::1]:8095"),
    ("izlek.ornek.com", "https://izlek.ornek.com"),
    ("https://izlek.ornek.com:443", "https://izlek.ornek.com"),
    ("https://izlek.ornek.com:8443", "https://izlek.ornek.com:8443"),
    ("10.ornek.com", "https://10.ornek.com"),
    ("8.8.8.8", "https://8.8.8.8"),
])
def test_addresses(text, expected):
    assert parse_address(text) == expected


@pytest.mark.parametrize("text", [
    "", "a b", "ftp://ev", "http://izlek.ornek.com", "http://8.8.8.8", "ev:99999",
    "192.168.1.300", "a..b", "https://kisi@ornek.com", "https://ornek.com/yol",
])
def test_refused_addresses(text):
    with pytest.raises(ServerError) as caught:
        parse_address(text)
    assert caught.value.code == "address"


def answering(*answers):
    """Serve (status, body) pairs in order and remember the requests."""
    seen = []
    queue = list(answers)

    def handle(request):
        seen.append(request)
        status, body = queue.pop(0)
        return httpx.Response(status, json=body)

    return httpx.MockTransport(handle), seen


def test_connecting_returns_the_device_key():
    transport, seen = answering((200, INFO), (201, {"token": "anahtar"}))
    key = connect("sunucu", "parola", "Dizüstü", transport=transport)
    assert key == "anahtar"
    assert json.loads(seen[1].content) == {
        "protocol": 1, "password": "parola", "name": "Dizüstü"
    }


@pytest.mark.parametrize("answers, code", [
    ([(404, {})], "not_izlek"),
    ([(200, {"app": "başka"})], "not_izlek"),
    ([(302, {})], "not_izlek"),
    ([(200, {**INFO, "protocol": 2})], "outdated_app"),
    ([(200, {**INFO, "protocol": 0})], "outdated_server"),
    ([(200, INFO), (401, {"code": "password", "error": "Yanlış"})], "password"),
    ([(200, INFO), (429, {"code": "too_many", "error": "Bekle"})], "too_many"),
])
def test_connection_problems_are_told_apart(answers, code):
    transport, _ = answering(*answers)
    with pytest.raises(ServerError) as caught:
        connect("sunucu", "parola", "x", transport=transport)
    assert caught.value.code == code


def test_an_unreachable_server():
    def refuse(request):
        raise httpx.ConnectError("yok")

    with pytest.raises(ServerError) as caught:
        connect("sunucu", "parola", "x", transport=httpx.MockTransport(refuse))
    assert caught.value.code == "unreachable"
    assert "parola" not in str(caught.value)


def test_records_come_back_as_the_engine_expects():
    record = {"key": "title:movie:1", "value": None, "version": 4}
    transport, seen = answering((200, {**EMPTY, "cursor": 4, "records": [record]}))
    client = HttpTransport("sunucu", "anahtar", transport=transport)
    response = client.exchange(SyncRequest("a", 3))
    assert response.records == (RemoteRecord("title:movie:1", None, 4),)
    assert response.cursor == 4
    assert seen[0].headers["Authorization"] == "Bearer anahtar"


def test_large_changes_are_split_and_joined():
    changes = tuple(
        Change(f"list:{n}", {"note": "ş" * 900_000}, 0) for n in range(3)
    )
    transport, seen = answering(
        (200, {**EMPTY, "accepted": {"list:0": 1, "list:1": 2}}),
        (200, {**EMPTY, "accepted": {"list:2": 3}}),
    )
    client = HttpTransport("sunucu", "anahtar", transport=transport)
    response = client.exchange(SyncRequest("a", 0, changes))
    assert response.accepted == {"list:0": 1, "list:1": 2, "list:2": 3}
    assert all(len(request.content) < 5 * 1024 * 1024 for request in seen)


@pytest.mark.parametrize("status, body, code", [
    (401, {"code": "signed_out", "error": "x"}, "signed_out"),
    (500, {"code": "server"}, "server"),
    (200, {"library_id": "a"}, "server"),
    (200, [], "server"),
])
def test_failed_exchanges(status, body, code):
    transport, _ = answering((status, body))
    with pytest.raises(ServerError) as caught:
        HttpTransport("sunucu", "x", transport=transport).exchange(SyncRequest("a", 0))
    assert caught.value.code == code
