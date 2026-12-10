"""Independent calendar expectations for unfamiliar class/office-hour layouts."""

from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from plain import Pick, run_plain
from syllabus_app.application import import_file, import_text, weekly_view
from syllabus_app.domain import Course, Page, confirm, revise
from syllabus_app.ics import export_calendar
from syllabus_app.meetings import expand_meetings, extract_meetings, parse_weekdays
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import StaleState, Store
from syllabus_app.sync import execute, preview, select_target


@pytest.mark.parametrize(
    "notation,expected",
    [
        ("every tuesday, thursday", (1, 3)),
        ("every T R", (1, 3)),
        ("T TR", (1, 3)),
        ("TR", (1, 3)),
        ("TuTh", (1, 3)),
        ("TTh", (1, 3)),
        ("Tue + Thu", (1, 3)),
        ("MWF", (0, 2, 4)),
        ("Mon/Wed/Fri", (0, 2, 4)),
        ("R", (3,)),
        ("Tuesdays and Thursdays", (1, 3)),
        ("Sa Su", (5, 6)),
    ],
)
def test_weekdays(notation: str, expected: tuple[int, ...]) -> None:
    assert parse_weekdays(notation) == expected
    proposal = extract_meetings(
        [Page(f"Class times: {notation} 1:30–3:15 pm")],
        "11111111111111111111111111111111",
        "22222222222222222222222222222222",
        2026,
    )
    assert proposal and not proposal.dated
    assert [(p.weekdays, p.start, p.end) for p in proposal.patterns] == [(expected, "13:30", "15:15")]


@pytest.mark.parametrize(
    "text",
    [
        "Professor office hours: Tuesday Thursday 1:30-3:15 pm",
        "TA hours\nM W F\n09:00-10:00\nHomework due October 20, 2026",
        "Student hours: TR 9:00-10:00\nEmail: faculty@example.edu",
        "Appointments: every Tuesday 9:00-10:00\nClass policy: attendance is expected.",
        "Office hours\nClass discussion help\nT R 1:30-3:15 pm",
        "Contact\nTuesday Thursday 1:30-3:15 pm",
        "Office hours\nSchedule\n2026-09-01 | Student consultation | 13:00-14:00",
        "Class times: Tuesday\nOffice\nWednesday 09:00-10:00",
    ],
)
def test_no_office_hours_or_unlabeled_times(text: str) -> None:
    assert (
        extract_meetings([Page(text)], "11111111111111111111111111111111", "22222222222222222222222222222222", 2026)
        is None
    )


def test_mixed_lines_and_multiline_class_details() -> None:
    result = extract_meetings(
        [
            Page(
                "Office hours: M W 9:00-10:00; Class times: T R 14:00-15:00\nInstructor office hours: Friday 16:00-17:00"
            )
        ],
        "11111111111111111111111111111111",
        "22222222222222222222222222222222",
        2026,
    )
    assert result and [(p.weekdays, p.start, p.end) for p in result.patterns] == [((1, 3), "14:00", "15:00")]
    result = extract_meetings(
        [Page("Lectures\nEvery Tuesday and Thursday\n1:30-3:15 pm\nOffice hours\nMonday 9:00-10:00")],
        "11111111111111111111111111111111",
        "22222222222222222222222222222222",
        2026,
    )
    assert result and len(result.patterns) == 1 and result.patterns[0].start == "13:30"


@pytest.mark.parametrize(
    "section",
    [
        "Grading: details provided separately.",
        "Instructor: Tuesday Thursday 09:00-10:00",
        "Assignments: submit on Friday at 17:00",
    ],
)
def test_incomplete_class_days_survive_section_boundary(section: str) -> None:
    result = extract_meetings(
        [Page(f"Class times: Tuesday Thursday\n{section}")],
        "11111111111111111111111111111111",
        "22222222222222222222222222222222",
        2027,
    )
    assert result and not result.dated
    assert [(p.weekdays, p.start, p.end) for p in result.patterns] == [((1, 3), None, None)]
    assert result.patterns[0].evidence.context == "Class times: Tuesday Thursday"
    assert "Missing class times" in result.warnings[0]


