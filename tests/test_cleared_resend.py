"""After Clear, confirmed work is not re-sent silently: Sync says so and offers to send it again (#157)."""

from contextlib import closing
from dataclasses import replace
from datetime import date

import pytest

from plain import Pick, run_plain
from syllabus_app.application import add_manual
from syllabus_app.calendar_clear import execute_clear, preview_clear
from syllabus_app.domain import Course, confirm
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import cleared_items, execute, preview, select_target, send_cleared_again
from test_tui import choose, wait_prompt
from test_tui_actions import drive, open_store, said


def sent_then_cleared(store, provider, course, title="Report"):
    draft = add_manual(store, course, title, "2026-12-09", "15:00")
    item = confirm(draft, course)
    store.save_item(item, draft.revision)
    assert all(r.status == "success" for r in execute(store, provider, preview(store, provider)))
    target = provider.calendars()[0]
    execute_clear(store, provider, preview_clear(store, provider, date(2026, 12, 31)))
    assert not provider.app_events(target)
    return item, target


@pytest.fixture
def ws(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    provider = SimulatedProvider(tmp_path / "remote.sqlite3")
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    select_target(store, provider, "primary")
    yield store, provider, course
    provider.close()
    store.close()


def test_helpers_list_cleared_items_and_rearm_them_for_a_normal_create(ws):
    store, provider, course = ws
    item, target = sent_then_cleared(store, provider, course)
    assert not preview(store, provider).operations  # still not re-sent on its own
    assert [i.id for i in cleared_items(store, target)] == [item.id]
    assert send_cleared_again(store, target, cleared_items(store, target)) == 1
    assert not cleared_items(store, target)
    plan = preview(store, provider)
    assert [(op.kind, op.item_id) for op in plan.operations] == [("create", item.id)]
    assert all(r.status == "success" for r in execute(store, provider, plan))
    assert len(provider.app_events(target)) == 1 and not preview(store, provider).operations


def test_a_changed_item_is_not_listed_as_cleared(ws):
    store, provider, course = ws
    item, target = sent_then_cleared(store, provider, course)
    assert [i.title for i in cleared_items(store, target)] == ["Report"]
    store.save_item(replace(item, title="Report v2", revision=item.revision + 1), item.revision)
    assert not cleared_items(store, target)


def test_plain_sync_reports_cleared_items_and_enter_leaves_them_cleared(ws):
    store, provider, course = ws
    _, target = sent_then_cleared(store, provider, course)
    out = run_plain(store, [Pick("Sync"), "", Pick("Quit")], provider)
    assert "1 confirmed item(s) were cleared from this calendar earlier and are not sent again" in out
    assert "Left cleared" in out and "No approved changes." in out
    assert not provider.app_events(target)


def test_plain_send_cleared_items_again_then_normal_preview_and_approve(ws):
    store, provider, course = ws
    _, target = sent_then_cleared(store, provider, course)
    out = run_plain(store, [Pick("Sync"), "yes", "", Pick("Quit")], provider)
    assert "will appear as new events in the preview below" in out and "TOTAL: 1 create" in out
    assert "Sync finished: 1 of 1 changes succeeded" in out
    assert len(provider.app_events(target)) == 1


def test_tui_offers_send_cleared_items_again(tmp_path):
    course = Course.create("DEMO", "Fall", 2026, "America/New_York")
    with (
        closing(Store(tmp_path / "work.sqlite3")) as store,
        closing(SimulatedProvider(tmp_path / "simulation.sqlite3")) as provider,
    ):
        store.add_course(course)
        store.set_setting("course", course.id)
        select_target(store, provider, "primary")
        sent_then_cleared(store, provider, course)

    async def journey(app, pilot):
        await choose(app, pilot, "Sync changes")
        request = await wait_prompt(app, pilot, "Send the cleared items again")
        assert request.prompt.options == ("Send cleared items again", "Leave them cleared")
        assert request.prompt.selected == 1  # Enter leaves them cleared
        await pilot.press("up", "enter")
        await wait_prompt(app, pilot, "1 create")  # the normal preview and approval follow
        assert said(app, "1 confirmed item(s) were cleared from this calendar earlier")
        await pilot.press("enter")
        await wait_prompt(app, pilot, home=True)
        assert said(app, "Sync finished: 1 of 1 changes succeeded")

    drive(tmp_path, journey)
    with open_store(tmp_path) as store:
        assert store.items()
