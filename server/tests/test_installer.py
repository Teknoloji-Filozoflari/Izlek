"""The setup script: which address opens how, and what it writes."""

import shutil
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "Sunucu-Kur.sh"


def run(folder, *arguments, answer=""):
    shutil.copy(SCRIPT, folder)
    return subprocess.run(
        ["sh", str(folder / SCRIPT.name), "--yalniz-ayar", *arguments],
        input=answer, capture_output=True, text=True, timeout=20,
    )


@pytest.mark.parametrize("host", [
    "192.168.1.20", "10.0.0.5", "172.16.0.1", "172.31.9.9", "100.101.102.103",
    "sunucu", "sunucu.local", "ev.ts.net",
])
def test_private_addresses_use_http(tmp_path, host):
    result = run(tmp_path, host)
    assert result.returncode == 0, result.stderr
    assert f"http://{host}:8095" in result.stdout
    settings = (tmp_path / ".env").read_text()
    assert "IZLEK_BIND=0.0.0.0" in settings and "DOMAIN" not in settings
    assert stat.S_IMODE((tmp_path / ".env").stat().st_mode) == 0o600


@pytest.mark.parametrize("host", ["izlek.ornek.com", "10.ornek.com", "IZLEK.Ornek.com"])
def test_domains_use_https(tmp_path, host):
    result = run(tmp_path, answer=f"{host}\n")
    assert result.returncode == 0, result.stderr
    assert f"https://{host.lower()}\n" in result.stdout
    settings = (tmp_path / ".env").read_text()
    # The application's own port must stay closed behind Caddy.
    assert "IZLEK_BIND" not in settings
    assert "COMPOSE_FILE=compose.yaml:compose.https.yaml" in settings


@pytest.mark.parametrize("host", [
    "8.8.8.8", "172.32.0.1", "100.128.0.1", "192.168.1.300", "192.168.1", "1921681",
    "http://ev", "ev:80", "a b", "..", "a..b", "--bilinmeyen",
])
def test_unsafe_or_broken_addresses_are_refused(tmp_path, host):
    assert run(tmp_path, host).returncode == 2
    assert not (tmp_path / ".env").exists()


def test_an_existing_installation_is_not_touched(tmp_path):
    assert run(tmp_path, "10.0.0.5").returncode == 0
    settings = (tmp_path / ".env").read_text()
    assert run(tmp_path, "10.0.0.6").returncode == 1
    assert (tmp_path / ".env").read_text() == settings


def test_every_password_is_different_and_printed(tmp_path):
    found = set()
    for name in "ab":
        (tmp_path / name).mkdir()
        output = run(tmp_path / name, "10.0.0.5").stdout
        password = output.split("Parola: ")[1].split("\n")[0]
        assert len(password) == 20
        assert f"IZLEK_PASSWORD={password}\n" in (tmp_path / name / ".env").read_text()
        found.add(password)
    assert len(found) == 2