def test_dated_schedule_priority_and_split_cancellations() -> None:
    text = """Class Schedule
Twenty-six meetings, Tue/Thu 1:30–3:15 pm. Final exam: Tue Dec 15, 3:00–5:00 pm
# DATE DAY TOPIC NOTES
1 2026-09-03 Thu Introductions
2 2026-09-08 Tue Variables
No class:
2026-09-10 Thu University closure
3 2026-09-15 Tue Midterm exam
No class meeting
4 2026-09-17 Thu Functions (instructor ill)
5 2026-09-22 Tue Objects
"""
    result = extract_meetings(
        [Page(text, True)], "11111111111111111111111111111111", "22222222222222222222222222222222", 2026
    )
    assert result and result.dated
    assert [(s.day, s.start) for s in result.sessions] == [
        ("2026-09-03", None),
        ("2026-09-08", None),
        ("2026-09-22", None),
    ]
    assert set(result.excluded) >= {"2026-09-10", "2026-09-15", "2026-09-17"}
    assert result.patterns[0].start == "13:30" and result.patterns[0].end == "15:15"
    assert all(s.evidence.ocr for s in result.sessions)


def test_exams_alone_do_not_suppress_weekly_fallback() -> None:
    result = extract_meetings(
        [Page("Lectures Tue Thu 5:30-7:15 pm\nExam schedule\nFinal exam December 15, 2026 15:00-17:00")],
        "11111111111111111111111111111111",
        "22222222222222222222222222222222",
        2026,
    )
    assert result and not result.dated and not result.sessions


def test_schedule_continues_across_pages_without_print_timestamp_event() -> None:
    result = extract_meetings(
        [
            Page("Course schedule\n2026-09-03 | Intro | 13:00-14:00"),
            Page("12/7/26, 9:43 PM Course 101\n# DATE DAY TOPIC NOTES\n2026-09-08 | Basics | 13:00-14:00"),
        ],
        "11111111111111111111111111111111",
        "22222222222222222222222222222222",
        2026,
    )
    assert result and [s.day for s in result.sessions] == ["2026-09-03", "2026-09-08"]


