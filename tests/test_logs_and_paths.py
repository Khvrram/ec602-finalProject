"""The diagnostic log (#97) and the single data-directory decision (#98)."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
from typing import cast

from fake_google import CalendarServer, Fault
from google.auth.transport.requests import AuthorizedSession
import pytest

from syllabus_app import google_auth as auth
from syllabus_app import logs, paths, terminal
from syllabus_app.google import ApiError, GoogleApi

CANARY = "CANARY-secret-token-1234"


def log_text(path: Path | None) -> str:
    assert path is not None
    for handler in logs.LOGGER.handlers:
        handler.flush()
    return path.read_text(encoding="utf-8")


def test_log_lines_hold_only_class_status_reason_and_identifiers(tmp_path: Path) -> None:
    path = logs.configure_logging(tmp_path)
    assert path == tmp_path / "app.log"
    error = ApiError(403, "accessNotConfigured")
    error.args = (CANARY,)  # the exception message must never be copied into the log
    logs.record(
        "google_call_failed", error, method="GET", item=CANARY + " with spaces", note=CANARY, **{"title": CANARY}
    )
    text = log_text(path)
    assert "google_call_failed error=ApiError http=403 reason=accessNotConfigured method=GET item=?" in text
    assert CANARY not in text and "note=" not in text and "title=" not in text


def test_log_rotates_and_never_stops_the_app(tmp_path: Path) -> None:
    logs.configure_logging(tmp_path)
    handlers = [h for h in logs.LOGGER.handlers if isinstance(h, RotatingFileHandler)]
    assert len(handlers) == 1 and handlers[0].maxBytes > 0 and handlers[0].backupCount >= 1
    logs.configure_logging(tmp_path)  # configuring again replaces the handler instead of duplicating lines
    assert len([h for h in logs.LOGGER.handlers if isinstance(h, RotatingFileHandler)]) == 1
    blocker = tmp_path / "file"
    blocker.write_text("not a folder")
    assert logs.configure_logging(blocker / "inside") is None  # unusable location: no log, no crash


def test_failed_google_call_logs_status_and_reason_but_never_body_or_description(tmp_path: Path) -> None:
    path = logs.configure_logging(tmp_path)
    server = CalendarServer()
    server.faults.append(Fault("POST", status=403, reason="accessNotConfigured", times=9))
    api = GoogleApi(cast(AuthorizedSession, server), sleep=lambda _: None)
    with pytest.raises(ApiError):
        api.call("POST", "/calendars/c/events", body={"description": CANARY, "id": "abcde"})
    text = log_text(path)
    assert "google_call_failed error=ApiError http=403 reason=accessNotConfigured method=POST" in text
    assert CANARY not in text and "SECRET-MESSAGE-CANARY" not in text


def test_failed_sign_in_is_logged_without_response_text(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = logs.configure_logging(tmp_path)
    client_file = tmp_path / "desktop.json"
    client_file.write_text(
        '{"installed": {"client_id": "synthetic.apps.googleusercontent.com", "project_id": "p", '
        f'"client_secret": "{CANARY}", "auth_uri": "{auth.AUTH_URI}", "token_uri": "{auth.TOKEN_URI}", '
        '"redirect_uris": ["http://localhost"]}}',
        encoding="utf-8",
    )

    class Flow:
        def run_local_server(self, **kwargs):
            error = auth.OAuth2Error(description=CANARY)
            error.error = "access_denied"
            raise error

    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", lambda *a, **k: Flow())
    with pytest.raises(auth.AuthError):
        auth.authorize(auth.load_client(client_file), cast(auth.KeyringBackend, object()), write=lambda _: None)
    text = log_text(path)
    assert "sign_in_failed error=AuthError reason=access_denied" in text
    assert CANARY not in text


def test_quiet_libraries_restores_levels_instead_of_silencing_globally() -> None:
    lib = logging.getLogger("oauthlib")
    lib.setLevel(logging.DEBUG)
    with logs.quiet_libraries():
        assert lib.level == logging.CRITICAL
    assert lib.level == logging.DEBUG
    lib.setLevel(logging.NOTSET)


def test_authorize_leaves_library_log_levels_alone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lib = logging.getLogger("urllib3")
    before = lib.level

    class Flow:
        def run_local_server(self, **kwargs):
            assert lib.level == logging.CRITICAL  # quiet only while the browser callback is handled
            raise auth.WSGITimeoutError()

    monkeypatch.setattr(auth.InstalledAppFlow, "from_client_config", lambda *a, **k: Flow())
    client = auth.DesktopClient("synthetic.apps.googleusercontent.com", "p", "s")
    with pytest.raises(auth.SignInTimedOut):
        auth.authorize(client, cast(auth.KeyringBackend, object()), write=lambda _: None)
    assert lib.level == before


# --- one data directory (#98) -------------------------------------------------------------------------


def test_terminal_and_auth_share_one_data_directory_implementation() -> None:
    assert terminal.data_directory is paths.data_directory and auth.data_directory is paths.data_directory


def test_unset_localappdata_gives_one_actionable_error_everywhere(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    with pytest.raises(paths.DataDirectoryError, match="--data-dir"):
        paths.data_directory()
    with pytest.raises(paths.DataDirectoryError, match="--data-dir"):
        auth.default_client_path()
    monkeypatch.setattr(sys, "argv", ["syllabus-calendar", "--plain"])
    assert terminal.main() == 1
    assert "LOCALAPPDATA" in capsys.readouterr().err


def test_data_dir_option_moves_workspace_log_and_default_credentials_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Path] = {}

    def fake_session(directory: Path, **kwargs) -> int:
        seen["workspace"], seen["client"] = directory, auth.default_client_path()
        logs.record("session_started")
        return 0

    monkeypatch.setattr(terminal, "run_session", fake_session)
    monkeypatch.setattr(sys, "argv", ["syllabus-calendar", "--plain", "--data-dir", str(tmp_path / "custom")])
    assert terminal.main() == 0
    platform_name = "windows" if sys.platform == "win32" else "macos"
    assert seen["workspace"] == tmp_path / "custom"
    assert seen["client"] == tmp_path / "custom" / "credentials" / f"google-desktop-{platform_name}.json"
    assert "session_started" in log_text(tmp_path / "custom" / "app.log")
