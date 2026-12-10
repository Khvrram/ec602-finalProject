"""Class-meeting review: Enter-defaults, acknowledgements, range validation, prompt order, DST dates (#52, #74, #105)."""

from contextlib import closing

import pytest

from plain import Pick, run_plain
from syllabus_app.application import import_text
from syllabus_app.domain import Course
from syllabus_app.store import Store

MEETINGS = "Lecture times: T TR 13:30-15:15\nOffice hours: Wed 09:00-10:00"
DATED = "Course schedule\n2026-09-01 | Intro | 13:00-14:00\n2026-09-03 | Basics | 13:00-14:00\n2026-09-08 | Loops | 13:00-14:00"
DATED_NO_TIMES = "Lecture: TR 2:00-3:15 pm\nCourse Schedule\n# Date Topic\n1 9/3 Intro\n2 9/8 Basics\n3 9/10 Loops"


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    import_text(store, course, MEETINGS)
    yield store, course
    store.close()


def open_review(*answers):
    return [Pick("Review"), Pick("Class meetings"), Pick("Pasted announcement"), *answers, Pick("Quit")]


def weekly(start="2026-09-01", end="2026-09-10", *tail):
    """The weekly-fallback prompts in order: dates, holidays, weekdays, start, end (defaults), reminder."""
    return open_review(start, end, "2026-09-03", "", "", "", "15", *tail)


def test_class_sessions_save_prompt_defaults_to_saving_and_no_is_acknowledged(ws):
    store, _ = ws
    out = run_plain(store, weekly("2026-09-01", "2026-09-10", "n"))
    assert not store.items() and "Class sessions not saved — nothing was changed." in out
    out = run_plain(store, weekly("2026-09-01", "2026-09-10", ""))
    assert len(store.items()) == 3 and "Saved 3 class sessions (3 confirmed locally)." in out
    assert "Nothing was sent; choose Sync to send them" in out
    out = run_plain(store, weekly())  # Reviewed again: every date exists, so nothing is asked or "saved".
    assert "Nothing new to save: all 3 dates already have classes. Nothing was changed." in out
    assert "Class sessions saved" not in out


def test_discard_class_schedule_enter_discards_and_no_keeps(ws):
    store, course = ws
    discard = [Pick("Review"), Pick("Class meetings"), Pick("Discard a class"), Pick("Pasted announcement")]
    out = run_plain(store, [*discard, "n", Pick("Quit")])
    assert store.meeting_proposals(course.id) and "Schedule proposal kept — nothing was discarded." in out
    out = run_plain(store, [*discard, "", Pick("Quit")])
    assert not store.meeting_proposals(course.id) and "Discarded the class schedule proposal." in out


def test_semester_range_is_validated_inside_the_end_date_prompt(ws):
    store, _ = ws
    out = run_plain(
        store, open_review("2026-05-01", "2026-01-12", "2026-09-01", "2026-09-10", "2026-09-03", "", "", "", "15", "n")
    )
    assert "Semester end 2026-01-12 is before the start 2026-05-01" in out
    out = run_plain(store, open_review("2026-05-01", "2027-09-01", "2026-09-10", "2026-09-03", "", "", "", "15", "n"))
    assert "more than 371 days after the start 2026-05-01" in out and "Could not complete that step" not in out


def test_reminder_is_asked_after_the_weekdays_and_times(ws):
    store, _ = ws
    out = run_plain(store, weekly("2026-09-01", "2026-09-10", "n"))
    prompts = [line for line in out.splitlines() if line.startswith(("Confirm", "Class reminder"))]
    order = [
        next(i for i, p in enumerate(prompts) if p.startswith(label))
        for label in (
            "Confirm semester start",
            "Confirm semester end",
            "Confirm extra holidays",
            "Confirm weekdays",
            "Confirm class start",
            "Confirm class end",
            "Class reminder",
        )
    ]
    assert order == sorted(order)


def test_back_steps_to_the_previous_prompt_and_keeps_its_answer(ws):
    store, _ = ws
    # /back at the holidays prompt re-asks the semester end with the answer already given as its default.
    out = run_plain(store, open_review("2026-09-01", "2026-09-10", "/back", "", "2026-09-03", "", "", "", "15", "n"))
    assert out.count("Confirm semester end (inclusive YYYY-MM-DD) [2026-09-10]: ") == 1
    assert "Class sessions not saved" in out and not store.items()
    # /back at the very first prompt leaves the review for the Review menu; /back there reaches the main menu.
    out = run_plain(
        store, [Pick("Review"), Pick("Class meetings"), Pick("Pasted announcement"), "/back", "/back", Pick("Quit")]
    )
    assert "Back at the Review menu." in out
    assert "Cancelled. Previously saved work is preserved." in out and not store.items()


def test_a_daylight_saving_gap_names_the_date_and_enter_skips_only_that_date(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Spring", 2027, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        import_text(store, course, "Lecture times: Sun 02:30-03:30")
        out = run_plain(store, open_review("2027-03-07", "2027-03-21", "-", "", "", "", "15", "", ""))
        assert "The class on 2027-03-14 at 02:30-03:30 cannot be scheduled" in out
        assert "does not exist because of daylight saving time" in out
        assert "Skipping 2027-03-14" in out
        assert [i.day for i in store.items()] == ["2027-03-07", "2027-03-21"]


def test_declining_the_daylight_saving_skip_stops_without_saving(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Spring", 2027, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        import_text(store, course, "Lecture times: Sun 02:30-03:30")
        out = run_plain(store, open_review("2027-03-07", "2027-03-21", "-", "", "", "", "15", "no"))
        assert "Class review stopped — nothing was saved." in out and not store.items()
        assert "Could not complete that step" not in out and store.meeting_proposals(course.id)


def test_dated_rows_skip_the_weekday_and_time_prompts_and_report_dropped_rows(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        import_text(store, course, DATED)
        out = run_plain(store, open_review("2026-09-01", "2026-09-05", "2026-09-03", "15", ""))
        assert "Confirm weekdays" not in out and "Confirm class start" not in out
        assert "Not added: 1 dated row(s) fall outside 2026-09-01 to 2026-09-05 and 1 inside it were excluded" in out
        assert [i.day for i in store.items()] == ["2026-09-01"]


def test_dated_rows_without_their_own_times_still_ask_for_the_class_times_but_not_weekdays(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        import_text(store, course, DATED_NO_TIMES)
        out = run_plain(store, open_review("2026-09-01", "2026-12-20", "-", "", "", "15", ""))
        assert "Confirm weekdays" not in out and "Confirm class start" in out
        assert [(i.day, i.start, i.end) for i in store.items()][0] == ("2026-09-03", "14:00", "15:15")
