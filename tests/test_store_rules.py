"""Store-level rules: course edits, unreadable records, deletion, locking and migration."""

from contextlib import closing
import time
from datetime import UTC, date, datetime
import json
import sqlite3
from dataclasses import replace

import pytest

from plain import Pick, Script, run_plain
from syllabus_app.application import add_manual, reconfirm_work, reconfirmable, weekly_view
from syllabus_app.domain import Course, confirm, encode, new_id, revise
from syllabus_app.ics import build_calendar
from syllabus_app.store import SCHEMA_VERSION, StaleState, Store, StoreBusy
from syllabus_app.terminal import Terminal


@pytest.fixture
def workspace(tmp_path):
    with closing(Store(tmp_path / "work.sqlite3")) as store:
        course = Course.create("DEMO", "Fall", 2026, "America/New_York")
        store.add_course(course)
        store.set_setting("course", course.id)
        yield store, course


def confirmed_work(store, course):
    items = {
        "timed": add_manual(store, course, "Exam", "2026-12-15", "17:00", "18:00", "exam", reviewed=True),
        "point": add_manual(store, course, "Report", "2026-12-16", "09:00", reviewed=True),
        "allday": add_manual(store, course, "Essay", "2026-12-17", reviewed=True),
        "explicit": add_manual(store, course, "Quiz", "2026-12-18", "10:00", reviewed=True, reminder_minutes=30),
        "done": add_manual(store, course, "Done task", "2026-12-19", "10:00", reviewed=True, done=True),
    }
    return items


def snapshot(store):
    return {i.id: (i.revision, i.review_status) for i in store.items()}


def test_saving_an_unchanged_course_changes_nothing(workspace):
    store, course = workspace
    confirmed_work(store, course)
    before = snapshot(store)
    assert store.update_course(course, course) == 0
    assert snapshot(store) == before


@pytest.mark.parametrize("change", [{"color": "9"}, {"name": "DEMO renamed"}, {"term": "Spring"}, {"year": 2027}])
def test_presentation_changes_keep_work_confirmed(workspace, change):
    store, course = workspace
    confirmed_work(store, course)
    before = snapshot(store)
    assert store.update_course(replace(course, **change), course) == 0
    assert snapshot(store) == before


