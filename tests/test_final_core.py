"""Final-audit core fixes: legacy zone names, mid-sync busy database, extreme dates, remote edits, point deadlines."""

from contextlib import closing
from dataclasses import replace
from datetime import UTC, date, datetime
import json
from pathlib import Path
import sqlite3

import pytest

from faults import FaultProvider
from syllabus_app import application as app
from syllabus_app.calendar_clear import preview_clear
from syllabus_app.domain import Course, encode, event_payload, new_id, revise
from syllabus_app.ics import build_calendar
from syllabus_app.legacy_zones import FIXED_OFFSET, LOOKUP, RENAMED, modern_zone
from syllabus_app.store import BUSY, Store, StoreBusy
from syllabus_app.sync import check_calendar, execute, preview, select_target

STUDY = "demo-student.study"


@pytest.fixture
def remote(tmp_path):
    with closing(FaultProvider(tmp_path / "remote.sqlite3")) as provider:
        yield provider


def make_old_database(path: Path, zone: str, *, deleted: bool = False) -> tuple[Course, str]:
    """A saved workspace as a build before #134 wrote it: schema 4 and a course in an older zone spelling."""
    with closing(Store(path)) as store:
        course = Course.create("OLD", "Fall", 2026, "America/New_York")
        store.add_course(course)
        item = app.add_manual(store, course, "Report", "2026-12-20", "10:00", reviewed=True)
        if deleted:
            store.db.execute("UPDATE courses SET data=? WHERE id=?", (encode(replace(course, deleted=True)), course.id))
        store.db.commit()
    with closing(sqlite3.connect(path)) as db, db:
        record = json.loads(db.execute("SELECT data FROM courses").fetchone()[0])
        record["timezone"] = zone
        db.execute("UPDATE courses SET data=?", (json.dumps(record),))
        db.execute("PRAGMA user_version = 4")
    return course, item.id


# --- C1: older zone spellings --------------------------------------------------------------------


@pytest.mark.parametrize("old", sorted({*RENAMED, *FIXED_OFFSET}))
def test_every_older_spelling_keeps_its_utc_offsets(old):
    """A renamed zone must not move any event: compare offsets across several years, both seasons."""
    from zoneinfo import ZoneInfo

    found = modern_zone(old)
    assert found is not None
    new, warning = found
    assert (warning is not None) == (old in FIXED_OFFSET)
    assert new == "UTC" or new.partition("/")[0] in {"Africa", "America", "Asia", "Atlantic", "Europe", "Pacific"}
    for year in range(2015, 2041, 3):
        for month in (1, 7):
            moment = datetime(year, month, 15, 12, tzinfo=UTC)
            assert moment.astimezone(ZoneInfo(old)).utcoffset() == moment.astimezone(ZoneInfo(new)).utcoffset(), (
                old,
                new,
                moment,
            )


def test_lookup_ignores_case_and_edge_spaces_and_unknown_names_are_not_guessed():
    assert modern_zone(" us/eastern ") == ("America/New_York", None)
    assert (
        modern_zone("Mars/Olympus") is None and modern_zone("America/New_York") is None and modern_zone("UTC") is None
    )
    assert len(LOOKUP) == len({*RENAMED, *FIXED_OFFSET})


def test_upgrade_makes_an_older_zone_course_readable_again_and_keeps_a_backup(tmp_path):
    path = tmp_path / "work.sqlite3"
    course, item_id = make_old_database(path, "US/Eastern")
    with closing(Store(path)) as store:
        assert [c.timezone for c in store.courses()] == ["America/New_York"]
        assert not store.unreadable and not store.upgrade_notes and store.unreadable_note() is None
        assert store.item(item_id).review_status == "confirmed"
        assert [i.title for i in app.weekly_view(store, datetime(2026, 12, 10, tzinfo=UTC), "UTC").week] == []
        assert build_calendar(store, datetime.now(UTC)).count == 1
    assert (tmp_path / "work.sqlite3.v4.bak").exists()
    with closing(Store(path)) as again:  # idempotent: nothing is rewritten or announced twice
        assert again.upgrade_notes == [] and again.courses() == [replace(course)]


