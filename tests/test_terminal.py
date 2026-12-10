"""Drive the real menus with deterministic input; persistence/provider are real fakes."""

from pathlib import Path

import pytest

from plain import Pick, Script, run_plain
from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course, confirm, revise
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import select_target
from syllabus_app.terminal import Terminal


def run_menu(store: Store, answers: list, provider=None) -> str:
    return run_plain(store, answers, provider)


@pytest.fixture
def terminal_store(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    yield store, course
    store.close()


def test_create_without_file_and_reprompt_invalid_values(tmp_path: Path) -> None:
    store = Store(tmp_path / "work.sqlite3")
    try:
        transcript = run_menu(
            store,
            [
                "banana",
                Pick("Courses"),
                Pick("Create course"),
                "DEMO",
                "Fall",
                "not-a-year",
                "2026",
                "invalid/zone",
                "America/New_York",
                "yes",
                Pick("Quit"),
            ],
        )
        assert len(store.courses()) == 1 and not store.items()
        assert "Choose a number" in transcript and "whole number" in transcript
        assert "IANA time zone" in transcript and "no syllabus required" in transcript
    finally:
        store.close()


def test_complete_no_file_journey_across_restart(terminal_store, tmp_path: Path) -> None:
    store, course = terminal_store
    run_menu(
        store,
        [Pick("Import / Add work"), Pick("Add manually"), "Project outline", "assignment", "-", "yes", Pick("Quit")],
    )
    original = store.items()[0]
    restarted = Store(tmp_path / "work.sqlite3")
    provider = SimulatedProvider(tmp_path / "remote.sqlite3")
    try:
        transcript = run_menu(
            restarted,
            [
                Pick("Import / Add work"),
                Pick("Paste"),
                "Update: Project outline is due November 24, 2026 at 18:00.",
                ".",
                Pick("Review"),
                Pick("Import proposals"),
                Pick("Project outline"),
                Pick("Match to existing"),
                Pick("Project outline"),
                Pick("Accept proposed date"),
                "yes",
                Pick("Review"),
                Pick("Saved work"),
                Pick("Project outline"),
                Pick("Importance"),
                "yes",
                "team",
                "yes",
                "60",
                "yes",
                Pick("Review"),
                Pick("Saved work"),
                Pick("Project outline"),
                Pick("Confirm date"),
                "yes",
                Pick("Connections"),
                Pick("Select writable"),
                Pick("Simulated primary"),
                "yes",
                Pick("Sync"),
                "yes",
                Pick("Sync"),
                Pick("Quit"),
            ],
            provider,
        )
        final = restarted.item(original.id)
        assert final.day == "2026-11-24" and final.review_status == "confirmed"
        assert final.tags == ("team",) and final.done and final.important
        assert len(final.evidence) == 2 and len(restarted.items()) == 1
        assert "SIMULATION ONLY" in transcript and "CREATE" in transcript and "No approved changes" in transcript
        assert "Source: Pasted announcement" in transcript and "page 1" in transcript
        assert provider.db.execute("SELECT count(*) FROM events").fetchone()[0] == 1
    finally:
        provider.close()
        restarted.close()


def test_cancelled_edit_does_not_change_saved_work(terminal_store) -> None:
    store, course = terminal_store
    item = add_manual(store, course, "Original", "2026-12-09")
    transcript = run_menu(
        store,
        [
            Pick("Review"),
            Pick("Saved work"),
            Pick("Original"),
            Pick("Edit title"),
            "Changed",
            "/back",
            "/back",
            "/back",
            Pick("Quit"),
        ],
    )
    assert store.item(item.id) == item and "Cancelled" in transcript


def test_invalid_date_and_time_reprompt_before_saving(terminal_store) -> None:
    store, course = terminal_store
    transcript = run_menu(
        store,
        [
            Pick("Import / Add work"),
            Pick("Add manually"),
            "Report",
            "assignment",
            "2026-02-30",
            "2026-12-09",
            "25:00",
            "18:00",
            "17:00",
            "19:00",
            "yes",
            Pick("Quit"),
        ],
    )
    item = store.items()[0]
    assert (item.day, item.start, item.end) == ("2026-12-09", "18:00", "19:00")
    assert "End must be later" in transcript


def test_manual_correction_retains_original_evidence(terminal_store) -> None:
    store, course = terminal_store
    item = add_manual(store, course, "Original", "2026-12-09")
    run_menu(
        store,
        [
            Pick("Review"),
            Pick("Saved work"),
            Pick("Original"),
            Pick("Edit title"),
            "Changed",
            "assignment",
            "2026-12-10",
            "-",
            "yes",
            Pick("Quit"),
        ],
    )
    final = store.item(item.id)
    assert final.title == "Changed" and final.day == "2026-12-10"
    assert final.evidence[0] == item.evidence[0] and len(final.evidence) == 2
    assert store.source(final.evidence[1].source_id).name == "Manual correction"


def test_cancelled_sync_and_eof_do_not_write(terminal_store, tmp_path: Path) -> None:
    store, course = terminal_store
    item = add_manual(store, course, "Report", "2026-12-09")
    store.save_item(confirm(item, course), item.revision)
    provider = SimulatedProvider(tmp_path / "remote.sqlite3")
    try:
        target = select_target(store, provider, "primary")
        transcript = run_menu(store, [Pick("Sync"), "no", Pick("Quit")], provider)
        assert "CREATE" in transcript and store.mapping(item.id, target.key) is None

        def eof(prompt: str) -> str:
            raise EOFError

        Terminal(store, provider, read=eof, write=lambda text: None).run()
        assert provider.db.execute("SELECT count(*) FROM events").fetchone()[0] == 0
    finally:
        provider.close()


def test_plain_local_mode_has_no_fake_google_claim(terminal_store) -> None:
    store, course = terminal_store
    transcript = run_menu(
        store, [Pick("Connections"), Pick("Reminder setup help"), Pick("Sync"), "/back", Pick("Quit")]
    )
    assert "after the terminal exits" in transcript and "No Google events" not in transcript
    assert store.setting("target") is None


def test_google_connection_reconnect_selection_and_disconnect_preserve_mappings(terminal_store, monkeypatch, tmp_path):
    from syllabus_app.sync import Target
    import syllabus_app.terminal as module

    store, course = terminal_store
    item = add_manual(store, course, "Report", "2026-12-09")
    target = Target("google", "synthetic", "canonical-primary", "Primary", True, "UTC")
    store.save_mapping(item.id, target.key, {"outcome": "sent", "remote_id": "keep"}, None)
    calls = []

    class Provider:
        def calendars(self):
            return [target]

        def resolve(self, calendar_id):
            return target

    class Connection:
        def __init__(self, path):
            self.client_path = path

        def close(self):
            calls.append("close")

        def open(self, login=False, *, write=print):
            calls.append(("open", login))
            return Provider()

        account = "synthetic-account"

        def disconnect(self, saved_account=None):
            calls.append("disconnect")
            from syllabus_app.google import DisconnectResult

            return DisconnectResult(True, "Disconnected. Previously sent events and reminders remain in Google.")

    monkeypatch.setattr(module, "GoogleConnection", Connection)
    client = tmp_path / "synthetic.json"
    client.write_text("{}", encoding="utf-8")
    transcript = run_menu(
        store,
        [
            Pick("Connections"),
            Pick("Use saved login"),
            str(client),
            Pick("Primary"),
            "yes",
            Pick("Connections"),
            Pick("Sign in"),
            "",
            Pick("Primary"),
            "yes",
            Pick("Connections"),
            Pick("Disconnect"),
            "yes",
            Pick("Quit"),
        ],
    )
    assert ("open", False) in calls and ("open", True) in calls and "disconnect" in calls
    assert store.setting("google_client") is None and store.setting("target") is None
    assert store.mapping(item.id, target.key)["remote_id"] == "keep"
    assert "Previously sent events and reminders remain" in transcript


def test_ics_menu_requires_confirmation_before_replacing_file(terminal_store, tmp_path):
    store, course = terminal_store
    item = add_manual(store, course, "Report", "2026-12-09")
    store.save_item(confirm(item, course), item.revision)
    path = tmp_path / "snapshot.ics"
    path.write_text("preserve", encoding="utf-8")
    run_menu(store, [Pick("Export ICS"), str(path), "no", Pick("Quit")])
    assert path.read_text(encoding="utf-8") == "preserve"
    run_menu(store, [Pick("Export ICS"), str(path), "yes", Pick("Quit")])
    assert path.read_bytes().startswith(b"BEGIN:VCALENDAR\r\n")


def test_source_control_characters_cannot_escape_the_terminal(terminal_store) -> None:
    store, course = terminal_store
    output: list[str] = []
    Terminal(store, write=output.append).say("Source \x1b[31mred\x1b[0m\x00 end")
    assert "\x1b" not in output[0] and "\x00" not in output[0]


def test_failed_reconnect_keeps_working_connection(terminal_store, tmp_path, monkeypatch):
    from typing import cast
    from syllabus_app.google import GoogleConnection
    from syllabus_app.sync import Provider
    from syllabus_app.sync import ProviderError
    import syllabus_app.terminal as module

    store, _ = terminal_store
    path = tmp_path / "client.json"
    path.write_text("{}", encoding="utf-8")
    closed = []

    class Connection:
        def __init__(self, client_path):
            self.client_path = client_path

        def open(self, **kwargs):
            raise ProviderError("Sign-in denied")

        def close(self):
            closed.append(self)

    monkeypatch.setattr(module, "GoogleConnection", Connection)
    original = Connection(path)
    provider = object()
    script = Script([Pick("Sign in"), str(path)])
    terminal = Terminal(
        store,
        cast(Provider, provider),
        read=script.read,
        write=script.write,
        connection=cast(GoogleConnection, original),
    )
    with pytest.raises(ProviderError, match="denied"):
        terminal.connections()
    assert terminal.connection is original and terminal.provider is provider
    assert len(closed) == 1 and closed[0] is not original


def test_file_paths_accept_quotes_and_environment_and_reject_folders(tmp_path, monkeypatch):
    from syllabus_app.terminal import input_path

    source = tmp_path / "file with spaces.txt"
    source.touch()
    monkeypatch.setenv("SYLLABUS_TEST_FOLDER", str(tmp_path))
    assert input_path('"' + str(source) + '"') == source
    assert input_path("'$SYLLABUS_TEST_FOLDER/file with spaces.txt'") == source
    with pytest.raises(ValueError, match="folder"):
        input_path(str(tmp_path))
    with pytest.raises(ValueError, match="not found"):
        input_path(str(tmp_path / "missing.txt"))


@pytest.mark.parametrize(
    "plain,tty,interface", [(False, True, "interactive"), (True, True, "plain"), (False, False, "plain")]
)
def test_launch_chooses_interface_without_changing_workspace(tmp_path, monkeypatch, plain, tty, interface):
    import syllabus_app.terminal as module
    import syllabus_app.tui as tui

    calls = []
    monkeypatch.setattr(module.sys.stdin, "isatty", lambda: tty)
    monkeypatch.setattr(module.sys.stdout, "isatty", lambda: tty)
    monkeypatch.delenv("TERM", raising=False)
    monkeypatch.setattr(
        module.sys,
        "argv",
        ["syllabus-calendar", "--data-dir", str(tmp_path), "--simulate"] + (["--plain"] if plain else []),
    )

    def run_plain(directory, **kwargs):
        calls.append(("plain", directory, kwargs["simulate"]))
        return 0

    class App:
        def __init__(self, directory, **kwargs):
            calls.append(("interactive", directory, kwargs["simulate"]))

        def run(self):
            return 0

    monkeypatch.setattr(module, "run_session", run_plain)
    monkeypatch.setattr(tui, "CalendarApp", App)
    assert module.main() == 0
    assert calls == [(interface, tmp_path, True)]


def test_tag_edit_keeps_existing_flags_and_reprompts_reminder(terminal_store) -> None:
    store, course = terminal_store
    item = add_manual(store, course, "Report", "2026-12-09")
    changed = revise(item, important=True, done=True)
    store.save_item(changed, item.revision)
    transcript = run_menu(
        store,
        [
            Pick("Review"),
            Pick("Saved work"),
            Pick("Report"),
            Pick("Importance"),
            "",
            "team",
            "",
            "tomorrow",
            "1.5",
            "50000",
            "default",
            "yes",
            Pick("Quit"),
        ],
    )
    final = store.item(item.id)
    assert final.important and final.done and final.tags == ("team",)
    assert "09:00 on the previous local day" in transcript and "0 to 40320" in transcript
    assert "invalid literal" not in transcript


def test_correct_import_proposal_before_merging(terminal_store) -> None:
    store, course = terminal_store
    import_text(store, course, "Report due 03/04/2026")
    run_menu(
        store,
        [
            Pick("Review"),
            Pick("Import proposals"),
            Pick("Report"),
            Pick("Correct proposal"),
            "Final report",
            "assignment",
            "2026-03-04",
            "-",
            "yes",
            Pick("Quit"),
        ],
    )
    assert not store.items()
    candidate = store.candidates(course.id)[0]
    assert candidate.title == "Final report" and candidate.day == "2026-03-04"
    assert len(candidate.evidence) == 2 and candidate.review_status == "draft"


def test_preview_is_readable_and_shows_actual_reminder(terminal_store, tmp_path: Path) -> None:
    store, course = terminal_store
    item = add_manual(store, course, "Report", "2026-12-09", "18:00")
    store.save_item(confirm(item, course), item.revision)
    provider = SimulatedProvider(tmp_path / "remote.sqlite3")
    try:
        select_target(store, provider, "primary")
        transcript = run_menu(store, [Pick("Sync"), "no", Pick("Quit")], provider)
        assert "1440 minutes before (popup)" in transcript
        assert "Start: 2026-12-09T18:00:00-05:00 America/New_York" in transcript
        assert "{'dateTime':" not in transcript
    finally:
        provider.close()
