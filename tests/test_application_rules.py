"""Local workflow rules: merges, weekly review, pasted-text identity."""

from contextlib import closing

import pytest

from syllabus_app.application import add_manual, import_text, merge_candidate
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal


@pytest.fixture
def workspace(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def run_plain(store, answers):
    output, entries = [], iter(answers)
    Terminal(store, None, read=lambda prompt: (output.append(prompt), next(entries))[1], write=output.append).run()
    return "\n".join(output)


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
    transcript = run_plain(store, ["3", "1", "1", "2", "1", "1", "yes", "8"])
    assert "Accept proposed date/time" not in transcript
    item = store.item(saved.id)
    assert (item.day, item.start, item.end, item.review_status) == ("2026-12-30", "09:00", "10:00", "draft")
    assert len(item.evidence) == 2