def test_a_fixed_offset_alias_is_mapped_with_a_visible_warning(tmp_path):
    path = tmp_path / "work.sqlite3"
    make_old_database(path, "EST")
    with closing(Store(path)) as store:
        assert [c.timezone for c in store.courses()] == ["America/Panama"]
        assert len(store.upgrade_notes) == 1
        note = store.upgrade_notes[0]
        assert "OLD" in note and "EST" in note and "America/Panama" in note and "America/New_York" in note
        view = app.weekly_view(store, datetime(2026, 12, 10, tzinfo=UTC), "UTC")
        assert note in view.warnings


def test_a_record_still_written_in_an_older_spelling_is_read_as_the_canonical_zone(tmp_path):
    """Even without the upgrade (for example a copy made by an older build while this one is open)."""
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("OLD", "Fall", 2026, "America/Chicago")
        store.add_course(course)
        store.db.execute("UPDATE courses SET data=json_set(data,'$.timezone','US/Central') WHERE id=?", (course.id,))
        store.db.commit()
        assert store.course(course.id) == course and store.courses() == [course]


def test_an_unknown_zone_stays_unreadable_honestly_and_can_be_repaired(tmp_path):
    path = tmp_path / "work.sqlite3"
    course, item_id = make_old_database(path, "Mars/Olympus")
    with closing(Store(path)) as store:
        assert store.courses() == [] and store.unreadable
        note = store.unreadable_note()
        assert note and "unaffected" not in note and "hidden" in note and "Clear app events" in note
        with pytest.raises(ValueError, match="IANA"):
            store.repair_course_zone(course.id, "Mars/Olympus")
        assert store.courses() == []
        repaired = store.repair_course_zone(course.id, "America/Denver")
        assert repaired.timezone == "America/Denver" and repaired.name == "OLD"
        assert store.courses() == [repaired] and not store.unreadable
        assert store.item(item_id).review_status == "confirmed"


def test_events_of_an_unreadable_course_can_still_be_cleaned_up(tmp_path, remote):
    path = tmp_path / "work.sqlite3"
    provider = remote
    with closing(Store(path)) as store:
        course = Course.create("OLD", "Fall", 2026, "America/New_York")
        store.add_course(course)
        select_target(store, provider, STUDY)
        app.add_manual(store, course, "Report", "2026-12-20", "10:00", reviewed=True)
        assert [o.status for o in execute(store, provider, preview(store, provider))] == ["success"]
        store.db.execute("UPDATE courses SET data=json_set(data,'$.timezone','Mars/Olympus')")
        store.db.commit()
        assert store.courses() == []
        plan = preview_clear(store, provider, date(2030, 1, 1))
        assert plan.blocker is None and len(plan.job["events"]) == 1


# --- C5: a course deleted by its flag alone ----------------------------------------------------------


def test_upgrade_removes_the_work_of_a_flag_only_deleted_course_so_sync_can_delete_its_events(tmp_path, remote):
    path = tmp_path / "work.sqlite3"
    provider = remote
    with closing(Store(path)) as store:
        course = Course.create("GONE", "Fall", 2026, "America/New_York")
        store.add_course(course)
        select_target(store, provider, STUDY)
        item = app.add_manual(store, course, "Report", "2026-12-20", "10:00", reviewed=True)
        execute(store, provider, preview(store, provider))
        # The legacy path: only the flag, work left confirmed.
        store.db.execute("UPDATE courses SET data=? WHERE id=?", (encode(replace(course, deleted=True)), course.id))
        store.db.commit()
        assert [o.kind for o in preview(store, provider).operations] == []  # the defect
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA user_version = 4")
    with closing(Store(path)) as store:
        assert store.item(item.id).review_status == "removed"
        assert [(o.kind, o.title) for o in preview(store, provider).operations] == [("delete", "Report")]
        restore = store.preview_course_restore(course.id)
        assert not restore.legacy and [i.title for i in restore.items] == ["Report"]
        store.restore_course(restore)
        assert store.item(item.id).review_status == "draft" and store.courses()[0].name == "GONE"
        assert execute(store, provider, preview(store, provider)) == []


