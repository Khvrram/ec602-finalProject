"""Check auth boundaries without a browser, account, or native secret store."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from keyring.backend import KeyringBackend

from syllabus_app import google_auth as auth
from syllabus_app.google_auth import forget
from keyring.errors import KeyringError


@pytest.fixture
def client_file(tmp_path: Path) -> Path:
    path = tmp_path / "desktop.json"
    path.write_text(json.dumps({"installed": {
        "client_id": "synthetic.apps.googleusercontent.com", "project_id": "test-project",
        "client_secret": "synthetic-client-secret", "auth_uri": auth.AUTH_URI,
        "token_uri": auth.TOKEN_URI, "redirect_uris": ["http://localhost"],
    }}), encoding="utf-8")
    return path


class MemoryKeyring:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, name: str) -> str | None:
        return self.items.get((service, name))

    def set_password(self, service: str, name: str, password: str) -> None:
        self.items[service, name] = password

    def delete_password(self, service: str, name: str) -> None:
        del self.items[service, name]


@pytest.mark.parametrize("field,value", [
    ("token_uri", "https://example.invalid/steal"),
    ("auth_uri", "https://example.invalid/login"),
    ("redirect_uris", ["http://example.invalid"]),
    ("client_secret", ""), ("client_id", "not-a-google-client"),
])
def test_rejects_bad_client_without_echoing_values(client_file: Path, field: str, value: Any) -> None:
    data = json.loads(client_file.read_text())
    data["installed"][field] = value
    client_file.write_text(json.dumps(data))
    with pytest.raises(auth.AuthError) as caught:
        auth.load_client(client_file)
    assert "synthetic-client-secret" not in str(caught.value)
    assert "example.invalid" not in str(caught.value)


def test_requires_a_desktop_client(client_file: Path) -> None:
    data = json.loads(client_file.read_text())
    client_file.write_text(json.dumps({"web": data["installed"]}))
    with pytest.raises(auth.AuthError):
        auth.load_client(client_file)


@pytest.mark.parametrize("granted", [auth.SCOPES, auth.SCOPES[:1]])
def test_pkce_loopback_scope_check_and_refresh_only_storage(
    client_file: Path, monkeypatch: pytest.MonkeyPatch, granted: tuple[str, ...],
) -> None:
    calls: dict[str, Any] = {}
    backend = MemoryKeyring()
    notices: list[str] = []

    class FakeFlow:
        def run_local_server(self, **kwargs: Any) -> SimpleNamespace:
            calls.update(kwargs)
            return SimpleNamespace(granted_scopes=granted, refresh_token="synthetic-refresh", token="synthetic-access")

    def make_flow(config: Any, **kwargs: Any) -> FakeFlow:
        calls.update(kwargs)
        return FakeFlow()

    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", make_flow)
    client = auth.load_client(client_file)
    assert "synthetic-client-secret" not in repr(client)
    if len(granted) == 1:
        with pytest.raises(auth.AuthError, match="Both Calendar permissions"):
            auth.authorize(client, cast(KeyringBackend, backend), write=notices.append)
        assert backend.items == {}
    else:
        auth.authorize(client, cast(KeyringBackend, backend), write=notices.append)
        assert list(backend.items.values()) == ["synthetic-refresh"]
        credentials = auth.stored_credentials(client, cast(KeyringBackend, backend))
        assert credentials.token is None
        assert credentials.refresh_token == "synthetic-refresh"
    assert calls["autogenerate_code_verifier"] is True
    assert calls["host"] == "127.0.0.1" and calls["port"] == 0
    assert calls["authorization_prompt_message"] == ""
    assert len(notices) == 1 and "browser" in notices[0]
    assert "synthetic" not in notices[0]


def test_missing_folder_and_invalid_credentials_have_distinct_errors(tmp_path: Path) -> None:
    with pytest.raises(auth.AuthError, match="folder"):
        auth.load_client(tmp_path)
    with pytest.raises(auth.AuthError, match="not found"):
        auth.load_client(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("private-file-contents", encoding="utf-8")
    with pytest.raises(auth.AuthError, match="not a valid Google Desktop") as caught:
        auth.load_client(bad)
    assert "private-file-contents" not in str(caught.value)


def test_missing_authorization_is_actionable(client_file: Path) -> None:
    with pytest.raises(auth.AuthError, match="Connections"):
        auth.stored_credentials(auth.load_client(client_file), cast(KeyringBackend, MemoryKeyring()))


def test_disconnect_removes_only_this_client_token_and_is_repeatable(client_file: Path) -> None:
    backend = MemoryKeyring()
    client = auth.load_client(client_file)
    backend.set_password(auth.SERVICE, client.keyring_name, "synthetic-refresh")
    backend.set_password(auth.SERVICE, "another-client", "preserved")
    forget(client, cast(KeyringBackend, backend))
    forget(client, cast(KeyringBackend, backend))
    assert backend.items == {(auth.SERVICE, "another-client"): "preserved"}


def test_credential_store_failure_is_actionable_and_redacted(client_file: Path) -> None:
    class BrokenKeyring(MemoryKeyring):
        def delete_password(self, service: str, name: str) -> None:
            raise KeyringError("private-token")
    client = auth.load_client(client_file)
    backend = BrokenKeyring()
    backend.set_password(auth.SERVICE, client.keyring_name, "synthetic-refresh")
    with pytest.raises(auth.AuthError) as caught:
        forget(client, cast(KeyringBackend, backend))
    assert "private-token" not in str(caught.value)
    assert backend.get_password(auth.SERVICE, client.keyring_name) == "synthetic-refresh"


def test_supported_platform_locations(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(auth.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert auth.default_client_path() == tmp_path / "SyllabusCalendar/credentials/google-desktop-windows.json"
    monkeypatch.setattr(auth.sys, "platform", "darwin")
    assert auth.default_client_path().parts[-3:] == ("SyllabusCalendar", "credentials", "google-desktop-macos.json")
    monkeypatch.setattr(auth.sys, "platform", "linux")
    with pytest.raises(auth.AuthError, match="Windows and macOS"):
        auth.data_directory()


@pytest.mark.parametrize("failure", [auth.OAuth2Error(description="private-response"), auth.WSGITimeoutError()])
def test_denied_or_timed_out_login_saves_nothing(
    client_file: Path, monkeypatch: pytest.MonkeyPatch, failure: Exception,
) -> None:
    class FakeFlow:
        def run_local_server(self, **kwargs: Any) -> None:
            raise failure

    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", lambda *args, **kwargs: FakeFlow())
    backend = MemoryKeyring()
    with pytest.raises(auth.AuthError) as caught:
        auth.authorize(auth.load_client(client_file), cast(KeyringBackend, backend))
    assert backend.items == {}
    assert "private-response" not in str(caught.value)
