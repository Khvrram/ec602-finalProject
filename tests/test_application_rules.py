"""Local workflow rules: merges, weekly review, pasted-text identity."""

from contextlib import closing
from datetime import UTC, date, datetime

import pytest

from plain import Pick, run_plain
from syllabus_app.application import add_manual, import_text, merge_candidate, weekly_view
from syllabus_app.domain import Course, revise
from syllabus_app.store import Store


@pytest.fixture
def workspace(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def undated_candidate(store, course, title="Project proposal"):
    import_text(store, course, f"{title} date will be announced later.")
    candidates = store.candidates(course.id)
    assert candidates and candidates[0].day is None
    return candidates[0]


def test_accepting_an_undated_proposal_keeps_the_saved_date(workspace):
    store, course = workspace
    saved = add_manual(store, course, "Project proposal", "2026-12-30", "09:00", "10:00", reviewed=True)
    candidate = undated_candidate(store, course)
    merged = merge_candidate(store, candidate, saved, True)
    assert (merged.day, merged.start, merged.end, merged.date_status) == ("2026-12-30", "09:00", "10:00", "resolved")
    assert merged.all_day is False and len(merged.evidence) == 2


def test_accepting_a_dated_proposal_records_the_replaced_date(workspace):
    store, course = workspace
    saved = add_manual(store, course, "Quiz 5", "2026-12-30", "09:00", reviewed=True)
    import_text(store, course, "Quiz 5 due January 12, 2027 at 10:00.")
    candidate = store.candidates(course.id)[0]
    merged = merge_candidate(store, candidate, saved, True)
    assert (merged.day, merged.start) == ("2027-01-12", "10:00")
    assert any("2026-12-30 09:00" in e.inference for e in merged.evidence)


def test_plain_merge_hides_the_date_option_for_undated_proposals(workspace):
    store, course = workspace
    saved = add_manual(store, course, "Project proposal", "2026-12-30", "09:00", "10:00", reviewed=True)
    undated_candidate(store, course)
    # Review > Import proposals > first > Match to existing > saved item > keep-my-fields > yes
    transcript = run_plain(
        store,
        [
            Pick("Review"),
            Pick("Import proposals"),
            Pick("Project"),
            Pick("Match to existing work"),
            Pick("Project proposal"),
            Pick("Keep my"),
            "yes",
            Pick("Quit"),
        ],
    )
    assert "Accept proposed date/time" not in transcript
    item = store.item(saved.id)
    assert (item.day, item.start, item.end, item.review_status) == ("2026-12-30", "09:00", "10:00", "draft")
    assert len(item.evidence) == 2


# --- Pasted text identity (#95) ---

ANNOUNCEMENT = "Quiz 5 due January 12, 2027 at 09:00.\nBring a calculator."


@pytest.mark.parametrize(
    "variant",
    [
        ANNOUNCEMENT + "\n",
        "\n\n" + ANNOUNCEMENT,
        ANNOUNCEMENT.replace("\n", "\r\n"),
        ANNOUNCEMENT.replace("\n", "\r"),
        ANNOUNCEMENT.replace(" ", "  "),
        "  " + ANNOUNCEMENT + "   \n\n",
        ANNOUNCEMENT.replace("\n", " \t\n"),
    ],
)
def test_same_announcement_with_different_whitespace_is_not_imported_twice(workspace, variant):
    store, course = workspace
    first = import_text(store, course, ANNOUNCEMENT)
    again = import_text(store, course, variant)
    assert again.id == first.id and again.version == first.version
    assert len(store.candidates(course.id)) == 1
    assert len(store.imported_sources(course.id)) == 1


def test_genuinely_different_text_is_a_new_source(workspace):
    store, course = workspace
    first = import_text(store, course, ANNOUNCEMENT)
    second = import_text(store, course, ANNOUNCEMENT.replace("January 12", "January 13"))
    assert second.id != first.id and len(store.imported_sources(course.id)) == 2


# --- Weekly review (#87) ---


def week_at(store, moment, day="2026-12-14"):
    return weekly_view(store, moment, "America/New_York", date.fromisoformat(day))


def test_exam_in_progress_is_not_overdue_until_after_its_end(workspace):
    store, course = workspace
    exam = add_manual(store, course, "Final exam", "2026-12-15", "15:00", "17:00", "exam", reviewed=True)

    def at(hour, minute=0):
        return datetime(2026, 12, 15, hour + 5, minute, tzinfo=UTC)  # New York is UTC-5

    assert exam not in week_at(store, at(15)).overdue
    assert exam not in week_at(store, at(16)).overdue
    assert exam not in week_at(store, at(17)).overdue  # Exactly at the end: strict comparison.
    assert exam in week_at(store, at(17, 1)).overdue


def test_special_dates_and_classes_are_never_overdue(workspace):
    store, course = workspace
    holiday = add_manual(store, course, "Add/drop deadline", "2026-09-04", kind="other", reviewed=True)
    lecture = add_manual(store, course, "Lecture", "2026-09-03", "13:00", "14:00", "meeting", reviewed=True)
    task = add_manual(store, course, "Homework", "2026-09-04", reviewed=True)
    view = week_at(store, datetime(2026, 12, 10, tzinfo=UTC), "2026-09-03")
    assert view.overdue == (task,) and holiday in view.week and lecture in view.week


def test_past_dated_drafts_appear_in_needs_review_and_are_not_overdue(workspace):
    store, course = workspace
    imported = add_manual(store, course, "Midterm 1", "2026-10-20", "15:00", "16:00", "exam")
    assert imported.review_status == "draft" and imported.date_status == "needs_review"
    edited = add_manual(store, course, "Report", "2026-10-21", reviewed=True)
    store.save_item(revise(edited, title="Report v2"), edited.revision)
    view = week_at(store, datetime(2026, 12, 10, tzinfo=UTC), "2026-12-10")
    assert {i.title for i in view.needs_review} == {"Midterm 1", "Report v2"}
    assert not view.overdue and not view.needs_dates


def test_plain_weekly_review_lists_the_needs_review_bucket(workspace):
    store, course = workspace
    add_manual(store, course, "Midterm 1", "2026-10-20", "15:00", "16:00", "exam")
    # Weekly review: Enter keeps the zone, a week date, include done, no editing.
    transcript = run_plain(store, [Pick("Weekly review"), "", "2026-12-10", "", "no", Pick("Quit")])
    assert "Needs review" in transcript and "Midterm 1" in transcript