# --- C3: a busy database in the middle of Sync -------------------------------------------------------


class LockingProvider(FaultProvider):
    """Holds the workspace database from a second connection right after the first event is created."""

    locker: sqlite3.Connection | None = None
    workspace: Path
    armed = True

    def create(self, target, event_id, payload):
        event = super().create(target, event_id, payload)
        if self.armed and self.locker is None:
            self.locker = sqlite3.connect(self.workspace)
            self.locker.execute("BEGIN IMMEDIATE")
        return event

    def release(self) -> None:
        if self.locker:
            self.locker.rollback()
            self.locker.close()
            self.locker = None
        self.armed = False


def test_a_busy_database_mid_sync_reports_per_item_outcomes_and_what_was_already_sent(tmp_path):
    path = tmp_path / "work.sqlite3"
    with closing(LockingProvider(tmp_path / "remote.sqlite3")) as provider:
        provider.workspace = path
        busy_mid_sync(path, provider)


def busy_mid_sync(path, provider):
    with closing(Store(path)) as store:
        store.db.execute("PRAGMA busy_timeout = 0")
        course = Course.create("BUSY", "Fall", 2026, "America/New_York")
        store.add_course(course)
        select_target(store, provider, STUDY)
        for index in range(3):
            app.add_manual(store, course, f"hw{index}", f"2026-12-2{index}", "10:00", reviewed=True)
        plan = preview(store, provider)
        try:
            outcomes = execute(store, provider, plan)
        finally:
            provider.release()
        assert [o.status for o in outcomes] == ["retry", "retry", "retry"]
        assert [o.title for o in outcomes] == [op.title for op in plan.operations]
        assert len(provider.app_events(plan.target)) == 1
        assert all("run Sync again" in o.message for o in outcomes)
        assert "may already be in Google" in outcomes[0].message and "Not attempted" in outcomes[1].message
        assert BUSY in outcomes[0].message
        # The next Sync finishes the work and creates no duplicate.
        again = execute(store, provider, preview(store, provider))
        assert [o.status for o in again] == ["success"] * 3
        assert len(provider.app_events(plan.target)) == 3
        assert preview(store, provider).operations == ()


def test_store_busy_is_still_the_same_exception_class_for_callers():
    assert issubclass(StoreBusy, ValueError) and issubclass(StoreBusy, sqlite3.OperationalError)


# --- C4: extreme dates -------------------------------------------------------------------------------


@pytest.mark.parametrize("day", ["0001-01-01", "0002-01-01", "9998-12-31"])
def test_a_timed_item_at_the_edge_of_the_calendar_is_skipped_by_the_export_not_fatal(tmp_path, day):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("EDGE", "Fall", 2026, "UTC")
        store.add_course(course)
        app.add_manual(store, course, "Normal", "2026-12-20", "10:00", reviewed=True)
        app.add_manual(store, course, "Edge", day, "10:00", reviewed=True)
        export = build_calendar(store, datetime.now(UTC))
        assert export.count == 1 and len(export.skipped) == 1 and "Edge" in export.skipped[0]
        assert "SUMMARY:[EDGE] Normal" in export.content and "Edge" not in export.content