def test_timezone_change_returns_only_timed_work_to_review(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    demoted = store.update_course(replace(course, timezone="America/Los_Angeles"), course)
    status = {name: store.item(item.id).review_status for name, item in items.items()}
    # A done item has no alarm but its start instant still moved.
    assert status == {"timed": "draft", "point": "draft", "allday": "confirmed", "explicit": "draft", "done": "draft"}
    assert demoted == 4


def test_reminder_default_change_only_affects_work_using_the_default(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    assert store.update_course(replace(course, timed_reminder_minutes=60), course) == 2
    status = {name: store.item(item.id).review_status for name, item in items.items()}
    # The explicit reminder, the all-day item and the done item (no alarm) are unaffected.
    assert status == {
        "timed": "draft",
        "point": "draft",
        "allday": "confirmed",
        "explicit": "confirmed",
        "done": "confirmed",
    }


def test_point_deadline_length_affects_only_work_without_an_end(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    assert store.update_course(replace(course, point_minutes=30), course) == 3
    assert store.item(items["point"].id).review_status == "draft"
    assert store.item(items["timed"].id).review_status == "confirmed"


def test_reconfirm_restores_confirmed_work_with_unchanged_dates(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    changed = replace(course, timezone="America/Chicago")
    store.update_course(changed, course)
    waiting = reconfirmable(store, changed)
    assert len(waiting) == 4
    approved, skipped = reconfirm_work(store, changed, waiting)
    assert len(approved) == 4 and not skipped and not reconfirmable(store, changed)
    again = store.item(items["timed"].id)
    assert (again.review_status, again.day, again.start) == ("confirmed", "2026-12-15", "17:00")


def corrupt(store, table, identity, mutate):
    data = json.loads(store.db.execute(f"SELECT data FROM {table} WHERE id=?", (identity,)).fetchone()[0])
    mutate(data)
    with store.db:
        store.db.execute(f"UPDATE {table} SET data=? WHERE id=?", (json.dumps(data), identity))


def test_one_unreadable_item_is_quarantined_and_everything_else_keeps_working(workspace):
    store, course = workspace
    items = confirmed_work(store, course)
    corrupt(store, "items", items["timed"].id, lambda d: d.update(day="2026-13-45"))
    assert {i.id for i in store.items()} == {i.id for k, i in items.items() if k != "timed"}
    assert len(store.unreadable) == 1
    view = weekly_view(store, datetime(2026, 12, 14, tzinfo=UTC), "UTC", date(2026, 12, 14))
    assert len(view.week) == 4 and any("1 saved record was skipped" in w for w in view.warnings)
    exported = build_calendar(store, datetime(2026, 12, 14, tzinfo=UTC))
    assert exported.count == 4
    with pytest.raises(ValueError, match="could not be read"):
        store.item(items["timed"].id)
    row = store.db.execute("SELECT data FROM items WHERE id=?", (items["timed"].id,)).fetchone()
    assert "2026-13-45" in row[0], "The bad record stays in place"


def test_unreadable_course_is_skipped_not_fatal(workspace):
    store, course = workspace
    other = Course.create("OTHER", "Fall", 2026, "UTC")
    store.add_course(other)
    corrupt(store, "courses", other.id, lambda d: d.update(timezone="Mars/Base"))
    assert store.courses() == [course] and len(store.unreadable) == 1
    assert store.course_or_none(other.id) is None and store.course_or_none(course.id) == course


def test_unknown_keys_from_a_newer_build_are_tolerated(workspace):
    store, course = workspace
    item = add_manual(store, course, "Essay", "2026-12-17", reviewed=True)
    corrupt(store, "courses", course.id, lambda d: d.update(future_flag=True))
    corrupt(store, "items", item.id, lambda d: (d.update(future_flag=1), d["evidence"][0].update(extra="x")))
    assert store.course(course.id) == course and store.item(item.id).title == "Essay"
    assert not store.unreadable


@pytest.mark.parametrize("damage", ["dangling", "invalid"])
def test_main_menu_falls_back_to_no_course_when_the_selected_course_is_unusable(workspace, damage):
    store, course = workspace
    if damage == "dangling":
        store.set_setting("course", new_id())
    else:
        corrupt(store, "courses", course.id, lambda d: d.update(timezone="Mars/Base"))
    transcript = run_plain(store, [Pick("Quit")])
    assert "no course selected" in transcript and "Could not complete" not in transcript


def test_main_menu_stops_after_repeated_failures_instead_of_looping(workspace, monkeypatch):
    store, course = workspace

    def explode(key):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(store, "setting", explode)
    output = []
    Terminal(store, None, read=lambda prompt: pytest.fail("No input should be requested"), write=output.append).run()
    assert 0 < sum("Could not complete" in line for line in output) <= 5
    assert any("repeated" in line.lower() for line in output)


V3_SCHEMA = """
    CREATE TABLE courses (id TEXT PRIMARY KEY, data TEXT NOT NULL);
    CREATE TABLE sources (id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id),
        digest TEXT NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL, UNIQUE(course_id, digest), UNIQUE(course_id, version));
    CREATE TABLE items (id TEXT PRIMARY KEY, course_id TEXT NOT NULL REFERENCES courses(id),
        revision INTEGER NOT NULL CHECK(revision > 0), data TEXT NOT NULL);
    CREATE TABLE candidates (id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES sources(id),
        data TEXT NOT NULL, decision TEXT NOT NULL DEFAULT 'pending', item_id TEXT REFERENCES items(id));
    CREATE TABLE mappings (item_id TEXT NOT NULL REFERENCES items(id), target TEXT NOT NULL,
        data TEXT NOT NULL, PRIMARY KEY(item_id, target));
    CREATE TABLE settings (key TEXT PRIMARY KEY, data TEXT NOT NULL);
    CREATE TABLE meeting_proposals (source_id TEXT PRIMARY KEY REFERENCES sources(id), data TEXT NOT NULL,
        reviewed INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE removed_sources (source_id TEXT PRIMARY KEY REFERENCES sources(id));
"""


def old_database(path, version, course):
    db = sqlite3.connect(path)
    db.executescript(V3_SCHEMA)
    db.execute("INSERT INTO courses VALUES (?, ?)", (course.id, encode(course)))
    db.execute(f"PRAGMA user_version = {version}")
    db.commit()
    db.close()


@pytest.mark.parametrize("version", [2, 3])
def test_opening_an_older_database_backs_it_up_then_migrates(tmp_path, version):
    path = tmp_path / "work.sqlite3"
    course = Course.create("OLD", "Fall", 2026, "UTC")
    old_database(path, version, course)
    with closing(Store(path)) as store:
        assert store.courses() == [course]
        assert store.db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert "record" in {row[1] for row in store.db.execute("PRAGMA table_info(removed_sources)")}
    backup = tmp_path / f"work.sqlite3.v{version}.bak"
    assert backup.exists()
    with closing(sqlite3.connect(backup)) as saved:
        assert saved.execute("PRAGMA user_version").fetchone()[0] == version
        assert saved.execute("SELECT count(*) FROM courses").fetchone()[0] == 1
        assert "record" not in {row[1] for row in saved.execute("PRAGMA table_info(removed_sources)")}


def test_fresh_and_current_databases_make_no_backup_and_no_write_at_startup(tmp_path):
    path = tmp_path / "work.sqlite3"
    Store(path).close()
    assert not list(tmp_path.glob("*.bak"))
    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")  # Another window mid-save.
    try:
        with closing(Store(path)) as second:  # Startup needs no write, so it is not locked out.
            assert second.courses() == []
            second.db.execute("PRAGMA busy_timeout=0")
            with pytest.raises(StoreBusy, match="Another Syllabus Calendar window"):
                second.add_course(Course.create("X", "Fall", 2026, "UTC"))
            with pytest.raises(StoreBusy, match="Another Syllabus Calendar window"):
                second.set_setting("a", 1)
            assert not second.db.in_transaction
    finally:
        holder.execute("ROLLBACK")
        holder.close()


def test_a_newer_database_is_refused_without_changes(tmp_path):
    path = tmp_path / "work.sqlite3"
    Store(path).close()
    db = sqlite3.connect(path)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    db.commit()
    db.close()
    with pytest.raises(ValueError, match="newer"):
        Store(path)
    assert not list(tmp_path.glob("*.bak"))


def test_a_locked_migration_reports_clearly_and_a_retry_works(tmp_path):
    path = tmp_path / "work.sqlite3"
    course = Course.create("OLD", "Fall", 2026, "UTC")
    old_database(path, 2, course)
    holder = sqlite3.connect(path, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        started = time.monotonic()
        with pytest.raises(ValueError, match="Another Syllabus Calendar window"):
            Store(path)
        assert time.monotonic() - started < 30
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    with closing(Store(path)) as retried:  # The failed constructor left no open transaction behind.
        assert retried.courses() == [course] and not retried.db.in_transaction


def test_manual_entry_is_atomic(workspace, monkeypatch):
    store, course = workspace

    def explode(*args):
        raise RuntimeError("disk failure")

    monkeypatch.setattr(store, "_write_item", explode)
    with pytest.raises(RuntimeError):
        add_manual(store, course, "Exam 1", "2026-12-15", reviewed=True)
    for table in ("sources", "candidates", "items"):
        assert store.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_manual_entry_leaves_one_accepted_proposal_and_one_item(workspace):
    store, course = workspace
    item = add_manual(store, course, "Exam 1", "2026-12-15", reviewed=True)
    assert store.item(item.id) == item and not store.candidates(course.id)
    decision = store.db.execute("SELECT decision,item_id FROM candidates").fetchone()
    assert tuple(decision) == ("accepted", item.id)


# --- Class duplicate rules (#123) ---

LECTURE = "Lectures: Tue Thu 13:30-14:30"
SECTION = "Class times: R 16:00-17:00 discussion section"


def save_sessions(store, course, source_text, name, *, start=None, end=None, previously_reviewed=False):
    from syllabus_app.application import import_text
    from syllabus_app.meetings import expand_meetings

    import_text(store, course, source_text, name)
    proposal = next(p for p in store.meeting_proposals(course.id) if store.source(p.source_id).name == name)
    pattern = proposal.patterns[0]
    drafts = expand_meetings(
        proposal,
        course,
        pattern.weekdays,
        start or pattern.start,
        end or pattern.end,
        date(2026, 9, 3),
        date(2026, 9, 3),
        set(),
    )
    items = tuple(replace(confirm(i, course), revision=1) for i in drafts)
    store.save_meetings(proposal, items, store.items(course.id), course, previously_reviewed=previously_reviewed)
    return items


def test_a_different_time_class_on_the_same_day_is_proposed_and_saved(workspace):
    store, course = workspace
    save_sessions(store, course, LECTURE, "lecture.txt")
    saved = save_sessions(store, course, SECTION, "section.txt")
    assert [(i.day, i.start, i.end) for i in saved] == [("2026-09-03", "16:00", "17:00")]
    assert len([i for i in store.items(course.id) if i.kind == "meeting"]) == 2


def test_an_overlapping_class_is_still_retained_for_review(workspace):
    store, course = workspace
    save_sessions(store, course, LECTURE, "lecture.txt")
    with pytest.raises(StaleState, match="already exists at this time"):
        save_sessions(store, course, SECTION, "section.txt", start="14:00", end="15:00")


def test_meeting_review_adds_the_non_overlapping_section_and_retains_the_overlap(workspace):
    from syllabus_app.application import import_text
    from syllabus_app.meeting_review import review_meetings

    store, course = workspace
    save_sessions(store, course, LECTURE, "lecture.txt")
    import_text(store, course, SECTION, "section.txt")
    script = Script([Pick("section.txt"), "2026-09-03", "2026-09-03", "-", "", "", "", "15", "yes"])
    review_meetings(Terminal(store, read=script.read, write=script.write))
    script.assert_consumed()
    assert any("16:00" in line and "Class" in line for line in script.transcript)
    assert sorted((i.start, i.end) for i in store.items(course.id) if i.kind == "meeting") == [
        ("13:30", "14:30"),
        ("16:00", "17:00"),
    ]


def test_restoring_a_class_on_a_date_that_has_one_warns_and_needs_confirmation(workspace):
    store, course = workspace
    wrong = save_sessions(store, course, "Lectures: Tue Thu 13:00-14:00", "wrong.txt")[0]
    store.save_item(revise(wrong, review_status="removed"), wrong.revision)
    right = save_sessions(store, course, "Lectures: Tue Thu 17:30-19:15", "right.txt")[0]
    assert store.meeting_conflicts(store.item(wrong.id), store.items(course.id), overlap_only=False) == [right]
    # My work / edit: Review > Removed work > the class > Restore removed work as draft > Enter (default: no).
    transcript = run_plain(
        store, [Pick("Review"), Pick("Removed work"), "1", Pick("Restore removed work"), "", Pick("Quit")]
    )
    assert "A class already exists on 2026-09-03" in transcript
    assert store.item(wrong.id).review_status == "removed"
    transcript = run_plain(
        store, [Pick("Review"), Pick("Removed work"), "1", Pick("Restore removed work"), "yes", "yes", Pick("Quit")]
    )
    assert store.item(wrong.id).review_status == "draft"


# --- Duplicate, rename and delete courses (#100) ---


def test_duplicate_course_name_term_year_is_rejected_even_when_spelled_differently(workspace):
    store, course = workspace
    for name, term, year in [("DEMO", "Fall", 2026), ("demo", "Fall", 2026), ("  DEMO ", "Fall", 2026)]:
        with pytest.raises(ValueError, match="already exists"):
            store.add_course(Course.create(name, term, year, "UTC"))
    store.add_course(Course.create("DEMO", "Spring", 2026, "UTC"))
    store.add_course(Course.create("DEMO", "Fall", 2027, "UTC"))
    assert len(store.courses()) == 3


def test_renaming_into_an_existing_course_is_rejected_but_a_plain_rename_works(workspace):
    store, course = workspace
    other = Course.create("OTHER", "Fall", 2026, "UTC")
    store.add_course(other)
    with pytest.raises(ValueError, match="already exists"):
        store.update_course(replace(other, name="DEMO"), other)
    store.update_course(replace(other, name="OTHER 2"), other)
    assert store.course(other.id).name == "OTHER 2"


def test_courses_that_already_duplicate_each_other_can_still_change_color(workspace):
    store, course = workspace
    twin = replace(course, id=new_id())
    with store.db:  # Saved by an older build that allowed duplicates.
        store.db.execute("INSERT INTO courses VALUES (?, ?)", (twin.id, encode(twin)))
    assert store.update_course(replace(twin, color="9"), twin) == 0
    assert store.course(twin.id).color == "9"


def test_create_course_prompt_stops_at_a_duplicate_even_with_enter_everywhere(workspace):
    store, course = workspace
    # Courses > Create: name, term (Enter = Fall), year, ... the duplicate is reported before any save prompt.
    transcript = run_plain(store, [Pick("Courses"), Pick("Create course"), "DEMO", "", "2026", Pick("Quit")])
    assert "already exists" in transcript and "Save this course" not in transcript
    assert len(store.courses()) == 1


def test_select_course_rows_are_distinguishable(workspace):
    store, course = workspace
    other = Course.create("DEMO", "Fall", 2026, "Europe/London")
    store.add_course(replace(other, name="DEMO B"))
    confirmed_work(store, course)
    transcript = run_plain(store, [Pick("Courses"), Pick("Select course"), "1", Pick("Quit")])
    assert "America/New_York" in transcript and "Europe/London" in transcript
    assert "5 work items" in transcript and "0 work items" in transcript


def course_deletion_setup(tmp_path, store, course):
    from syllabus_app.simulation import SimulatedProvider
    from syllabus_app.sync import execute, preview, select_target

    provider = SimulatedProvider(tmp_path / "remote.sqlite3")
    target = select_target(store, provider, "primary")
    other = Course.create("KEEP", "Fall", 2026, "UTC")
    store.add_course(other)
    kept = add_manual(store, other, "Keep me", "2026-12-20", reviewed=True)
    items = confirmed_work(store, course)
    assert all(r.status == "success" for r in execute(store, provider, preview(store, provider)))
    return provider, target, other, kept, items


def test_deleting_a_course_previews_then_removes_only_its_work_and_keeps_mappings(workspace, tmp_path):
    from syllabus_app.sync import preview

    store, course = workspace
    provider, target, other, kept, items = course_deletion_setup(tmp_path, store, course)
    try:
        plan = store.preview_course_deletion(course.id)
        assert len(plan.items) == 5 and plan.synced == 5
        store.delete_course(plan)
        assert [c.id for c in store.courses()] == [other.id]
        assert store.setting("course") is None and store.course_or_none(course.id) is None
        assert all(store.item(i.id).review_status == "removed" for i in items.values())
        assert store.item(kept.id) == kept
        assert all(store.mapping(i.id, target.key) for i in items.values()), "Mappings stay for approved deletion"
        assert sorted(op.kind for op in preview(store, provider).operations) == ["delete"] * 5
        assert len(provider.app_events(target)) == 6, "Nothing is deleted from the calendar until Sync is approved"
        with pytest.raises(StaleState):
            store.delete_course(plan)
    finally:
        provider.close()


def test_plain_delete_course_previews_and_enter_keeps_everything_while_yes_deletes(workspace):
    store, course = workspace
    confirmed_work(store, course)
    # Courses > More course actions > Delete this course > answer the confirmation.
    transcript = run_plain(
        store, [Pick("Courses"), Pick("More course actions"), Pick("Delete this course"), "", Pick("Quit")]
    )  # Enter keeps the course: deletion has no one-key path.
    assert (
        "DELETE DEMO" in transcript
        and "5 saved items" in transcript
        and "Course kept — nothing was deleted." in transcript
    )
    assert [c.id for c in store.courses()] == [course.id]
    transcript = run_plain(
        store, [Pick("Courses"), Pick("More course actions"), Pick("Delete this course"), "yes", Pick("Quit")]
    )
    assert "Course DEMO deleted: 5 saved items removed" in transcript and "no course selected" in transcript
    assert store.courses() == [] and all(i.review_status == "removed" for i in store.items())


def test_edit_course_with_enter_through_every_prompt_reports_no_changes(workspace):
    store, course = workspace
    before = snapshot(confirmed_work(store, course) and store)
    # Courses > Edit selected course; Enter accepts all eight defaults; the all-day question defaults to yes.
    transcript = run_plain(
        store, [Pick("Courses"), Pick("Edit selected course"), "", "", "", "", "", "", "", "", Pick("Quit")]
    )
    assert "No changes to save." in transcript
    assert snapshot(store) == before
    assert store.course(course.id) == course


def test_edit_course_timezone_reports_how_many_items_returned_to_review(workspace):
    store, course = workspace
    confirmed_work(store, course)
    transcript = run_plain(
        store,
        [
            Pick("Courses"),
            Pick("Edit selected course"),
            "",
            "",
            "",
            "America/Chicago",
            "",
            "",
            "",
            "",
            "yes",
            Pick("Quit"),
        ],
    )
    assert "4 confirmed items moved back to draft" in transcript
    assert store.course(course.id).timezone == "America/Chicago"
