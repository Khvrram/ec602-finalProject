"""Removing everything from one course in one step: exact preview, one transaction, undo, and Sync follow-up."""

from contextlib import closing
from dataclasses import replace
from datetime import date

import pytest

from plain import Pick, Script
from syllabus_app.application import add_manual, import_text, merge_candidate
from syllabus_app.domain import Course, confirm
from syllabus_app.meetings import expand_meetings
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import StaleState, Store
from syllabus_app.sync import execute, preview, select_target
from syllabus_app.terminal import Terminal
from test_tui import choose, wait_prompt
from test_tui_actions import drive, open_store, said

FIRST = (
    "Lectures: Tue Thu 13:00-14:00\nFinal exam December 15, 2026\nMidterm exam October 20, 2026\n"
    "Homework 1 due September 20, 2026\nProject proposal due October 5, 2026"
)
SECOND = "Lectures: Mon Wed 10:00-11:00\nQuiz 1 on November 3, 2026\nPaper due November 20, 2026"
COURSES, MORE = Pick("Courses"), Pick("More course actions")
REMOVE_ALL = Pick("Remove everything from this course")
SYNC, QUIT = Pick("Sync"), Pick("Quit")
CLASSES = ["Class", "Class", "Final exam", "Homework 1", "Midterm exam"]
SUMMARY = (
    "2 syllabi, 2 class sessions, 2 exams, 2 deadlines and assignments, 1 other item, "
    "2 pending suggestions, 1 open class schedule"
)


def confirmed(store, course, item_id):
    item = store.item(item_id)
    store.save_item(confirm(item, course), item.revision)
    return store.item(item_id)


