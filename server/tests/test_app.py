"""Signing in, limits and answers over HTTP."""

import logging

import pytest
from starlette.testclient import TestClient

from izlek_server.app import MAX_BODY_BYTES, create_app
from izlek_server.store import DATABASE_NAME, Store

PASSWORD = "gizli-parola"


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def store(tmp_path):
    made = Store(tmp_path / DATABASE_NAME)
    yield made
    made.close()


@pytest.fixture
def client(store, clock):
    app = create_app(store, PASSWORD, trust_proxy=True, clock=clock)
    with TestClient(app, raise_server_exceptions=False) as made:
        yield made


def sign_in(client, password=PASSWORD, address="1.1.1.1", **body):
    return client.post(
        "/api/v1/devices",
        json={"protocol": 1, "password": password, "name": "Telefon", **body},
        headers={"X-Forwarded-For": address},
    )


def bearer(client, **options):
    return {"Authorization": f"Bearer {sign_in(client, **options).json()['token']}"}


def sync(client, headers, **body):
    return client.post(
        "/api/v1/sync",
        json={
            "protocol": 1, "library_id": None, "cursor": 0, "changes": [], **body
        },
        headers=headers,
    )


def test_health_and_info_need_no_sign_in(client):
    assert client.get("/api/health").json() == {"ok": True}
    info = client.get("/api/v1/info").json()
    assert (info["app"], info["protocol"]) == ("izlek-server", 1)


def test_a_device_stores_and_reads(client):
    headers = bearer(client)
    library = sync(client, headers).json()["library_id"]
    change = {"key": "title:movie:1", "value": {"note": "ş"}, "base_version": 0}
    answer = sync(client, headers, library_id=library, changes=[change])
    assert answer.json()["accepted"] == {"title:movie:1": 1}
    other = sync(client, bearer(client), library_id=library).json()
    assert other["records"] == [
        {"key": "title:movie:1", "value": {"note": "ş"}, "version": 1}
    ]


@pytest.mark.parametrize("header", [
    {}, {"Authorization": "Bearer yanlış".encode()}, {"Authorization": PASSWORD},
    {"Authorization": f"Bearer {PASSWORD}"},
])
def test_everything_else_needs_a_device_key(client, header):
    for answer in (
        sync(client, header),
        client.get("/api/v1/devices", headers=header),
        client.delete("/api/v1/devices/x", headers=header),
    ):
        assert (answer.status_code, answer.json()["code"]) == (401, "signed_out")


def test_a_removed_device_is_signed_out(client):
    first, second = bearer(client), bearer(client)
    rows = client.get("/api/v1/devices", headers=first).json()["devices"]
    [mine] = [row for row in rows if row["current"]]
    [other] = [row for row in rows if not row["current"]]
    assert "token_hash" not in mine
    path = f"/api/v1/devices/{other['id']}"
    assert client.delete(path, headers=first).status_code == 204
    assert client.delete(path, headers=first).status_code == 404
    assert sync(client, second).status_code == 401
    assert sync(client, first).status_code == 200


def test_wrong_passwords_are_limited_per_address(client, clock):
    for _ in range(8):
        assert sign_in(client, "yanlış").json()["code"] == "password"
    blocked = sign_in(client)
    assert (blocked.status_code, blocked.json()["code"]) == (429, "too_many")
    assert 0 < int(blocked.headers["Retry-After"]) <= 601
    # What the client itself writes in the header does not count.
    assert sign_in(client, address="9.9.9.9, 1.1.1.1").status_code == 429
    assert sign_in(client, address="2.2.2.2").status_code == 201
    clock.now += 601
    assert sign_in(client).status_code == 201


def test_wrong_passwords_are_limited_in_total(client):
    for number in range(40):
        sign_in(client, "yanlış", address=f"3.3.3.{number}")
    assert sign_in(client, address="4.4.4.4").status_code == 429


def test_requests_the_server_refuses(client):
    headers = bearer(client)
    old = sync(client, headers, protocol=2)
    assert (old.status_code, old.json()["code"]) == (409, "protocol")
    assert old.headers["X-Izlek-Protocol"] == "1"
    json_type = {**headers, "Content-Type": "application/json"}
    for body, kind, status in (
        (b"{", "application/json", 400),
        (b"[]", "application/json", 400),
        (b"[" * 100_000, "application/json", 400),
        (b'{"protocol": 1, "changes": [], "cursor": NaN}', "application/json", 400),
        (b'{"protocol": 1}', "text/plain", 415),
        (b" " * (MAX_BODY_BYTES + 1), "application/json", 413),
    ):
        answer = client.post(
            "/api/v1/sync", content=body, headers={**json_type, "Content-Type": kind}
        )
        assert answer.status_code == status, body[:30]
    bad = {"key": "mood:1", "value": {}, "base_version": 0}
    assert sync(client, headers, changes=[bad]).json()["code"] == "invalid"
    assert client.get("/").status_code == 404
    assert client.get("/api/v1/sync").status_code == 405


def test_device_names_are_cleaned(client):
    headers = bearer(client, name="  Ada'nın\n\u0000telefonu " + "x" * 200)
    [row] = client.get("/api/v1/devices", headers=headers).json()["devices"]
    assert row["name"].startswith("Ada'nın telefonu x") and len(row["name"]) == 80
    assert sign_in(client, name=5).status_code == 400


def test_nothing_personal_is_logged(client, caplog):
    caplog.set_level(logging.DEBUG)
    headers = bearer(client)
    sign_in(client, "yanlış-parola")
    library = sync(client, headers).json()["library_id"]
    change = {"key": "title:movie:1", "value": {"note": "sır"}, "base_version": 0}
    sync(client, headers, library_id=library, changes=[change])
    text = caplog.text
    for secret in (PASSWORD, "yanlış-parola", "sır", headers["Authorization"][7:]):
        assert secret not in text


@pytest.mark.parametrize("password", ["", "kısa", "x" * 257])
def test_no_server_without_a_usable_password(store, password):
    with pytest.raises(ValueError):
        create_app(store, password)
