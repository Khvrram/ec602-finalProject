"""Contract examples for reminders, selected weeks, and portable ICS snapshots."""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from plain import Pick, Script
from syllabus_app.application import add_manual, weekly_view
from syllabus_app.domain import Course, confirm, event_payload, revise
from syllabus_app.ics import export_calendar, save_calendar
from syllabus_app.store import Store
from syllabus_app.sync import Target
from syllabus_app.terminal import Terminal


@pytest.fixture
def state(tmp_path):
    store = Store(tmp_path / "work.sqlite3")
    course = Course.create("CS101", "Fall", 2026, "America/New_York")
    store.add_course(course)
    store.set_setting("course", course.id)
    yield store, course
    store.close()


def approved(store, course, title, day, start=None, **changes):
    item = add_manual(store, course, title, day, start)
    final = confirm(replace(item, **changes), course)
    store.save_item(final, item.revision)
    return final


@pytest.mark.parametrize(
    "day,calendar_zone,expected",
    [
        ("2026-03-09", "America/New_York", 900),
        ("2026-11-02", "America/New_York", 900),
        ("2026-12-10", "America/Los_Angeles", 1080),
        ("2026-12-10", "UTC", 600),
    ],
)
def test_date_only_previous_course_day_nine_am_accounts_for_calendar_zone(state, day, calendar_zone, expected):
    store, course = state
    item = approved(store, course, "Date only", day)
    payload = event_payload(item, course, calendar_zone)
    assert payload["reminders"]["overrides"] == [{"method": "popup", "minutes": expected}]
    assert payload["start"] == {"date": day}


def test_done_cancellation_off_and_restoration_keep_saved_preference(state):
    store, course = state
    item = approved(store, course, "Report", "2026-12-10", "18:00", reminder_minutes=60)
    done = confirm(revise(item, done=True), course)
    assert event_payload(done, course)["reminders"] == {"useDefault": False, "overrides": []}
    restored = confirm(revise(done, done=False), course)
    assert event_payload(restored, course)["reminders"]["overrides"][0]["minutes"] == 60
    off = confirm(revise(restored, reminder_minutes=-1), course)
    assert event_payload(off, course)["reminders"]["overrides"] == []


def test_impossible_cross_zone_alarm_requires_review_instead_of_being_clamped(state):
    store, course = state
    item = approved(store, course, "Midnight", "2026-12-10", reminder_minutes=0)
    with pytest.raises(ValueError, match="selected calendar"):
        event_payload(item, course, "Asia/Tokyo")


def test_selected_week_boundaries_overdue_timezone_done_and_undated(state):
    store, course = state
    prior = approved(store, course, "Sunday in course, Monday in UTC", "2026-12-06", "23:30")
    last = approved(store, course, "Last instant", "2026-12-13", "18:59")
    outside = approved(store, course, "Next week", "2026-12-13", "19:00")
    date_only = approved(store, course, "All day", "2026-12-06")
    done = approved(store, course, "Completed", "2026-12-08", done=True)
    undated = add_manual(store, course, "Unannounced")
    now = datetime(2026, 12, 7, 5, 0, tzinfo=UTC)
    view = weekly_view(store, now, "UTC", date(2026, 12, 10), False)
    assert (view.start, view.end) == (date(2026, 12, 7), date(2026, 12, 14))
    assert set(view.week) == {prior, last} and outside not in view.week and done not in view.week
    assert set(view.overdue) == {prior}  # All-day ends at exactly 05:00 UTC; overdue is strictly after.
    later = weekly_view(store, now.replace(second=1), "UTC", date(2026, 12, 10), False)
    assert set(later.overdue) == {prior, date_only}
    assert view.needs_dates == (undated,)
    future = weekly_view(store, now.replace(second=1), "UTC", date(2027, 1, 1))
    assert not future.week and set(future.overdue) == {prior, date_only}


def test_week_displays_failed_removed_work_from_all_targets_and_can_edit(state):
    store, course = state
    item = approved(store, course, "Report", "2026-12-08")
    removed = revise(item, review_status="removed")
    store.save_item(removed, item.revision)
    target = Target("google", "synthetic", "calendar", "Primary")
    store.save_mapping(item.id, target.key, {"pending": {"kind": "delete"}, "outcome": "retry: offline"}, None)
    view = weekly_view(store, datetime(2026, 12, 8, tzinfo=UTC), "UTC")
    assert not view.week and view.sync_failures[0].item == removed
    script = Script(["UTC", "2026-12-08", "no", "yes", Pick("Report"), Pick("Restore removed work"), "yes"])
    Terminal(store, read=script.read, write=script.write, now=lambda: datetime(2026, 12, 8, tzinfo=UTC)).week()
    script.assert_consumed()
    assert store.item(item.id).review_status == "draft"
    assert "retry: offline" in script.text


def test_ics_snapshot_dates_utc_uid_sequence_escaping_folding_and_alarms(state, tmp_path):
    store, course = state
    item = approved(
        store, course, "Résumé, review; " + "学" * 50, "2026-12-10", "18:00", tags=("group,one",), important=True
    )
    all_day = approved(store, course, "All-day", "2026-12-11")
    add_manual(store, course, "No date")
    add_manual(store, course, "Unconfirmed", "2026-12-10")
    content, count = export_calendar(store, datetime(2026, 12, 8, tzinfo=UTC))
    unfolded = content.replace("\r\n ", "")
    assert count == 2 and "Unconfirmed" not in content and "No date" not in content
    assert f"UID:{item.id}@syllabus-calendar.local" in unfolded and f"SEQUENCE:{item.revision}" in unfolded
    assert (
        "DTSTART;TZID=America/New_York:20261210T180000" in unfolded
        and "DTEND;TZID=America/New_York:20261210T181500" in unfolded
    )
    assert "TZID:America/New_York" in unfolded and "BEGIN:VTIMEZONE" in unfolded
    assert "DTSTART;VALUE=DATE:20261211" in unfolded and "DTEND;VALUE=DATE:20261212" in unfolded
    assert "TRIGGER:-PT1440M" in unfolded  # Timed work: 24 hours before its start.
    assert "TRIGGER:-PT900M" in unfolded  # All-day: 09:00 the previous day.
    assert "Résumé\\, review\\;" in unfolded and "group\\,one" in unfolded
    assert all(len(line.encode("utf-8")) <= 75 for line in content.split("\r\n"))
    path = tmp_path / "calendar.ics"
    save_calendar(path, content)
    assert path.read_bytes() == content.encode("utf-8") and store.mappings() == []
    draft = revise(item, done=True)
    store.save_item(draft, item.revision)
    changed = confirm(draft, course)
    store.save_item(changed, draft.revision)
    updated, _ = export_calendar(store, datetime(2026, 12, 9, tzinfo=UTC))
    assert updated.count("BEGIN:VALARM") == 1 and f"UID:{item.id}@syllabus-calendar.local" in updated
    assert f"UID:{all_day.id}@syllabus-calendar.local" in updated
