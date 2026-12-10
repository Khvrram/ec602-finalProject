"""Native credential-store selection, using fake backends so no real secret store is touched.

The real Windows Credential Manager / macOS Keychain round trip only runs when
SYLLABUS_REAL_KEYRING=1 (set by CI on the Windows and macOS runners) and uses a
throwaway service name that is deleted afterwards.
"""

import json
import os
from pathlib import Path
import sys
from types import ModuleType
from typing import cast
import uuid

from keyring.backend import KeyringBackend
import pytest

from syllabus_app import google_auth as auth
from syllabus_app.google import GoogleConnection


class MemoryBackend:
    """Stands in for a native backend; records that it was the one selected."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, name: str) -> str | None:
        return self.items.get((service, name))

    def set_password(self, service: str, name: str, password: str) -> None:
        self.items[service, name] = password

    def delete_password(self, service: str, name: str) -> None:
        del self.items[service, name]


def install_fake_backend_module(monkeypatch: pytest.MonkeyPatch, module_name: str, class_name: str) -> type:
    backend_class = type(class_name, (MemoryBackend,), {})
    module = ModuleType(module_name)
    setattr(module, class_name, backend_class)
    monkeypatch.setitem(sys.modules, module_name, module)
    return backend_class


@pytest.mark.parametrize(
    "platform_name,module_name,class_name",
    [
        ("win32", "keyring.backends.Windows", "WinVaultKeyring"),
        ("darwin", "keyring.backends.macOS", "Keyring"),
    ],
)
def test_native_keyring_selects_the_platform_backend(
    monkeypatch: pytest.MonkeyPatch, platform_name: str, module_name: str, class_name: str
) -> None:
    expected = install_fake_backend_module(monkeypatch, module_name, class_name)
    monkeypatch.setattr(sys, "platform", platform_name)
    assert type(auth.native_keyring()) is expected


def test_native_keyring_refuses_other_platforms_instead_of_using_a_plaintext_store(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(auth.AuthError, match="Windows or macOS"):
        auth.native_keyring()


@pytest.fixture
def client_file(tmp_path: Path) -> Path:
    path = tmp_path / "desktop.json"
    path.write_text(
        json.dumps(
            {
                "installed": {
                    "client_id": "synthetic.apps.googleusercontent.com",
                    "project_id": "test-project",
                    "client_secret": "synthetic-client-secret",
                    "auth_uri": auth.AUTH_URI,
                    "token_uri": auth.TOKEN_URI,
                    "redirect_uris": ["http://localhost"],
                }
            }
        ),
        encoding="utf-8",
    )
    return path


def test_connection_without_an_injected_backend_uses_the_native_selection(
    client_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The default path (no test backend) must read and remove the token through native_keyring()."""
    selected = MemoryBackend()
    monkeypatch.setattr(auth, "native_keyring", lambda: cast(KeyringBackend, selected))
    client = auth.load_client(client_file)
    selected.set_password(auth.SERVICE, client.keyring_name, "synthetic-refresh")
    connection = GoogleConnection(client_file)
    connection.open()
    try:
        assert connection.session is not None
    finally:
        connection.close()
    connection.disconnect()
    assert selected.items == {}
    with pytest.raises(auth.AuthError, match="No saved authorization"):
        connection.open()


def stored_credentials_or_none(client: auth.DesktopClient, backend: KeyringBackend):
    try:
        return auth.stored_credentials(client, backend)
    except auth.AuthError:
        return None


def round_trip(backend: KeyringBackend | MemoryBackend, client: auth.DesktopClient) -> None:
    store = cast(KeyringBackend, backend)
    assert stored_credentials_or_none(client, store) is None
    backend.set_password(auth.SERVICE, client.keyring_name, "synthetic-refresh")
    credentials = auth.stored_credentials(client, store)
    assert credentials.refresh_token == "synthetic-refresh"
    auth.forget(client, store)
    assert backend.get_password(auth.SERVICE, client.keyring_name) is None


def test_round_trip_logic_with_a_fake_backend(client_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "SERVICE", "SyllabusCalendar.Test." + uuid.uuid4().hex)
    round_trip(MemoryBackend(), auth.load_client(client_file))


@pytest.mark.skipif(
    os.environ.get("SYLLABUS_REAL_KEYRING") != "1",
    reason="Touches the real credential store; CI sets SYLLABUS_REAL_KEYRING=1.",
)
def test_real_native_credential_store_round_trip(client_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    service = "SyllabusCalendar.CiRoundTrip." + uuid.uuid4().hex
    monkeypatch.setattr(auth, "SERVICE", service)
    backend = auth.native_keyring()
    expected = "WinVaultKeyring" if sys.platform == "win32" else "Keyring"
    assert type(backend).__name__ == expected
    client = auth.load_client(client_file)
    try:
        round_trip(backend, client)
    finally:
        try:
            backend.delete_password(service, client.keyring_name)
        except Exception:
            pass  # Already removed by the round trip.
