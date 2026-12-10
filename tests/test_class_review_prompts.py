"""Class-meeting review prompts: Enter-defaults, acknowledgements and range validation (#52, #74, #105)."""

import pytest

from syllabus_app.application import import_text
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal

MEETINGS = "Lecture times: T TR 13:30-15:15\nOffice hours: Wed 09:00-10:00"


def run(store: Store, answers: list[str]) -> str:
    output: list[str] = []
    entries = iter(answers)

    def read(prompt: str) -> str:
        output.append(prompt)
        return next(entries)
    Terminal(store, read=read, write=output.append).run()
    assert next(entries, None) is None, "unused answers"
    return "\n".join(output)


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    import_text(store, course, MEETINGS)
    yield store, course
    store.close()


def class_review(store, *tail, start="2026-09-01", end="2026-09-10"):
    return run(store, ["3", "5", "1", start, end, "2026-09-03", "15", "", "", "", *tail, "8"])


def test_class_sessions_save_prompt_defaults_to_saving_and_no_is_acknowledged(ws):
    store, _ = ws
    out = class_review(store, "n")
    assert not store.items() and "Class sessions not saved — nothing was changed." in out
    out = class_review(store, "")
    assert len(store.items()) == 3 and "Saved 3 class sessions (3 confirmed locally)." in out
    assert "Nothing was sent; choose Sync to send them" in out
    out = class_review(store)  # Reviewed again: every date exists, so nothing is asked or "saved".
    assert "Nothing new to save: all 3 dates already have classes. Nothing was changed." in out
    assert "Class sessions saved" not in out


def test_discard_class_schedule_enter_discards_and_no_keeps(ws):
    store, course = ws
    out = run(store, ["3", "5", "2", "1", "n", "8"])
    assert store.meeting_proposals(course.id) and "Schedule proposal kept — nothing was discarded." in out
    out = run(store, ["3", "5", "2", "1", "", "8"])
    assert not store.meeting_proposals(course.id) and "Discarded the class schedule proposal." in out


def test_semester_range_is_validated_inside_the_end_date_prompt(ws):
    store, _ = ws
    out = run(store, ["3", "5", "1", "2026-05-01", "2026-01-12", "2026-09-01", "2026-09-10", "2026-09-03",
                      "15", "", "", "", "n", "8"])
    assert "Semester end 2026-01-12 is before the start 2026-05-01" in out
    out = run(store, ["3", "5", "1", "2026-05-01", "2027-09-01", "2026-09-10", "2026-09-03", "15", "", "", "", "n", "8"])
    assert "more than 371 days after the start 2026-05-01" in out and "Could not complete that step" not in out
