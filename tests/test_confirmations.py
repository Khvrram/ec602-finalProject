"""Every confirmation in plain mode: Enter performs the chosen action, and every refusal is acknowledged.

The student already chose the action ("Remove this syllabus", "Save course", ...) before the final
confirmation, so Enter must do it and the transcript must say what happened (issues #52, #74).
"""

import ast
from contextlib import closing
from pathlib import Path

import pytest

from plain import Pick, Script

from syllabus_app.application import add_manual, import_text
from syllabus_app.domain import Course, revise
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import select_target
from syllabus_app.terminal import Terminal
from syllabus_app.work_rules import synced_anywhere

ROOT = Path(__file__).resolve().parents[1] / "syllabus_app"


COURSES, IMPORT, REVIEW, WEEK = Pick("Courses"), Pick("Import / Add work"), Pick("Review"), Pick("Weekly review")
CONNECTIONS, SYNC, EXPORT, QUIT = Pick("Connections"), Pick("Sync"), Pick("Export"), Pick("Quit")
ADD_MANUALLY, SAVED_WORK, REMOVED_WORK = Pick("Add manually"), Pick("Saved work"), Pick("Removed work")
MORE_COURSE_ACTIONS = Pick("More course actions")


def run(store: Store, answers: list[str | Pick], provider=None, *, setup: bool = False) -> str:
    """Run the plain main menu with menu entries chosen by label, so a reordered menu fails with that menu shown."""
    script = Script(answers)
    Terminal(store, provider, read=script.read, write=script.write).run(setup=setup)
    script.assert_consumed()
    return script.text


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    yield store, course
    store.close()


def titles(store):
    return sorted(i.title for i in store.items() if i.review_status != "removed")


def test_every_yes_prompt_is_a_field_question_not_an_action_confirmation():
    """`yes()` is only for questions whose answer is data. Actions must use `proceed()`."""
    allowed = {
        "Connect or select Google now",
        "Create, select, or adjust a course now",
        "All-day reminders at 09:00",
        "Important",
        "Done",
        "Include done work in the selected week",
        "Edit or complete work from this view",
        "Include {pattern.label}",
        "prompt",
    }  # `prompt` is Terminal.decide delegating
    found = set()
    for name in ("terminal.py", "tui.py", "meeting_review.py"):
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "yes"
                and node.args
            ):
                first = node.args[0]
                text = str(first.value) if isinstance(first, ast.Constant) else ast.unparse(first).strip("f'\"")
                found.add(next((a for a in allowed if text.startswith(a)), text))
    assert found <= allowed, f"Action confirmations must use proceed(): {sorted(found - allowed)}"


def test_every_proceed_prompt_names_its_refusal_and_defaults_to_the_action():
    """Static walk of every `proceed(` call: refusals carry a message and only listed prompts default to No."""
    default_no = {
        "Possible matches exist",
        "Go to Sync",
        "Save a second copy",
        "Save an overlapping class anyway",
        "Send the cleared items again",
        "There are no confirmed dated events",
        "Apply exactly this preview",
        "Restore this class anyway",
        "Also delete these",
        "Delete {course.name}",
        "Remove everything from {course.name}",
    }
    calls = []
    for name in ("terminal.py", "tui.py", "meeting_review.py"):
        for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"proceed", "approve_preview"}
            ):
                keywords = {k.arg: k.value for k in node.keywords}
                calls.append((name, node.lineno, node.func.attr, keywords, ast.unparse(node.args[0])))
    assert len(calls) >= 24
    for name, line, kind, keywords, prompt in calls:
        assert "declined" in keywords or kind == "approve_preview", f"{name}:{line} has no refusal message"
        default = keywords.get("default")
        if isinstance(default, ast.Constant) and default.value is False:
            assert any(prompt.strip("f'\"").startswith(p) for p in default_no), (
                f"{name}:{line} defaults to No: {prompt}"
            )


def test_create_course_enter_saves_and_says_so(ws):
    store, _ = ws
    out = run(store, [COURSES, Pick("Create course"), "NEWCO", "", "2026", "", "", QUIT])
    assert [c.name for c in store.courses()] == ["DEMO", "NEWCO"]
    assert store.course(store.setting("course")).name == "NEWCO"
    assert "Course saved: NEWCO (Fall 2026) is now the selected course" in out


