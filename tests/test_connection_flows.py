"""Connections menu behaviour around sign-in timeouts and Disconnect (#92), driven through the real menu."""

from pathlib import Path
from typing import cast

import pytest
from keyring.backend import KeyringBackend

import syllabus_app.terminal as module
from syllabus_app import google_auth as auth
from syllabus_app.domain import Course
from syllabus_app.google import GoogleConnection
from syllabus_app.store import Store
from syllabus_app.sync import Target
from syllabus_app.terminal import Terminal


class MemoryKeyring:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, name: str) -> str | None:
        return self.items.get((service, name))

    def set_password(self, service: str, name: str, password: str) -> None:
        self.items[service, name] = password

    def delete_password(self, service: str, name: str) -> None:
        del self.items[service, name]


@pytest.fixture
def store(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    store.add_course(Course.create("DEMO", "Fall", 2026, "America/New_York"))
    yield store
    store.close()


def menu(store, answers: list[str], prompts: list[str] | None = None):
    queue = iter(answers)
    output: list[str] = []

    def read(prompt: str) -> str:
        output.append(prompt)
        if prompts is not None:
            prompts.append(prompt)
        return next(queue)

    return Terminal(store, None, read=read, write=output.append), output, queue


def test_timed_out_sign_in_offers_try_again_and_enter_accepts(store, monkeypatch, tmp_path: Path) -> None:
    target = Target("google", "me", "me@example.invalid", "Primary", True, "UTC")
    attempts: list[bool] = []

    class Provider:
        def calendars(self):
            return [target]

        def resolve(self, calendar_id):
            return target

    class Connection:
        account = "acct"

        def __init__(self, path):
            self.client_path = path

        def close(self):
            pass

        def open(self, login=False, *, write=print):
            attempts.append(login)
            if len(attempts) == 1:
                raise auth.SignInTimedOut("Google sign-in timed out. Run login again when ready.")
            return Provider()

    monkeypatch.setattr(module, "GoogleConnection", Connection)
    client = tmp_path / "client.json"
    client.write_text("{}", encoding="utf-8")
    # 1) Connections > "Sign in or reconnect"; 2) credentials path; 3) Enter at "Try again"; 4) calendar; 5) confirm.
    terminal, output, remaining = menu(store, ["2", str(client), "", "1", "yes"])
    terminal.connections()
    assert attempts == [True, True] and next(remaining, None) is None
    assert any("timed out" in line.lower() and "Try again" in line for line in output)
    assert store.setting("google_account") == "acct" and store.setting("target")["calendar_id"] == "me@example.invalid"


def test_declining_the_retry_returns_without_saving_a_connection(store, monkeypatch, tmp_path: Path) -> None:
    class Connection:
        account = "acct"
        closed = False

        def __init__(self, path):
            self.client_path = path

        def close(self):
            Connection.closed = True

        def open(self, login=False, *, write=print):
            raise auth.SignInTimedOut("Google sign-in timed out. Run login again when ready.")

    monkeypatch.setattr(module, "GoogleConnection", Connection)
    client = tmp_path / "client.json"
    client.write_text("{}", encoding="utf-8")
    terminal, output, _ = menu(store, ["2", str(client), "no"])
    with pytest.raises(auth.SignInTimedOut):
        terminal.connections()
    assert Connection.closed and store.setting("google_client") is None and store.setting("target") is None


def fake_connection_class(keyring: MemoryKeyring):
    class Connection(GoogleConnection):
        def __init__(self, path):
            super().__init__(path, cast(KeyringBackend, keyring))
    return Connection


def test_disconnect_after_restart_without_the_json_removes_the_token_and_says_so(store, monkeypatch, tmp_path: Path) -> None:
    keyring = MemoryKeyring()
    keyring.set_password(auth.SERVICE, "saved-account", "synthetic-refresh")
    store.set_setting("google_client", str(tmp_path / "moved-away.json"))
    store.set_setting("google_account", "saved-account")
    monkeypatch.setattr(module, "GoogleConnection", fake_connection_class(keyring))
    terminal, output, _ = menu(store, ["3", "yes"])
    terminal.connections()
    assert keyring.items == {} and store.setting("google_client") is None and store.setting("google_account") is None
    assert any(line.startswith("Disconnected. The saved Google login was removed") for line in output)


def test_disconnect_with_no_record_reports_what_may_still_be_stored(store, monkeypatch, tmp_path: Path) -> None:
    keyring = MemoryKeyring()
    keyring.set_password(auth.SERVICE, "unknown-account", "synthetic-refresh")
    monkeypatch.setattr(module, "GoogleConnection", fake_connection_class(keyring))
    monkeypatch.setattr(module, "default_client_path", lambda: tmp_path / "absent.json")
    terminal, output, _ = menu(store, ["3", "yes"])
    terminal.connections()
    text = "\n".join(output)
    assert "Nothing was removed" in text and "SyllabusCalendar.GoogleProof" in text and "Disconnected." not in text
    assert len(keyring.items) == 1


def test_quitting_the_interface_cancels_a_sign_in_that_is_waiting_for_the_browser(tmp_path: Path, monkeypatch) -> None:
    import asyncio
    from contextlib import closing as closing_store
    import syllabus_app.tui as tui

    with closing_store(Store(tmp_path / "work.sqlite3")) as setup:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        setup.add_course(course)
        setup.set_setting("course", course.id)
    cancelled: list[bool] = []
    monkeypatch.setattr(tui, "cancel_authorization", lambda: cancelled.append(True) or True)

    async def journey() -> None:
        app = tui.CalendarApp(tmp_path, simulate=True)
        async with app.run_test(size=(100, 38)) as pilot:
            for _ in range(150):
                await pilot.pause(0.01)
                if app.active_request:
                    break
            await pilot.press("ctrl+q")
            for _ in range(100):
                if app.session_finished.is_set():
                    break
                await pilot.pause(0.01)
            assert app.session_finished.is_set() and app.failure is None

    asyncio.run(journey())
    assert cancelled == [True]
