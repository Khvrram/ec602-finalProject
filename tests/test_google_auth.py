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


class MemoryKeyring:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, name: str) -> str | None:
        return self.items.get((service, name))

    def set_password(self, service: str, name: str, password: str) -> None:
        self.items[service, name] = password

    def delete_password(self, service: str, name: str) -> None:
        del self.items[service, name]


@pytest.mark.parametrize(
    "field,value",
    [
        ("token_uri", "https://example.invalid/steal"),
        ("auth_uri", "https://example.invalid/login"),
        ("redirect_uris", ["http://example.invalid"]),
        ("client_secret", ""),
        ("client_id", "not-a-google-client"),
    ],
)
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
    client_file: Path,
    monkeypatch: pytest.MonkeyPatch,
    granted: tuple[str, ...],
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
    assert calls["open_browser"] is False  # the app opens the browser itself so it can show the address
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
    with pytest.raises(ValueError, match="Windows and macOS"):
        auth.data_directory()


@pytest.mark.parametrize("failure", [auth.OAuth2Error(description="private-response"), auth.WSGITimeoutError()])
def test_denied_or_timed_out_login_saves_nothing(
    client_file: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: Exception,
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


# --- sign-in address, timeout, cancel and disconnect (#92) ------------------------------------------------

URL = "https://accounts.google.com/o/oauth2/auth?client_id=synthetic&state=abc"


class AddressFlow:
    """Calls the library's prompt hook the way InstalledAppFlow does once its local server is listening."""

    def __init__(self, outcome: BaseException | None = None) -> None:
        self.outcome = outcome

    def run_local_server(self, **kwargs: Any) -> SimpleNamespace:
        assert kwargs["open_browser"] is False and kwargs["timeout_seconds"] <= 180
        print(kwargs["authorization_prompt_message"].format(url=URL), end="")
        if self.outcome:
            raise self.outcome
        return SimpleNamespace(granted_scopes=auth.SCOPES, refresh_token="synthetic-refresh")


@pytest.mark.parametrize("browser_opened", [False, True])
def test_the_sign_in_address_is_always_shown_even_when_the_browser_cannot_open(
    client_file: Path, monkeypatch: pytest.MonkeyPatch, browser_opened: bool
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(auth.webbrowser, "open", lambda url, **kw: opened.append(url) or browser_opened)
    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", lambda *a, **k: AddressFlow())
    notices: list[str] = []
    backend = MemoryKeyring()
    auth.authorize(auth.load_client(client_file), cast(KeyringBackend, backend), write=notices.append)
    assert opened == [URL] and any(URL in n for n in notices)
    assert any(("did not open" in n) == (not browser_opened) for n in notices if URL in n)
    assert list(backend.items.values()) == ["synthetic-refresh"]


def test_a_broken_browser_launcher_still_shows_the_address(client_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(url: str, **kwargs: Any) -> bool:
        raise auth.webbrowser.Error("no browser")

    monkeypatch.setattr(auth.webbrowser, "open", broken)
    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", lambda *a, **k: AddressFlow())
    notices: list[str] = []
    auth.authorize(auth.load_client(client_file), cast(KeyringBackend, MemoryKeyring()), write=notices.append)
    assert any(URL in n and "did not open" in n for n in notices)


def test_sign_in_timeout_is_short_typed_and_saves_nothing(client_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth.webbrowser, "open", lambda *a, **k: False)
    monkeypatch.setattr(
        auth.InstalledAppFlow, "from_client_config", lambda *a, **k: AddressFlow(auth.WSGITimeoutError())
    )
    backend = MemoryKeyring()
    with pytest.raises(auth.SignInTimedOut, match="timed out"):
        auth.authorize(auth.load_client(client_file), cast(KeyringBackend, backend), write=lambda _: None)
    assert backend.items == {} and 60 <= auth.SIGN_IN_SECONDS <= 180


def test_ctrl_c_during_sign_in_is_a_cancel_not_a_crash(client_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth.webbrowser, "open", lambda *a, **k: False)
    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", lambda *a, **k: AddressFlow(KeyboardInterrupt()))
    backend = MemoryKeyring()
    with pytest.raises(auth.SignInCancelled, match="cancelled"):
        auth.authorize(auth.load_client(client_file), cast(KeyringBackend, backend), write=lambda _: None)
    assert backend.items == {}


def test_a_waiting_sign_in_can_be_cancelled_from_another_thread(
    client_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real local server and real flow, no network: cancel_authorization() returns the wait at once."""
    import threading
    import time

    monkeypatch.setattr(auth.webbrowser, "open", lambda *a, **k: False)
    failures: list[BaseException] = []
    backend = MemoryKeyring()

    def sign_in() -> None:
        try:
            auth.authorize(
                auth.load_client(client_file), cast(KeyringBackend, backend), timeout=60, write=lambda _: None
            )
        except BaseException as error:
            failures.append(error)

    worker = threading.Thread(target=sign_in)
    worker.start()
    deadline = time.monotonic() + 10
    while not auth.cancel_authorization():  # registered before the (possibly slow) local server binds
        assert time.monotonic() < deadline, "sign-in never became cancellable"
        time.sleep(0.05)
    worker.join(60)  # binding can take many seconds on macOS (reverse DNS in HTTPServer.server_bind)
    assert not worker.is_alive() and len(failures) == 1 and isinstance(failures[0], auth.SignInCancelled)
    assert backend.items == {} and auth.cancel_authorization() is False


def test_disconnect_works_without_the_credentials_file_using_the_saved_account(tmp_path: Path) -> None:
    from syllabus_app.google import GoogleConnection

    backend = MemoryKeyring()
    backend.set_password(auth.SERVICE, "saved-account", "synthetic-refresh")
    backend.set_password(auth.SERVICE, "another-client", "preserved")
    connection = GoogleConnection(tmp_path / "moved-away.json", cast(KeyringBackend, backend))
    result = connection.disconnect("saved-account")
    assert result.removed and result.message.startswith("Disconnected")
    assert backend.items == {(auth.SERVICE, "another-client"): "preserved"}


def test_disconnect_never_claims_success_when_it_cannot_know_what_to_remove(tmp_path: Path) -> None:
    from syllabus_app.google import GoogleConnection

    backend = MemoryKeyring()
    backend.set_password(auth.SERVICE, "somebody", "synthetic-refresh")
    result = GoogleConnection(tmp_path / "missing.json", cast(KeyringBackend, backend)).disconnect(None)
    assert not result.removed and "Nothing was removed" in result.message
    assert not result.message.startswith("Disconnected") and len(backend.items) == 1


def test_disconnect_reports_when_nothing_was_stored_and_verifies_deletion(client_file: Path) -> None:
    from syllabus_app.google import GoogleConnection

    connection = GoogleConnection(client_file, cast(KeyringBackend, MemoryKeyring()))
    result = connection.disconnect()
    assert not result.removed and "No saved Google login" in result.message

    class Stubborn(MemoryKeyring):
        def delete_password(self, service: str, name: str) -> None:
            pass  # reports success but the token is still there

    stubborn = Stubborn()
    account = auth.load_client(client_file).keyring_name
    stubborn.set_password(auth.SERVICE, account, "synthetic-refresh")
    with pytest.raises(auth.AuthError, match="still holds"):
        GoogleConnection(client_file, cast(KeyringBackend, stubborn)).disconnect()


def test_a_cancel_during_slow_server_startup_still_ends_the_wait(
    client_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Quit before the local server is listening (slow bind on macOS): the wait must still end promptly."""
    import http.server
    import threading
    import time

    monkeypatch.setattr(auth.webbrowser, "open", lambda *a, **k: False)
    bound = threading.Event()
    original_bind = http.server.HTTPServer.server_bind

    def slow_bind(self) -> None:
        assert auth.cancel_authorization() is True  # cancel arrives while still binding
        original_bind(self)
        bound.set()

    monkeypatch.setattr(http.server.HTTPServer, "server_bind", slow_bind)
    failures: list[BaseException] = []

    def sign_in() -> None:
        try:
            auth.authorize(
                auth.load_client(client_file), cast(KeyringBackend, MemoryKeyring()), timeout=60, write=lambda _: None
            )
        except BaseException as error:
            failures.append(error)

    started = time.monotonic()
    worker = threading.Thread(target=sign_in)
    worker.start()
    worker.join(30)
    assert bound.is_set() and not worker.is_alive() and time.monotonic() - started < 30
    assert len(failures) == 1 and isinstance(failures[0], auth.SignInCancelled)