def test_create_course_no_and_back_are_acknowledged(ws):
    store, _ = ws
    out = run(store, [COURSES, Pick("Create course"), "NEWCO", "", "2026", "", "n", QUIT])
    assert len(store.courses()) == 1 and "Course not saved — nothing was changed." in out
    # /back steps back one question (term -> name), then leaves the form for the Courses menu, then the main menu.
    out = run(store, [COURSES, Pick("Create course"), "NEWCO", "/back", "/back", "/back", QUIT])
    assert len(store.courses()) == 1 and "Cancelled. Previously saved work is preserved." in out
    assert out.count("Course name/code [NEWCO]") == 1 and "Back at the Courses menu." in out


def test_select_course_highlights_current_and_reports(ws):
    store, course = ws
    other = Course.create("OTHER", "Fall", 2026, "UTC")
    store.add_course(other)
    out = run(store, [COURSES, Pick("Select course"), "", COURSES, Pick("Select course"), Pick("OTHER"), QUIT])
    assert "Already using DEMO; nothing changed." in out and "Course switched to OTHER." in out
    assert store.setting("course") == other.id


def test_edit_course_enter_saves_and_reports_the_save(ws):
    store, course = ws
    item = add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    out = run(store, [COURSES, Pick("Edit selected course"), "RENAMED", *[""] * 7, "", QUIT])
    assert store.course(course.id).name == "RENAMED" and store.item(item.id).review_status == "confirmed"
    assert "Course saved. Confirmed work stays confirmed" in out
    out = run(store, [COURSES, Pick("Edit selected course"), *[""] * 8, QUIT])
    assert "No changes to save." in out


def test_remove_syllabus_enter_removes_and_no_keeps(ws):
    store, course = ws
    source = import_text(store, course, "Final exam December 15, 2026", "wrong.txt")
    out = run(store, [COURSES, Pick("Syllabi"), Pick(".txt"), Pick("Remove"), "n", QUIT])
    assert not store.source_removed(source.id) and store.candidates(course.id)
    assert "Syllabus kept — nothing was removed from DEMO." in out
    out = run(store, [COURSES, Pick("Syllabi"), Pick(".txt"), Pick("Remove"), "", QUIT])
    assert store.source_removed(source.id) and not store.candidates(course.id)
    assert (
        "Syllabus wrong.txt removed: 1 suggestions dismissed, 0 saved items removed, 0 shared items kept as drafts."
        in out
    )
    assert "None of the removed work was sent to Google" in out


def test_add_manual_enter_saves_confirmed_and_duplicate_is_not_silent(ws):
    store, course = ws
    out = run(store, [IMPORT, ADD_MANUALLY, "Project", "", "2026-12-20", "", "", "", QUIT])
    item = store.items()[0]
    assert item.review_status == "confirmed" and item.day == "2026-12-20"
    assert "Saved Project (confirmed). Sync changes will create it on the calendar." in out
    out = run(store, [IMPORT, ADD_MANUALLY, "Project", "", "2026-12-20", "", "", "", QUIT])
    assert len(store.items()) == 1 and "Not saved — the existing item was kept." in out
    out = run(store, [IMPORT, ADD_MANUALLY, "Later", "", "-", "", QUIT])
    assert "Saved Later (draft, needs a date)" in out and store.items()[1].review_status == "draft"


def review(store, course, *answers, title="Project outline"):
    return run(store, [REVIEW, Pick("Import proposals"), Pick(title), *answers, QUIT])


def test_review_proposal_every_confirmation_defaults_to_the_action(ws):
    store, course = ws
    import_text(store, course, "Project outline due December 20, 2026 at 18:00.")
    out = review(store, course, Pick("Discard"), "")  # Discard
    assert not store.candidates(course.id) and not store.items() and "Discarded proposal: Project outline" in out

    import_text(store, course, "Project outline due December 21, 2026 at 18:00.", "second")
    out = review(store, course, Pick("Discard"), "n")
    assert store.candidates(course.id) and "Proposal kept — nothing was discarded." in out
    out = review(store, course, Pick("Leave pending"))  # Leave pending
    assert "Left pending: Project outline" in out and store.candidates(course.id)
    out = review(store, course, Pick("Keep as new draft"))  # Keep as a new draft: no matches, so no question
    assert store.items()[0].review_status == "draft" and "Kept Project outline as a draft" in out