@pytest.fixture
def workspace(tmp_path: Path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    import_text(store, course, "Lecture times: T TR 13:30-15:15\nOffice hours: Wed 09:00-10:00")
    yield store, course
    store.close()


def test_bounded_dates_exclusions_and_dst(workspace) -> None:
    store, course = workspace
    proposal = store.meeting_proposals(course.id)[0]
    items = expand_meetings(
        proposal, course, (1, 3), "13:30", "15:15", date(2026, 9, 1), date(2026, 9, 10), {"2026-09-03"}
    )
    assert [i.day for i in items] == ["2026-09-01", "2026-09-08", "2026-09-10"]
    assert all(i.review_status == "draft" and i.reminder_minutes == 15 for i in items)
    with pytest.raises(ValueError, match="semester range"):
        expand_meetings(proposal, course, (1, 3), "13:30", "15:15", date(2026, 9, 1), date(2028, 1, 1), set())
    with pytest.raises(ValueError, match="exist|ambiguous"):
        expand_meetings(proposal, course, (6,), "02:30", "03:30", date(2026, 3, 8), date(2026, 3, 8), set())


def test_semester_range_limit_is_the_shared_constant(workspace) -> None:
    from datetime import timedelta
    from syllabus_app.domain import MAX_SEMESTER_DAYS

    store, course = workspace
    proposal = store.meeting_proposals(course.id)[0]
    first = date(2026, 9, 1)
    last_allowed = first + timedelta(days=MAX_SEMESTER_DAYS - 1)
    assert expand_meetings(proposal, course, (1,), "13:30", "15:15", first, last_allowed, set())
    with pytest.raises(ValueError, match=f"at most {MAX_SEMESTER_DAYS} days"):
        expand_meetings(proposal, course, (1,), "13:30", "15:15", first, last_allowed + timedelta(days=1), set())


def run_review(store: Store, extra: list[str] | None = None, source: str = "Pasted announcement") -> str:
    return run_plain(
        store,
        [
            Pick("Review"),
            Pick("Class meetings"),
            Pick(source),
            "2026-09-01",
            "2026-09-10",
            "2026-09-03",
            "",
            "",
            "",
            "15",
            *(extra or ["yes"]),
            Pick("Quit"),
        ],
    )


def test_compact_preview_keeps_dates_and_optional_source_details(workspace) -> None:
    store, course = workspace
    compact = run_review(store, ["no"])
    for day in ("2026-09-01", "2026-09-08", "2026-09-10"):
        assert f"{day}  13:30–15:15" in compact
    assert compact.count("Reminder: 15 minutes before") == 1
    assert "SHA-256" not in compact and not store.items()
    expanded = run_review(store, ["details", "no"])
    assert "SHA-256" in expanded and "Lecture times: T TR" in expanded
    assert not store.items() and store.meeting_proposals(course.id)


def test_review_cancel_restart_sync_and_ics(workspace, tmp_path: Path) -> None:
    store, course = workspace
    run_review(store, ["no"])
    assert not store.items() and len(store.meeting_proposals(course.id)) == 1
    reopened = Store(tmp_path / "work.sqlite3")
    provider = SimulatedProvider(tmp_path / "calendar.sqlite3")
    try:
        assert "3 new class sessions" in run_review(reopened)
        assert len(reopened.items()) == 3 and not reopened.meeting_proposals(course.id)
        import_text(reopened, course, "Lecture times: T TR 13:30-15:15\nOffice hours: Wed 09:00-10:00")
        assert not reopened.meeting_proposals(course.id)
        select_target(reopened, provider, "primary")
        plan = preview(reopened, provider)
        assert len(plan.operations) == 3
        assert all(o.payload and o.payload["colorId"] == course.color for o in plan.operations)
        assert all(r.status == "success" for r in execute(reopened, provider, plan))
        assert not preview(reopened, provider).operations
        content, count = export_calendar(reopened, datetime(2026, 8, 1, tzinfo=UTC))
        assert count == 3 and "BEGIN:VALARM" in content
    finally:
        reopened.close()
        provider.close()


def test_changed_source_preserves_edits_and_removed_sessions(workspace) -> None:
    store, course = workspace
    run_review(store)
    old = store.items()[0]
    store.save_item(revise(old, review_status="removed"), old.revision)
    import_text(store, course, "Lecture times: T R 14:30-16:15")
    output = run_review(store, source="version 2")
    assert "RETAIN existing class" in output and "Nothing new to save" in output and "Save 0 new" not in output
    assert len(store.items()) == 3 and store.item(old.id).review_status == "removed"


def test_stale_batch_rolls_back(workspace) -> None:
    store, course = workspace
    proposal = store.meeting_proposals(course.id)[0]
    drafts = expand_meetings(proposal, course, (1,), "13:00", "14:00", date(2026, 9, 1), date(2026, 9, 8), set())
    approved = tuple(replace(confirm(i, course), revision=1) for i in drafts)
    store.update_course(replace(course, name="Changed"), course)
    with pytest.raises(StaleState):
        store.save_meetings(proposal, approved, [], course)
    assert not store.items() and store.meeting_proposals(course.id)


def test_old_database_migration_and_reimport_backfills_meetings(workspace, tmp_path: Path) -> None:
    store, course = workspace
    source = store.meeting_proposals(course.id)[0].source_id
    store.db.execute("DROP TABLE meeting_proposals")
    store.db.execute("PRAGMA user_version=1")
    store.db.commit()
    reopened = Store(tmp_path / "work.sqlite3")
    try:
        imported = import_text(reopened, course, "Lecture times: T TR 13:30-15:15\nOffice hours: Wed 09:00-10:00")
        assert imported.id == source and imported.version == 1
        assert len(reopened.meeting_proposals(course.id)) == 1
        assert not reopened.candidates(course.id)
    finally:
        reopened.close()


def test_partial_batch_error_rolls_back_all_sessions(workspace) -> None:
    store, course = workspace
    proposal = store.meeting_proposals(course.id)[0]
    drafts = expand_meetings(proposal, course, (1,), "13:00", "14:00", date(2026, 9, 1), date(2026, 9, 8), set())
    approved = replace(confirm(drafts[0], course), revision=1)
    with pytest.raises(ValueError, match="confirmed class"):
        store.save_meetings(proposal, (approved, drafts[1]), [], course)
    assert not store.items() and store.meeting_proposals(course.id)


def test_dated_rows_only_and_explicit_row_times_win(workspace) -> None:
    store, course = workspace
    source = store.meeting_proposals(course.id)[0].source_id
    proposal = extract_meetings(
        [
            Page(
                "Lecture times: Tuesday Thursday 13:30-15:15\nClass schedule\nTue September 1 | Introduction | 14:00-16:00\nSeptember 8 | Methods"
            )
        ],
        course.id,
        source,
        2026,
    )
    assert proposal and proposal.dated
    items = expand_meetings(proposal, course, (1, 3), "13:30", "15:15", date(2026, 9, 1), date(2026, 9, 10), set())
    # The row times win; Thu Sep 3 has no row, so it is filled from the weekly pattern with a warning (#146).
    assert [(i.day, i.start, i.end) for i in items] == [
        ("2026-09-01", "14:00", "16:00"),
        ("2026-09-03", "13:30", "15:15"),
        ("2026-09-08", "13:30", "15:15"),
    ]
    assert any("no row in the dated schedule" in w for w in proposal.warnings)


def test_deadline_only_schedule_does_not_become_class(workspace) -> None:
    store, course = workspace
    source = store.meeting_proposals(course.id)[0].source_id
    proposal = extract_meetings(
        [
            Page(
                "Lecture times: T R 13:00-14:00\nSchedule\nOctober 1 | Homework 1 due\nOctober 3 | Submit project\nOctober 5 | Final exam"
            )
        ],
        course.id,
        source,
        2026,
    )
    assert proposal and not proposal.dated and not proposal.sessions


def test_exclusion_typo_and_incomplete_class_time_cannot_be_confirmed(workspace) -> None:
    store, course = workspace
    proposal = store.meeting_proposals(course.id)[0]
    with pytest.raises(ValueError, match="within the confirmed semester"):
        expand_meetings(proposal, course, (1, 3), "13:30", "15:15", date(2026, 9, 1), date(2026, 9, 10), {"2025-09-03"})
    item = expand_meetings(proposal, course, (1,), "13:30", "15:15", date(2026, 9, 1), date(2026, 9, 1), set())[0]
    with pytest.raises(ValueError, match="explicit start and end"):
        confirm(replace(item, end=None), course)


def test_discard_schedule_and_reimport_do_not_reopen_it(workspace) -> None:
    store, course = workspace
    run_plain(
        store,
        [
            Pick("Review"),
            Pick("Class meetings"),
            Pick("Discard a class"),
            Pick("Pasted announcement"),
            "yes",
            Pick("Quit"),
        ],
    )
    assert not store.meeting_proposals(course.id) and not store.items()
    import_text(store, course, "Lecture times: T TR 13:30-15:15\nOffice hours: Wed 09:00-10:00")
    assert not store.meeting_proposals(course.id)


def test_repeat_deadline_only_import_does_not_rerun_ocr(workspace, tmp_path: Path, monkeypatch) -> None:
    store, course = workspace
    path = tmp_path / "deadline.txt"
    path.write_text("Report due September 1, 2026", encoding="utf-8")
    original = import_file(store, course, path)

    def unexpected(path, progress=None):
        raise AssertionError("An already scanned source must not be decoded again")

    monkeypatch.setattr("syllabus_app.application.read_file", unexpected)
    assert import_file(store, course, path) == original
    assert len(store.candidates(course.id)) == 1


def test_past_classes_appear_in_week_but_are_not_overdue_deadlines(workspace) -> None:
    store, course = workspace
    run_review(store)
    view = weekly_view(store, datetime(2026, 10, 1, tzinfo=UTC), course.timezone, date(2026, 9, 1))
    assert len(view.week) == 1 and not view.overdue