def test_the_week_view_survives_an_item_whose_time_cannot_be_shown_in_the_viewers_zone(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("EDGE", "Fall", 2026, "UTC")
        store.add_course(course)
        app.add_manual(store, course, "Normal", "2026-12-19", "10:00", reviewed=True)
        app.add_manual(store, course, "Edge", "0001-01-01", "09:00", reviewed=True)  # a day before it, in Kiritimati
        view = app.weekly_view(store, datetime(2026, 12, 20, tzinfo=UTC), "Pacific/Kiritimati")
        assert [i.title for i in view.week] == ["Normal"]
        assert any("Edge" in w for w in view.warnings)


# --- C6: the calendar zone saved at selection --------------------------------------------------------


def test_the_stored_calendar_zone_follows_the_calendar_whenever_it_is_looked_up_again(tmp_path, monkeypatch, remote):
    import syllabus_app.simulation as simulation
    from syllabus_app.sync import selected_target

    provider = remote
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        assert select_target(store, provider, STUDY).timezone == "America/New_York"
        assert app.selected_zone(store) == "America/New_York"
        monkeypatch.setattr(simulation, "CALENDAR_ZONE", "Asia/Tokyo")
        assert selected_target(store, provider).timezone == "Asia/Tokyo"
        assert app.selected_zone(store) == "Asia/Tokyo"


# --- L6: point deadlines never run past midnight -----------------------------------------------------


def point(tmp_path, clock: str, zone: str = "America/New_York", minutes: int = 15, day: str = "2026-12-20"):
    course = replace(Course.create("PT", "Fall", 2026, zone), point_minutes=minutes)
    with closing(Store(tmp_path / f"{new_id()}.sqlite3")) as store:
        store.add_course(course)
        item = app.add_manual(store, course, "Deadline", day, clock, reviewed=True)
    return event_payload(item, course)


def test_a_point_deadline_late_in_the_evening_ends_at_midnight_not_after_it(tmp_path):
    payload = point(tmp_path, "23:59")
    assert payload["start"]["dateTime"] == "2026-12-20T23:59:00-05:00"
    assert payload["end"]["dateTime"] == "2026-12-21T00:00:00-05:00"
    assert "calendar display ends at midnight (1 min)" in payload["description"]


def test_a_point_deadline_that_fits_keeps_its_full_display_length(tmp_path):
    payload = point(tmp_path, "22:00", minutes=30)
    assert payload["end"]["dateTime"] == "2026-12-20T22:30:00-05:00"
    assert "calendar display duration: 30 minutes" in payload["description"]
    exactly = point(tmp_path, "23:45")
    assert exactly["end"]["dateTime"] == "2026-12-21T00:00:00-05:00"
    assert "calendar display duration: 15 minutes" in exactly["description"]


def test_a_long_display_length_is_cut_at_midnight_in_a_dst_zone(tmp_path):
    assert point(tmp_path, "23:00", "America/Los_Angeles", 600)["end"]["dateTime"] == "2026-12-21T00:00:00-08:00"
    # The night clocks go back (Nov 1, 2026): there are 25 hours in the day but the cut is still local midnight.
    payload = point(tmp_path, "23:00", "America/New_York", 600, "2026-10-31")
    assert payload["end"]["dateTime"] == "2026-11-01T00:00:00-04:00"


# --- L1, L2, L4: remote edits ------------------------------------------------------------------------


@pytest.fixture
def synced(tmp_path, remote):
    provider = remote
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("SYNC", "Fall", 2026, "America/New_York")
        store.add_course(course)
        target = select_target(store, provider, STUDY)
        item = app.add_manual(store, course, "hw", "2026-12-20", "10:00", reviewed=True)
        assert [o.status for o in execute(store, provider, preview(store, provider))] == ["success"]
        yield store, provider, target, course, item


def edit_remote(provider, target, store, item, **changes):
    remote = provider.get(target, store.mapping(item.id, target.key)["remote_id"])
    provider.update(target, remote.id, {**remote.payload, **changes}, remote.version)


def touch_remote(provider, store, item, target, version: str = "zzzzz"):
    """A change to something the app does not manage (a location, say): only the version moves."""
    remote_id = store.mapping(item.id, target.key)["remote_id"]
    provider.db.execute("UPDATE events SET version=? WHERE id=?", (version, remote_id))
    provider.db.commit()


def local_change(store, course, item):
    from syllabus_app.work_rules import toggled_done

    store.save_item(toggled_done(store, item, course), item.revision)


def test_a_flagged_remote_edit_is_not_offered_as_an_update_that_sync_would_refuse(synced):
    store, provider, target, course, item = synced
    edit_remote(provider, target, store, item, summary="Changed in Google")
    assert len(check_calendar(store, provider).findings) == 1
    local_change(store, course, item)
    plan = preview(store, provider)
    assert plan.operations == ()
    assert any("edited in Google (summary)" in w and "Review remote conflict" in w for w in plan.warnings)


def test_a_remote_edit_found_by_sync_itself_is_still_reported_as_a_conflict(synced):
    store, provider, target, course, item = synced
    edit_remote(provider, target, store, item, summary="Changed in Google")
    local_change(store, course, item)  # no calendar check ran, so the preview cannot know
    outcomes = execute(store, provider, preview(store, provider))
    assert [o.status for o in outcomes] == ["conflict"]


def test_a_change_to_something_the_app_does_not_manage_neither_blocks_nor_is_reported(synced):
    store, provider, target, course, item = synced
    touch_remote(provider, store, item, target)
    check = check_calendar(store, provider)
    assert check.findings == () and not store.mapping(item.id, target.key)["outcome"].startswith("conflict")
    local_change(store, course, item)
    assert [o.status for o in execute(store, provider, preview(store, provider))] == ["success"]


def test_an_update_goes_through_after_a_version_only_change_even_without_a_calendar_check(synced):
    store, provider, target, course, item = synced
    touch_remote(provider, store, item, target)
    local_change(store, course, item)
    outcomes = execute(store, provider, preview(store, provider))
    assert [o.status for o in outcomes] == ["success"] and "Updated" in outcomes[0].message
    remote = provider.get(target, store.mapping(item.id, target.key)["remote_id"])
    assert "Status: Done" in remote.payload["description"]


def test_a_reverted_edit_clears_the_conflict_flag_at_the_next_check(synced):
    store, provider, target, course, item = synced
    original = provider.get(target, store.mapping(item.id, target.key)["remote_id"]).payload
    edit_remote(provider, target, store, item, summary="Changed in Google")
    assert check_calendar(store, provider).findings
    assert store.mapping(item.id, target.key)["outcome"].startswith("conflict")
    edit_remote(provider, target, store, item, summary=original["summary"])
    assert check_calendar(store, provider).findings == ()
    assert not store.mapping(item.id, target.key)["outcome"].startswith("conflict")
    local_change(store, course, item)
    assert [o.status for o in execute(store, provider, preview(store, provider))] == ["success"]


def test_removing_an_item_whose_event_only_gained_unmanaged_details_deletes_the_event(synced):
    store, provider, target, course, item = synced
    touch_remote(provider, store, item, target)
    store.save_item(revise(item, review_status="removed"), item.revision)
    assert [o.status for o in execute(store, provider, preview(store, provider))] == ["success"]
    assert provider.app_events(target) == []


def test_removing_an_item_whose_event_was_edited_in_google_still_needs_review(synced):
    store, provider, target, course, item = synced
    edit_remote(provider, target, store, item, summary="Changed in Google")
    store.save_item(revise(item, review_status="removed"), item.revision)
    assert [o.status for o in execute(store, provider, preview(store, provider))] == ["conflict"]
    assert len(provider.app_events(target)) == 1


def test_a_delete_of_an_event_already_gone_says_so(synced):
    store, provider, target, course, item = synced
    remote = provider.get(target, store.mapping(item.id, target.key)["remote_id"])
    provider.delete(target, remote.id, remote.version)
    store.save_item(revise(item, review_status="removed"), item.revision)
    outcomes = execute(store, provider, preview(store, provider))
    assert [o.status for o in outcomes] == ["success"]
    assert outcomes[0].message == "Already gone from Google; nothing was left to delete."
    assert "interrupted" not in outcomes[0].message


# --- D8: CI -----------------------------------------------------------------------------------------------


WORKFLOW = Path(__file__).parent.parent / ".github" / "workflows" / "checks.yml"


def test_ci_does_not_cancel_runs_on_main_and_does_not_keep_credentials():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}" in text
    checkout = text.split("actions/checkout@")[1].split("- uses:")[0]
    assert "persist-credentials: false" in checkout


def test_gitignore_covers_logs_backups_and_tool_folders():
    lines = (Path(__file__).parent.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert {".claude/", "app.log", "app.log.*", "*.bak"} <= set(lines)