def test_review_proposal_keep_and_confirm_and_correct_default_to_saving(ws):
    store, course = ws
    import_text(store, course, "Project outline due December 20, 2026 at 18:00.")
    out = review(store, course, Pick("Keep and confirm"), "")
    item = store.items()[0]
    assert item.review_status == "confirmed" and item.date_status == "resolved"
    assert "Saved and confirmed Project outline." in out

    import_text(store, course, "Lab report due January 4, 2027.", "other")
    out = review(store, course, Pick("Correct proposal"), "Lab 1", "", "2027-01-05", "", "", title="Lab report")
    assert store.candidates(course.id)[0].title == "Lab 1" and "Corrected proposal saved: Lab 1" in out


def test_review_proposal_match_and_merge_defaults(ws):
    store, course = ws
    old = add_manual(store, course, "Project outline", "2026-12-18", reviewed=True)
    import_text(store, course, "Project outline due December 20, 2026 at 18:00.")
    out = review(store, course, Pick("Keep as new draft"), "")  # Keep as new draft with a possible match: default is No
    assert len(store.items()) == 1 and "Not saved — the proposal is still pending." in out
    out = review(
        store, course, Pick("Match to existing"), Pick("Project outline"), Pick("Keep my"), ""
    )  # Match; keep my fields; save merge
    merged = store.item(old.id)
    assert len(merged.evidence) == 2 and merged.review_status == "draft" and not store.candidates(course.id)
    assert "Merged into Project outline as a draft." in out


def edit(store, item, *answers, action):
    return run(store, [REVIEW, SAVED_WORK, Pick("[DEMO/"), Pick(action), *answers, QUIT])


def test_edit_menu_every_action_confirm_defaults_to_performing_it(ws):
    store, course = ws
    item = add_manual(store, course, "Report", "2026-12-09", "18:00")  # reviewed=False: dated draft
    out = edit(store, item, "", action="Confirm date")
    assert store.item(item.id).review_status == "confirmed" and "Confirmed locally." in out
    out = edit(store, item, "", action="Mark done")  # Mark done keeps the confirmed state
    done = store.item(item.id)
    assert done.done and done.review_status == "confirmed" and "Marked done." in out
    out = edit(store, item, "n", action="Mark done")
    assert store.item(item.id).done and "Not saved — nothing was changed." in out
    out = edit(
        store, item, "Renamed", "", "2026-12-10", "", "", "", action="Edit title"
    )  # Edit: dated form = save and confirm
    edited = store.item(item.id)
    assert edited.title == "Renamed" and edited.review_status == "confirmed" and "Saved and confirmed." in out
    out = edit(store, item, "", "", "", "", "", "", action="Edit title")
    assert "No changes to save." in out
    out = edit(store, item, "", "team", "", "", "", action="Importance")
    assert store.item(item.id).tags == ("team",) and store.item(item.id).review_status == "confirmed"
    out = edit(store, item, "", action="Remove")  # Remove
    removed = store.item(item.id)
    assert removed.review_status == "removed" and "never sent to Google, so Sync has nothing to delete." in out
    out = run(store, [REVIEW, REMOVED_WORK, Pick("[DEMO/"), Pick("Restore"), "", QUIT])  # Removed work > Restore
    assert store.item(item.id).review_status == "draft" and "Restored as a draft." in out


def test_back_in_the_work_menu_says_nothing_changed(ws):
    store, course = ws
    item = add_manual(store, course, "Report", "2026-12-09")
    out = run(store, [REVIEW, SAVED_WORK, Pick("[DEMO/"), Pick("Back"), QUIT])
    assert "Back: nothing changed." in out and store.item(item.id) == item