def build(tmp_path, store):
    """EC791 with two syllabi: 7 live items (5 sent to the simulated calendar, 2 only local), 2 pending suggestions
    and 1 open class schedule. Another course has one event that must never be touched."""
    course = Course.create("EC791", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    first, second = import_text(store, course, FIRST, "first.txt"), import_text(store, course, SECOND, "second.txt")
    wanted = {c.title: c for c in store.candidates(course.id)}
    for title in ("Final exam", "Midterm exam", "Homework 1"):
        store.decide_candidate(wanted[title], wanted[title])
    merge_candidate(store, wanted["Paper"], store.item(wanted["Homework 1"].id), False)  # shared by both syllabi
    ids = {title: wanted[title].id for title in ("Final exam", "Midterm exam", "Homework 1")}
    for item_id in ids.values():
        confirmed(store, course, item_id)
    proposal = next(p for p in store.meeting_proposals(course.id) if p.source_id == first.id)
    pattern = proposal.patterns[0]
    sessions = expand_meetings(
        proposal, course, pattern.weekdays, pattern.start, pattern.end, date(2026, 9, 1), date(2026, 9, 3), set()
    )
    store.save_meetings(
        proposal, tuple(replace(confirm(i, course), revision=1) for i in sessions), store.items(course.id), course
    )
    other = Course.create("KEEP", "Fall", 2026, "UTC")
    store.add_course(other)
    kept = add_manual(store, other, "Keep me", "2026-12-20", reviewed=True)
    provider = SimulatedProvider(tmp_path / "simulation.sqlite3")
    target = select_target(store, provider, "primary")
    assert all(r.status == "success" for r in execute(store, provider, preview(store, provider)))
    add_manual(store, course, "Study group", "2026-10-01", "18:00", kind="other", reviewed=True)  # never sent
    add_manual(store, course, "Lab report", "2026-10-02", reviewed=False)  # a manual draft, never sent
    return course, first, second, kept, provider, target


@pytest.fixture
def scene(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course, first, second, kept, provider, target = build(tmp_path, store)
        yield store, course, first, second, kept, provider, target
        provider.close()


def live(store, course):
    return [i for i in store.items(course.id) if i.review_status != "removed"]


def snapshot(store):
    rows = (
        "SELECT id,decision FROM candidates",
        "SELECT source_id FROM removed_sources",
        "SELECT * FROM meeting_proposals",
    )
    return (
        {i.id: (i.revision, i.review_status) for i in store.items()},
        store.mappings(),
        [store.db.execute(q).fetchall() for q in rows],
    )


def titles_on(provider, target):
    return sorted(e.payload["summary"] for e in provider.app_events(target))


def test_preview_counts_are_exact(scene):
    store, course, first, second, kept, provider, target = scene
    plan = store.preview_course_emptying(course.id)
    assert Terminal.emptying_summary(plan) == SUMMARY
    assert {s.id for s in plan.sources} == {first.id, second.id}
    assert len(plan.items) == 7 and len(plan.candidates) == 2 and plan.open_schedules == 1
    from syllabus_app.work_rules import with_events

    assert len(with_events(store, plan.items)) == 5 and len(with_events(store, plan.items, target.key)) == 5
    assert len(titles_on(provider, target)) == 6  # five of EC791 plus the other course's one


def test_round_trip_removes_synced_local_manual_and_merged_work_and_each_syllabus_restores(scene):
    store, course, first, second, kept, provider, target = scene
    plan = store.preview_course_emptying(course.id)
    store.empty_course(plan)
    assert live(store, course) == [] and store.candidates(course.id) == []
    assert store.meeting_proposals(course.id) == [] and store.imported_sources(course.id) == []
    assert store.source_removed(first.id) and store.source_removed(second.id)
    assert {c.id for c in store.courses()} == {course.id, kept.course_id} and store.setting("course") == course.id
    assert store.item(kept.id) == kept
    assert all(store.mapping(i.id, target.key) for i in plan.items if i.title in {"Final exam", "Midterm exam"})
    assert len(titles_on(provider, target)) == 6  # removing locally deletes nothing from the calendar
    again = store.preview_course_emptying(course.id)
    assert again.empty  # nothing is left, and a second run has nothing to remove

    back = store.preview_source_restore(first.id)  # per-syllabus undo, exactly as after "Remove this syllabus"
    assert sorted(i.title for i in back.items) == CLASSES
    assert [c.title for c in back.candidates] == ["Project proposal"] and not back.reopen_schedule
    store.restore_source(back)
    assert sorted(i.title for i in live(store, course)) == CLASSES
    assert all(i.review_status == "draft" for i in live(store, course))
    other_back = store.preview_source_restore(second.id)
    assert [c.title for c in other_back.candidates] == ["Quiz 1"] and other_back.reopen_schedule
    assert other_back.items == ()  # the item both syllabi share already came back with the first one
    store.restore_source(other_back)
    assert len(store.meeting_proposals(course.id)) == 1
    manual = {i.title: i for i in store.items(course.id) if i.title in {"Study group", "Lab report"}}
    assert all(i.review_status == "removed" for i in manual.values())  # manual work returns from Removed work


def test_stale_preview_is_rejected_and_changes_nothing(scene):
    store, course, *_ = scene
    plan = store.preview_course_emptying(course.id)
    add_manual(store, course, "Late addition", "2026-12-01", reviewed=True)
    before = snapshot(store)
    with pytest.raises(StaleState, match="changed"):
        store.empty_course(plan)
    assert snapshot(store) == before and not store.source_removed(plan.sources[0].id)
    assert store.preview_course_emptying(course.id).items != plan.items


def test_a_course_with_nothing_in_it_says_so_in_both_places(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("EMPTY", "Fall", 2026, "UTC")
        store.add_course(course)
        store.set_setting("course", course.id)
        assert store.preview_course_emptying(course.id).empty
        script = Script([COURSES, MORE, REMOVE_ALL, QUIT])
        Terminal(store, read=script.read, write=script.write).run()
        script.assert_consumed()
        assert "EMPTY has nothing to remove" in script.text and "Nothing was changed." in script.text


def run(store, provider, answers):
    script = Script(answers)
    Terminal(store, provider, read=script.read, write=script.write).run()
    script.assert_consumed()
    return script.text


def test_plain_enter_keeps_everything_and_says_so(scene):
    store, course, first, second, kept, provider, target = scene
    before = snapshot(store)
    out = run(store, provider, [COURSES, MORE, REMOVE_ALL, "", QUIT])
    assert "REMOVE EVERYTHING FROM EC791" in out and SUMMARY in out and "5 of them are on" in out
    assert "Kept — nothing was removed." in out
    assert snapshot(store) == before and not store.source_removed(first.id)
    out = run(store, provider, [COURSES, MORE, REMOVE_ALL, "no", QUIT])
    assert "Kept — nothing was removed." in out and len(live(store, course)) == 7


def test_plain_yes_removes_then_follow_up_opens_the_sync_preview_that_defaults_to_not_sending(scene):
    store, course, first, second, kept, provider, target = scene
    out = run(store, provider, [COURSES, MORE, REMOVE_ALL, "yes", "", "", QUIT])  # Enter opens Sync; Enter declines it
    assert f"Removed from EC791: {SUMMARY}. 5 of them are on" in out
    assert "Restore a removed syllabus" in out and "Removed work" in out
    assert "Delete their 5 events from" in out and out.count("  DELETE:") == 5
    assert "Cancelled — nothing was sent to the calendar." in out
    assert live(store, course) == [] and len(titles_on(provider, target)) == 6  # nothing left Google unapproved
    out = run(store, provider, [SYNC, "yes", QUIT])
    assert "Sync finished: 5 of 5 changes succeeded." in out
    assert titles_on(provider, target) == ["[KEEP] Keep me"]  # only the other course's event remains


def test_plain_skipping_the_follow_up_says_when_the_events_go(scene):
    store, course, first, second, kept, provider, target = scene
    out = run(store, provider, [COURSES, MORE, REMOVE_ALL, "y", "no", QUIT])
    assert "The next Sync will propose deleting these 5 events." in out and "  DELETE:" not in out
    assert len(titles_on(provider, target)) == 6
    out = run(store, provider, [SYNC, "yes", QUIT])
    assert out.count("  DELETE:") == 5 and titles_on(provider, target) == ["[KEEP] Keep me"]


def test_plain_without_a_calendar_has_no_follow_up_but_names_the_next_sync(scene):
    store, course, *_ = scene
    out = run(store, None, [COURSES, MORE, REMOVE_ALL, "yes", QUIT])
    assert "The next Sync will propose deleting these 5 events." in out and "Delete their" not in out


def test_plain_local_only_course_has_nothing_to_delete_from_google(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("LOCAL", "Fall", 2026, "UTC")
        store.add_course(course)
        store.set_setting("course", course.id)
        add_manual(store, course, "Only here", "2026-12-01", reviewed=True)
        out = run(store, None, [COURSES, MORE, REMOVE_ALL, "yes", QUIT])
        assert "Removed from LOCAL: 1 other item" not in out and "Removed from LOCAL: 1 deadline or assignment" in out
        assert "None of the removed work was sent to Google, so Sync has nothing to delete." in out


def go_to_remove_all(app, pilot):
    async def steps():
        await choose(app, pilot, "Courses")
        await wait_prompt(app, pilot, "Courses")
        await choose(app, pilot, "More course actions")
        await wait_prompt(app, pilot, "More course actions")
        await choose(app, pilot, "Remove everything from this course")

    return steps()


def test_tui_enter_keeps_then_explicit_remove_then_sync_preview_deletes_only_the_courses_events(tmp_path):
    with open_store(tmp_path) as store:
        course, first, second, kept, provider, target = build(tmp_path, store)
        provider.close()
        before = snapshot(store)

    async def journey(app, pilot):
        await go_to_remove_all(app, pilot)
        request = await wait_prompt(app, pilot, "Remove everything from EC791")
        assert request.prompt.options == ("Remove everything from EC791", "Keep everything")
        assert request.prompt.selected == 1  # Keep everything is highlighted
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Kept — nothing was removed.")
        with open_store(tmp_path) as store:
            assert snapshot(store) == before
        await go_to_remove_all(app, pilot)
        await wait_prompt(app, pilot, "Remove everything from EC791")
        await choose(app, pilot, "Remove everything from EC791")
        request = await wait_prompt(app, pilot, "Delete their 5 events")
        assert request.prompt.selected == 0
        assert said(app, f"Removed from EC791: {SUMMARY}. 5 of them are on")
        await pilot.press("enter")  # Enter opens the Sync preview
        request = await wait_prompt(app, pilot, "5 delete")
        assert request.prompt.kind == "review" and request.prompt.selected == 1  # and does not send
        assert str(request.prompt.body).count("  DELETE:") == 5
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Cancelled — nothing was sent to the calendar.")
        with closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
            assert len(provider.app_events(provider.calendars()[0])) == 6
        await choose(app, pilot, "Sync changes")
        await wait_prompt(app, pilot, "5 delete")
        assert await pilot.click("#submit")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Sync finished: 5 of 5 changes succeeded.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store, closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
        assert [e.payload["summary"] for e in provider.app_events(provider.calendars()[0])] == ["[KEEP] Keep me"]
        assert store.item(next(i for i in store.items() if i.title == "Keep me").id).review_status == "confirmed"


def test_tui_skipping_the_follow_up_prints_the_next_sync_note(tmp_path):
    with open_store(tmp_path) as store:
        build(tmp_path, store)[4].close()

    async def journey(app, pilot):
        await go_to_remove_all(app, pilot)
        await wait_prompt(app, pilot, "Remove everything from EC791")
        await choose(app, pilot, "Remove everything from EC791")
        await wait_prompt(app, pilot, "Delete their 5 events")
        await choose(app, pilot, "Not now")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "The next Sync will propose deleting these 5 events.")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store, closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider:
        assert len(provider.app_events(provider.calendars()[0])) == 6
        assert not [i for i in store.items() if i.title == "Final exam" and i.review_status != "removed"]
