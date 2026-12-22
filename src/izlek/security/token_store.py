"""TMDb token storage with a system keyring and restricted file fallback."""

import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from izlek.core.paths import app_paths

SERVICE = "izlek.tmdb"
ACCOUNT = "read_access_token"


class KeyringBackend(Protocol):
    def get_password(self, service: str, username: str) -> str | None: ...

    def set_password(self, service: str, username: str, password: str) -> None: ...

    def delete_password(self, service: str, username: str) -> None: ...


@dataclass(frozen=True)
class StoredToken:
    value: str
    location: str  # "keyring" or "file"


def _system_keyring() -> KeyringBackend | None:
    try:
        import keyring

        if keyring.get_keyring().priority < 1:
            return None
        return keyring
    except Exception:
        return None


class TokenStore:
    """Keep tokens out of the repository, SQLite database, and QSettings."""

    service = SERVICE
    account = ACCOUNT
    filename = "tmdb-token"

    def __init__(
        self,
        fallback_path: Path | None = None,
        keyring_backend: KeyringBackend | None = None,
    ) -> None:
        self.path = fallback_path or app_paths().config / self.filename
        self.keyring = (
            keyring_backend if keyring_backend is not None else _system_keyring()
        )

    def load(self) -> StoredToken | None:
        if self.path.is_file():
            # Windows protects profile files through ACLs, not POSIX mode bits.
            if sys.platform != "win32" and self.path.stat().st_mode & 0o077:
                raise PermissionError(f"{self.filename} dosyası izinleri güvenli değil")
            token = self.path.read_text(encoding="utf-8").strip()
            if not token:
                return None
            if self.keyring is None:
                return StoredToken(token, "file")
            try:
                self.keyring.set_password(self.service, self.account, token)
            except Exception:
                return StoredToken(token, "file")
            self.path.unlink()
            return StoredToken(token, "keyring")

        if self.keyring is not None:
            try:
                token = self.keyring.get_password(self.service, self.account)
            except Exception:
                token = None
            if token:
                return StoredToken(token, "keyring")
        return None

    def save(self, token: str) -> str:
        """Store a validated token; return the backend actually used."""
        if not token or any(character.isspace() for character in token):
            raise ValueError("Boş veya boşluk içeren token kaydedilemez")
        if self.keyring is not None:
            try:
                self.keyring.set_password(self.service, self.account, token)
            except Exception:
                pass
            else:
                self.path.unlink(missing_ok=True)
                return "keyring"

        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=f".{self.filename}-", dir=self.path.parent
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(token)
            os.chmod(temp_name, 0o600)
            os.replace(temp_name, self.path)
        finally:
            if os.path.exists(temp_name):
                os.unlink(temp_name)
        return "file"


class ServerKeyStore(TokenStore):
    """The user's own server: its address and this device's key as one value."""

    service = "izlek.server"
    account = "device_key"
    filename = "server-key"

    def forget(self) -> None:
        self.path.unlink(missing_ok=True)
        if self.keyring is not None:
            try:
                self.keyring.delete_password(self.service, self.account)
            except Exception:
                # Nothing was stored, or the keyring is locked: overwrite it.
                try:
                    if self.keyring.get_password(self.service, self.account):
                        self.keyring.set_password(self.service, self.account, "")
                except Exception:
                    pass