def test_removing_synced_work_mentions_the_google_deletion_and_unsent_work_does_not(ws, tmp_path):
    store, course = ws
    item = add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        select_target(store, provider, "primary")
        run(store, [SYNC, "", QUIT], provider)  # Sync: Enter sends (no deletions)
        assert synced_anywhere(store, item)
        out = edit(store, item, "", action="Remove")
        assert "Sync changes will propose deleting its Google event." in out
        out = run(store, [SYNC, "", QUIT], provider)  # A preview with a deletion: Enter does NOT send
        assert "1 delete" in out and "Cancelled — nothing was sent to the calendar." in out
        assert provider.app_events(provider.calendars()[0])
        out = run(store, [SYNC, "y", QUIT], provider)
        assert "Sync finished: 1 of 1 changes succeeded." in out
        assert not provider.app_events(provider.calendars()[0])


def test_sync_enter_sends_when_nothing_is_deleted_and_reports_counts(ws, tmp_path):
    store, course = ws
    add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    add_manual(store, course, "Report 2", "2026-12-10", reviewed=True)
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        target = select_target(store, provider, "primary")
        out = run(store, [SYNC, "no", QUIT], provider)
        assert "TOTAL: 2 create for" in out and "Cancelled — nothing was sent to the calendar." in out
        assert not provider.app_events(target)
        out = run(store, [SYNC, "", QUIT], provider)
        assert len(provider.app_events(target)) == 2 and "Sync finished: 2 of 2 changes succeeded." in out


def test_sync_without_a_target_offers_to_choose_one_and_flags_past_dates(ws, tmp_path):
    store, course = ws
    add_manual(store, course, "Old HW", "2020-01-02", reviewed=True)
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        out = run(store, [SYNC, "n", QUIT], provider)
        assert "Sync skipped — no calendar is selected and nothing was sent." in out
        out = run(
            store, [SYNC, "", Pick("Select writable"), Pick("Primary"), "", "n", QUIT], provider
        )  # choose now, select, then decline the send
        assert "Calendar selected:" in out and "this date is in the past" in out
        assert "Cancelled — nothing was sent to the calendar." in out


def test_connections_select_target_enter_selects_and_disconnect_reports(ws, tmp_path):
    store, course = ws
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        out = run(store, [CONNECTIONS, Pick("Select writable"), Pick("Primary"), "", QUIT], provider)
        assert store.setting("target")["calendar_id"].endswith("primary") and "Calendar selected:" in out
        out = run(store, [CONNECTIONS, Pick("Select writable"), Pick("Primary"), "n", QUIT], provider)
        assert "Calendar not changed — nothing was selected." in out
        out = run(store, [CONNECTIONS, Pick("Disconnect"), QUIT], provider)
        assert store.setting("target") is None and "Calendar disconnected" in out


def test_export_enter_writes_and_zero_events_does_not_write_a_file(ws, tmp_path):
    store, course = ws
    path = tmp_path / "out.ics"
    out = run(store, [EXPORT, "", QUIT])
    assert "Not exported — no file was written." in out
    out = run(store, [EXPORT, "n", QUIT])
    assert "Not exported" in out and not path.exists()
    add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    out = run(store, [EXPORT, str(path), "", QUIT])
    assert path.exists() and f"Exported 1 events to {path.resolve()}." in out
    out = run(store, [EXPORT, str(path), "n", QUIT])
    assert "Not exported — no file was written or replaced." in out
    for bad, message in (
        ("x.txt", "Use a filename ending in .ics"),
        (str(tmp_path / "nope" / "x.ics"), "does not exist"),
        (str(tmp_path / "CON.ics"), "not a usable filename"),
        (str(tmp_path / "a?b.ics"), "not a usable filename"),
    ):
        out = run(store, [EXPORT, bad, "/back", QUIT])
        assert message in out


def test_first_run_setup_enter_only_creates_the_course(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        out = run(store, ["", Pick("Create course"), "NEW 101", "", "2026", "", "", QUIT], setup=True)
        assert [c.name for c in store.courses()] == ["NEW 101"] and store.setting("course")
        assert "Skipped Google for now." in out and "Course saved: NEW 101" in out


def test_setup_skip_of_course_question_is_acknowledged(ws):
    store, _ = ws
    out = run(store, ["", "", QUIT], setup=True)
    assert "Skipped Google for now." in out and "Kept your saved courses as they are." in out


def test_remote_conflict_enter_accepts_the_reviewed_version(ws, tmp_path):
    from copy import deepcopy

    store, course = ws
    item = add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        target = select_target(store, provider, "primary")
        run(store, [SYNC, "", QUIT], provider)
        mapping = store.mapping(item.id, target.key)
        remote = provider.get(target, mapping["remote_id"])
        assert remote is not None
        external = deepcopy(remote.payload)
        external["summary"] = "Edited in Calendar"
        provider.update(target, remote.id, external, remote.version)
        out = run(store, [REVIEW, SAVED_WORK, Pick("Report"), Pick("remote"), "n", QUIT], provider)
        assert "Remote version not accepted — nothing was changed." in out
        out = run(store, [REVIEW, SAVED_WORK, Pick("Report"), Pick("remote"), "", QUIT], provider)
        assert "Remote version accepted." in out


def test_clear_confirmation_enter_cancels_with_the_standard_message(ws, tmp_path):
    store, course = ws
    add_manual(store, course, "Report", "2026-12-09", reviewed=True)
    with closing(SimulatedProvider(tmp_path / "remote.sqlite3")) as provider:
        select_target(store, provider, "primary")
        run(store, [SYNC, "", QUIT], provider)
        out = run(store, [CONNECTIONS, Pick("Clear app events"), "2026-12-31", "", QUIT], provider)
        assert "Cancelled; no deletion was requested and no event was changed." in out
        assert "Cancelled — nothing was changed." not in out  # said once, not twice
        assert provider.app_events(provider.calendars()[0])


def test_unexpected_errors_return_to_the_menu(ws, monkeypatch):
    store, _ = ws

    def broken(self):
        raise KeyError("boom")

    monkeypatch.setattr(Terminal, "week", broken)
    out = run(store, [WEEK, QUIT])
    assert "Something unexpected went wrong (KeyError" in out and "back at the main menu" in out


def test_yes_accepts_y_and_n_in_any_case(ws):
    store, _ = ws
    answers = iter(["Y", "n", "bogus", "YES"])
    terminal = Terminal(store, read=lambda _: next(answers), write=lambda _: None)
    assert terminal.yes("Q") and not terminal.yes("Q") and terminal.yes("Q")


def test_kind_is_case_insensitive_and_paste_keeps_dots_and_indentation(ws):
    store, course = ws
    answers = iter(["Exam"])
    assert Terminal(store, read=lambda _: next(answers), write=lambda _: None).kind() == "exam"
    pasted = iter(["  Midterm: October 20, 2026", "..", "   indented", "."])
    prompts = []

    def read(prompt):
        prompts.append(prompt)
        return next(pasted)

    text = Terminal(store, read=read, write=lambda _: None).paste()
    assert text == "  Midterm: October 20, 2026\n.\n   indented" and set(prompts) == {""}


def test_plain_messages_only_name_plain_menu_items(ws):
    store, course = ws
    source = import_text(store, course, "Final exam December 15, 2026", "a.txt")
    out = run(store, [COURSES, Pick("Syllabi"), Pick(".txt"), Pick("Remove"), "", QUIT])
    assert "Open Sync changes" not in out and "My work" not in out
    assert source.name in out


def test_dates_and_times_have_actionable_messages(ws):
    store, course = ws
    out = run(
        store,
        [
            IMPORT,
            ADD_MANUALLY,
            "Project",
            "",
            "2026-02-30",
            "tomorrow",
            "10000-01-01",
            "12/18/2026",
            "25:00",
            "9",
            "10:00",
            "",
            "n",
            QUIT,
        ],
    )
    for text in (
        "Date 2026-02-30 does not exist",
        "Date must look like 2026-12-18 (year-month-day); you entered 'tomorrow'",
        "Start time must look like 18:30",
    ):
        assert text in out
    for banned in ("isoformat", "must be in 1..12", "hour must be in", "day is out of range"):
        assert banned not in out
    assert not store.items()


def test_reconfirm_enter_confirms_and_no_reports_nothing_was_confirmed(ws):
    from dataclasses import replace

    store, course = ws
    item = add_manual(store, course, "Report", "2026-12-09", "10:00", reviewed=True)
    store.update_course(replace(course, timezone="America/Chicago"), course)
    assert store.item(item.id).review_status == "draft"
    out = run(store, [COURSES, MORE_COURSE_ACTIONS, Pick("Re-confirm"), "no", QUIT])
    assert "Left in review — nothing was confirmed." in out and store.item(item.id).review_status == "draft"
    out = run(store, [COURSES, MORE_COURSE_ACTIONS, Pick("Re-confirm"), "", QUIT])
    assert "Confirmed 1 items." in out and store.item(item.id).review_status == "confirmed"


def test_restore_syllabus_and_delete_course_report_both_outcomes(ws):
    store, course = ws
    source = import_text(store, course, "Final exam December 15, 2026", "old.txt")
    store.remove_source(store.preview_source_removal(source.id))
    out = run(store, [COURSES, MORE_COURSE_ACTIONS, Pick("Restore a removed syllabus"), Pick("old.txt"), "n", QUIT])
    assert "Syllabus left removed — old.txt was not restored." in out and store.source_removed(source.id)
    out = run(store, [COURSES, MORE_COURSE_ACTIONS, Pick("Restore a removed syllabus"), Pick("old.txt"), "", QUIT])
    assert "Syllabus old.txt restored: 1 suggestions returned to review" in out and not store.source_removed(source.id)
    out = run(store, [COURSES, MORE_COURSE_ACTIONS, Pick("Delete this course"), "", QUIT])  # Enter keeps the course
    assert "Course kept — nothing was deleted." in out and store.courses()
    out = run(store, [COURSES, MORE_COURSE_ACTIONS, Pick("Delete this course"), "y", QUIT])
    assert "Course DEMO deleted:" in out and not store.courses()
    out = run(store, [COURSES, MORE_COURSE_ACTIONS, Pick("Restore a deleted course"), Pick("DEMO"), "n", QUIT])
    assert "Course left deleted — DEMO was not restored." in out and not store.courses()
    out = run(
        store, [COURSES, MORE_COURSE_ACTIONS, Pick("Restore a deleted course"), Pick("DEMO"), "", QUIT]
    )  # Enter restores
    assert "Course DEMO restored:" in out and [c.name for c in store.courses()] == ["DEMO"]


def test_restoring_a_second_class_on_the_same_day_asks_and_enter_declines(ws):
    store, course = ws
    first = add_manual(store, course, "Lecture", "2026-09-08", "13:30", "15:15", "meeting", reviewed=True)
    second = add_manual(store, course, "Lecture again", "2026-09-08", "13:30", "15:15", "meeting", reviewed=True)
    removed = revise(second, review_status="removed")
    store.save_item(removed, second.revision)
    store.meeting_conflicts = lambda *args, **kwargs: [first]  # type: ignore[method-assign]
    # Review > Removed work > the class > Enter at "Restore this class anyway" keeps it removed.
    out = run(store, [REVIEW, REMOVED_WORK, Pick("Lecture again"), Pick("Restore"), "", QUIT])
    assert "A class already exists on 2026-09-08" in out
    assert "Not restored — the class stays removed and nothing was changed." in out
    assert store.item(second.id).review_status == "removed"
    out = run(store, [REVIEW, REMOVED_WORK, Pick("Lecture again"), Pick("Restore"), "yes", "", QUIT])
    assert "Restored as a draft." in out and store.item(second.id).review_status == "draft"


def test_sign_in_retry_enter_retries_and_no_says_google_was_not_connected(ws, monkeypatch, tmp_path):
    from syllabus_app import google_auth, terminal

    attempts: list[bool] = []

    class Connection:
        account = "acct"

        def __init__(self, path):
            self.client_path = path

        def close(self):
            pass

        def open(self, login=False, *, write=print):
            attempts.append(login)
            raise google_auth.SignInTimedOut("Google sign-in timed out. Run login again when ready.")

    monkeypatch.setattr(terminal, "GoogleConnection", Connection)
    client = tmp_path / "client.json"
    client.write_text("{}", encoding="utf-8")
    store, _ = ws
    script = Script([Pick("Sign in"), str(client), "", "no"])
    ui = Terminal(store, None, read=script.read, write=script.write)
    with pytest.raises(google_auth.SignInTimedOut):
        ui.connections()
    assert attempts == [True, True]  # Enter retried; no stopped
    assert "Sign-in stopped — Google was not connected." in script.text
