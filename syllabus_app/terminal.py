"""Interactive local review. Prompts are kept out of domain/store/provider code."""

import argparse
from dataclasses import replace
from datetime import date, datetime, time
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Callable

from syllabus_app.application import add_manual, confirm_item, correct_proposal, import_file, import_text, merge_candidate, reconfirm_work, reconfirmable, save_correction, suggested_matches, weekly_view
from syllabus_app.calendar_clear import ClearProvider, execute_clear, preview_clear
from syllabus_app.domain import CLASS_REMINDER_MINUTES, COLORS, MAX_REMINDER_MINUTES, canonical_zone, Course, Kind, Source, WorkItem, clean_text, revise, zone
from syllabus_app.google import GoogleConnection
from syllabus_app.google_auth import SignInTimedOut, default_client_path
from syllabus_app.logs import configure_logging
from syllabus_app.paths import data_directory, use_data_directory
from syllabus_app.ics import build_calendar, course_counts, save_calendar
from syllabus_app.meeting_review import review_meetings
from syllabus_app.meetings import DAY_NAMES
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.store import Store
from syllabus_app.sync import (Provider, ProviderError, accept_remote_version, check_calendar, execute, inspect_conflict,
                               preview, select_target, unrecorded_warning)


class Back(Exception):
    pass


def expanded_path(text: str) -> Path:
    value = text.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    if not value:
        raise ValueError("Enter a full file path, including the filename.")
    return Path(os.path.expandvars(value)).expanduser()


def input_path(text: str, *, existing: bool = True) -> Path:
    path = expanded_path(text)
    if path.is_dir():
        raise ValueError("This is a folder. Choose the file inside it, including its filename.")
    if existing and not path.is_file():
        raise ValueError("File not found. Check the full path, including the filename.")
    return path


class Terminal:
    def __init__(self, store: Store, provider: Provider | None = None, read: Callable[[str], str] = input, write: Callable[[str], None] = print, now: Callable[[], datetime] | None = None, connection: GoogleConnection | None = None) -> None:
        self.store, self.provider, self.read, self.write = store, provider, read, write
        self.now = now or (lambda: datetime.now().astimezone())
        self.connection = connection

    def say(self, text: str) -> None:
        # Source data can include terminal escape codes. Never interpret them.
        self.write("".join(c for c in text if c.isprintable() or c in "\n\t"))

    def ask(self, prompt: str, default: str | None = None) -> str:
        answer = self.read(prompt + (f" [{default}]" if default is not None else "") + ": ").strip()
        if answer == "/back":
            raise Back
        return answer if answer or default is None else default

    def choose(self, prompt: str, options: list[str], *, disabled: frozenset[int] = frozenset(), default: int | None = None, home: bool = False) -> int:
        if not options or all(index in disabled for index in range(len(options))):
            raise ValueError("No available choices. Check the connection or add work first.")
        self.say(prompt)
        for index, label in enumerate(options, 1):
            self.say(f"  {index}. {label}")
        while True:
            answer = self.ask("Number (or /back)", str(default + 1) if default is not None else None)
            if answer.isdecimal() and 1 <= int(answer) <= len(options) and int(answer) - 1 not in disabled:
                return int(answer) - 1
            self.say(f"Choose a number from 1 to {len(options)}; unavailable choices cannot be selected.")

    def file_path(self, prompt: str, default: str | None = None, *, save: bool = False) -> Path:
        return self.value(prompt, lambda value: input_path(value, existing=not save), default)

    def paste(self) -> str:
        self.say("Paste lines; finish with a line containing only . (or /back to cancel).")
        lines = []
        while (line := self.ask("")) != ".":
            lines.append(line)
        return "\n".join(lines)

    def class_decision(self, count: int) -> str:
        return self.ask(f"Save {count} new class sessions locally and finish this proposal? yes / no / details", "no").lower()

    def confirm_clear(self, phrase: str) -> bool:
        return self.ask(f"To delete exactly these events, type {phrase}", "") == phrase

    def value[T](self, prompt: str, parse: Callable[[str], T], default: str | None = None) -> T:
        while True:
            try:
                return parse(self.ask(prompt, default))
            except ValueError as error:
                self.say(str(error))

    def number(self, prompt: str, low: int, high: int, default: str | None = None) -> int:
        def parse(text: str) -> int:
            try:
                number = int(text)
                if low <= number <= high:
                    return number
            except ValueError:
                pass
            raise ValueError(f"Enter a whole number between {low} and {high}")
        return self.value(prompt, parse, default)

    def yes(self, prompt: str, default: bool = False) -> bool:
        while True:
            answer = self.ask(prompt + " (yes/no)", "yes" if default else "no").lower()
            if answer in ("yes", "no"):
                return answer == "yes"
            self.say("Type yes or no; /back cancels.")

    def course(self) -> Course:
        current = self.store.setting("course")
        if not current:
            raise ValueError("Create or select a course first")
        course = self.store.course_or_none(current)
        if course is None:
            raise ValueError("The selected course is missing or could not be read. Select or create a course in Courses.")
        return course

    def home_actions(self) -> list[tuple[str, Callable[[], None]]]:
        return [("Courses", self.courses), ("Import / Add work", self.import_add),
                ("Review / Organize / Needs dates", self.review), ("Weekly review", self.week),
                ("Connections", self.connections), ("Sync", self.sync), ("Export ICS", self.export_ics)]

    def run(self, setup: bool = False) -> None:
        self.say("Syllabus Calendar — review locally, then approve Sync when ready.")
        if isinstance(self.provider, SimulatedProvider):
            self.say("SIMULATION: Sync changes a local test calendar only. No Google events or notifications are sent.")
        else:
            self.say("Google Calendar: writes require an approved preview. Local work is saved between sessions.")
        actions = self.home_actions()
        try:
            if setup:
                try:
                    self.setup()
                except Back:
                    self.say("Setup paused. Continue through Courses and Connections at any time.")
            failures, reported = 0, None
            while True:
                try:
                    selected = self.store.course_or_none(self.store.setting("course"))
                    label = selected.name if selected else "no course selected"
                    if (note := self.store.unreadable_note()) != reported:
                        reported = note
                        if note:
                            self.say("Check: " + note)
                    choice = self.choose(f"Main menu — {label}", [label for label, _ in actions] + ["Quit"], home=True)
                    failures = 0
                    if choice == len(actions):
                        break
                    actions[choice][1]()
                except Back:
                    self.say("Cancelled. Previously saved work is preserved.")
                except (ValueError, ProviderError, OSError, sqlite3.Error) as error:
                    self.say(f"Could not complete that step: {error}")
                    failures += 1
                    if failures >= 3:
                        self.say("The same problem repeated, so the menu is closing. Saved work is preserved; restart and check Courses.")
                        break
        except (EOFError, KeyboardInterrupt):
            self.say("\nInput ended; unsubmitted edits were cancelled.")
        self.say("Saved work is ready for next time.")

    def setup(self) -> None:
        self.say("Guided setup — Google connection, then your course. Cancel to return to the main menu. Saved courses and calendar mappings are retained.")
        self.say("Google requires a Desktop app credentials JSON and browser consent. Instructions: https://github.com/Khvrram/ec602-finalProject/blob/main/docs/google-calendar.md")
        if self.yes("Connect or select Google now (choose no if credentials are not ready)"):
            try:
                self.connections()
            except (ProviderError, ValueError, OSError) as error:
                self.say(f"Google setup paused: {error}. Retry in Connections; local work is available now.")
        if not self.store.courses():
            self.say("Create your first course. Choose Create course below; no syllabus is required.")
            self.courses()
        elif self.yes("Create, select, or adjust a course now"):
            self.courses()
        self.say("Setup finished. Add work, import a syllabus, or paste an announcement from the main menu. Review class meetings and deadlines before Sync. Google sends reminders after the app closes; check notification permissions in Connections > Reminder setup help.")

    def courses(self) -> None:
        action = self.choose("Courses", ["Create course (no syllabus required)", "Select course", "Edit selected course / color / defaults", "Syllabi / remove imports", "More course actions (re-confirm work, restore syllabus, delete course)"])
        if action == 0:
            name = self.value("Course name/code", lambda s: clean_text(s, 100))
            term = self.value("Term", lambda s: clean_text(s, 100), "Fall")
            year = self.number("Course year (confirm source-year proposals)", 1, 9998)
            if duplicate := self.store.find_course(name, term, year):
                self.say(f"{duplicate.name} for {duplicate.term} {duplicate.year} already exists. "
                         "Select it, or create this course with a different name, term or year.")
                return
            timezone = self.value("IANA time zone", lambda s: canonical_zone(s).key, "America/New_York")
            course = Course.create(name, term, year, timezone)
            self.say(f"Color: {COLORS[course.color]}. Point deadlines display for 15 minutes.\nDefault reminders: timed 24 hours before; all-day 09:00 on the previous local day. Done work disables reminders on the next Sync.")
            if self.yes("Save this course, time zone and defaults"):
                self.store.add_course(course)
                self.store.set_setting("course", course.id)
                self.say("Course saved. Add manually, paste an update, or import a file whenever available.")
        elif action == 1:
            courses = self.store.courses()
            if not courses:
                self.say("No courses yet. Create one without needing a syllabus.")
                return
            chosen = self.choose("Select course", [self.course_row(c) for c in courses])
            self.store.set_setting("course", courses[chosen].id)
        elif action == 2:
            old = self.course()
            name = self.value("Name/code", lambda s: clean_text(s, 100), old.name)
            term = self.value("Term", lambda s: clean_text(s, 100), old.term)
            year = self.number("Year", 1, 9998, str(old.year))
            timezone = self.value("IANA time zone", lambda s: canonical_zone(s).key, old.timezone)
            self.say("Course colors: " + ", ".join(f"{k}={v}" for k, v in COLORS.items()))
            color = str(self.number("Color number", 1, 11, old.color))
            point = self.number("Point-deadline display minutes", 1, 1440, str(old.point_minutes))
            timed = self.number("Timed reminder minutes before (-1 off)", -1, MAX_REMINDER_MINUTES, str(old.timed_reminder_minutes))
            all_day = self.yes("All-day reminders at 09:00 on the previous day", old.all_day_reminders)
            updated = replace(old, name=clean_text(name, 100), term=clean_text(term, 100), year=year, timezone=timezone, color=color, point_minutes=point, timed_reminder_minutes=timed, all_day_reminders=all_day)
            if updated == old:
                self.say("No changes.")
            elif self.yes("Save course changes"):
                self.say(self.course_saved_message(self.store.update_course(updated, old)))
        elif action == 3:
            self.syllabi()
        else:
            self.course_tools()

    def course_row(self, course: Course) -> str:
        live = sum(i.review_status != "removed" for i in self.store.items(course.id))
        return f"{course.name} — {course.term} {course.year} · {course.timezone} · {COLORS[course.color]} · {live} work items"

    @staticmethod
    def course_saved_message(demoted: int) -> str:
        if not demoted:
            return "Course saved. Confirmed work stays confirmed; Sync changes sends any name or color update."
        return (f"Course saved. {demoted} confirmed items moved back to draft because their time or reminder changed. "
                "Use Courses > More course actions > Re-confirm work to approve them again.")

    def course_tools(self) -> None:
        action = self.choose("More course actions", ["Re-confirm work returned to review", "Restore a removed syllabus", "Delete this course"])
        if action == 0:
            self.reconfirm_work()
        elif action == 1:
            self.restore_syllabus()
        else:
            self.delete_course()

    def delete_course(self) -> None:
        course = self.course()
        plan = self.store.preview_course_deletion(course.id)
        self.say(f"DELETE {course.name} ({course.term} {course.year})\n"
                 f"Remove {len(plan.items)} saved items, dismiss {len(plan.candidates)} suggestions and hide {plan.syllabi} syllabi. "
                 f"Other courses are untouched.\n{plan.synced} items have Google events; those events stay until you approve their "
                 "deletion in Sync changes.")
        for item in plan.items:
            self.say("Remove saved work: " + self.label(item))
        if not self.yes(f"Delete {course.name} and apply exactly this preview"):
            self.say("Nothing changed.")
            return
        self.store.delete_course(plan)
        self.say("Course deleted. Open Sync changes to review calendar deletions; create or select another course to continue.")

    def restore_syllabus(self) -> None:
        course = self.course()
        removed = self.store.removed_sources(course.id)
        if not removed:
            self.say(f"No removed syllabi for {course.name}.")
            return
        source = removed[self.choose(f"Removed syllabi for {course.name}", [f"{s.name} — version {s.version}" for s in removed])]
        plan = self.store.preview_source_restore(source.id)
        lines = [f"RESTORE {source.name} TO {course.name}",
                 f"Return {len(plan.candidates)} suggestions to Review suggested work.",
                 f"Return {len(plan.items)} items removed with it to My work as drafts."]
        if plan.reopen_schedule:
            lines.append("Reopen its class schedule for review.")
        if plan.legacy:
            lines.append("Removed before removals were recorded: every suggestion it dismissed returns, "
                         "including any you discarded yourself.")
        self.say("\n".join([*lines, "Items you removed on purpose stay removed. Nothing is sent to Google."]))
        for heading, items in [("Return suggestion", plan.candidates), ("Return as draft", plan.items)]:
            for item in items:
                self.say(f"{heading}: {self.label(item)}")
        if not self.yes(f"Restore this syllabus to {course.name} and apply exactly this preview"):
            self.say("Nothing changed.")
            return
        self.store.restore_source(plan)
        self.say("Syllabus restored. Review its suggestions and class schedule again; confirm any restored drafts before Sync.")

    def reconfirm_work(self) -> None:
        course = self.course()
        items = reconfirmable(self.store, course)
        if not items:
            self.say("No work is waiting for re-confirmation.")
            return
        self.say(f"RE-CONFIRM {len(items)} items in {course.name}; their dates and times stay exactly as saved.")
        for item in items:
            self.say("  " + self.label(item))
        if not self.yes(f"Confirm these {len(items)} items again (no calendar write; Sync is separate)"):
            self.say("Nothing changed.")
            return
        approved, skipped = reconfirm_work(self.store, course, items)
        self.say(f"Confirmed {len(approved)} items." + "".join(f"\n  Needs attention: {message}" for message in skipped))

    def syllabi(self) -> None:
        course = self.course()
        sources = self.store.imported_sources(course.id)
        if not sources:
            self.say("No active syllabus imports for this course. Import a file or paste an announcement.")
            return
        source = sources[self.choose(f"Syllabi for {course.name}", [f"{s.name} — version {s.version}" for s in sources])]
        self.show_import(source)
        action = self.choose("Syllabus actions", ["Back / keep syllabus", "Remove this syllabus and its work"])
        if action == 0:
            return
        plan = self.store.preview_source_removal(source.id)
        self.say(f"REMOVE {source.name} FROM {course.name}\nDismiss {len(plan.candidates)} pending suggestions and this source's class schedule.\nRemove {len(plan.remove)} saved items. Keep {len(plan.keep)} items shared with other sources as drafts for review.")
        for heading, items in [("Dismiss suggestion", plan.candidates), ("Remove saved work", plan.remove), ("Keep; review merged work", plan.keep)]:
            for item in items:
                self.say(f"{heading}: {self.label(item)}")
        self.say("Source history is retained. Importing the identical file again will not bring its suggestions back. Google events remain until you approve their deletion in Sync changes; repeat Sync for each calendar you used.")
        if self.yes(f"Remove this syllabus from {course.name} and apply exactly this local preview"):
            self.store.remove_source(plan)
            self.say("Syllabus removed. Its suggestions are dismissed and its removed work is hidden. Open Sync changes to review calendar deletions. Review any retained merged drafts in My work.")

    def show_import(self, source: Source) -> None:
        pending = [i for i in self.store.candidates(source.course_id) if any(e.source_id == source.id for e in i.evidence)]
        self.say(f"Source: {source.name}, version {source.version}. {len(pending)} pending work suggestions. Nothing was sent.\n" + "\n".join(source.warnings))
        schedules = [p for p in self.store.meeting_proposals(source.course_id, include_reviewed=True) if p.source_id == source.id]
        for proposal in schedules:
            for pattern in proposal.patterns:
                self.say(f"Detected classes: {', '.join(DAY_NAMES[d] for d in pattern.weekdays)} {pattern.start or '?'}–{pattern.end or '?'}")
            if proposal.dated:
                self.say(f"Detected {len(proposal.sessions)} dated class sessions.")
            self.say("Open Class meetings to confirm semester dates and times, or review this schedule again.")
        if not schedules:
            self.say("No class schedule detected in this source. Paste labeled lecture times or add a meeting manually.")
        if pending:
            self.say("Open Review suggested work for exams and deadlines. Class meetings are reviewed separately.")

    def import_add(self) -> None:
        course = self.course()
        action = self.choose("Import / Add work", ["PDF or UTF-8 text/Markdown", "Paste announcement", "Add manually"])
        if action == 0:
            source = import_file(self.store, course, self.file_path("File path"))
        elif action == 1:
            source = import_text(self.store, course, self.paste())
        else:
            title = self.value("Work title", clean_text)
            kind = self.kind()
            day, start, end = self.dates()
            if self.yes("Save this draft"):
                add_manual(self.store, course, title, day, start, end, kind)
                self.say("Draft saved. Review it before confirming. Needs dates stays separate.")
            return
        self.show_import(source)

    def kind(self, default: str = "assignment") -> Kind:
        kinds: list[Kind] = ["assignment", "exam", "other", "group", "meeting"]
        while True:
            answer = self.ask("Kind (assignment/exam/other/group/meeting)", default)
            for kind in kinds:
                if answer == kind:
                    return kind
            self.say("Choose one of the listed kinds.")

    def dates(self, item: WorkItem | None = None) -> tuple[str | None, str | None, str | None]:
        def day_value(value: str) -> str:
            if value != "-" and (date.fromisoformat(value).isoformat() != value or date.fromisoformat(value).year > 9998):
                raise ValueError("Use YYYY-MM-DD, year no later than 9998, or - for Needs date")
            return value
        def time_value(value: str) -> str:
            if value != "-" and (len(value) != 5 or time.fromisoformat(value).isoformat(timespec="minutes") != value):
                raise ValueError("Use HH:MM in 24-hour time, or -")
            return value
        day = self.value("Date YYYY-MM-DD (use - for Needs date)", day_value, item.day if item and item.day else "-")
        if day == "-":
            return None, None, None
        start = self.value("Start HH:MM (use - for all-day)", time_value, item.start if item and item.start else "-")
        if start == "-":
            return day, None, None
        def end_value(value: str) -> str:
            value = time_value(value)
            if value != "-" and value <= start:
                raise ValueError("End must be later on the same day")
            return value
        end = self.value("End HH:MM (use - for a point deadline)", end_value, item.end if item and item.end else "-")
        return day, start, None if end == "-" else end

    def label(self, item: WorkItem) -> str:
        course = self.store.course(item.course_id)
        date_label = (item.day or "Needs date") + (f" {item.start} {course.timezone}" if item.start else "")
        return f"[{course.name}/{COLORS[course.color]}] {item.title} | {date_label} | {'Important' if item.important else 'Not important'} | {'Done' if item.done else 'Not done'} | {item.review_status} / {item.date_status}"

    def show(self, item: WorkItem) -> None:
        self.say(self.label(item))
        course = self.store.course(item.course_id)
        representation = "all-day, exclusive next-day end" if item.all_day else f"{item.start} to {item.end or str(course.point_minutes) + ' minutes later (point deadline)'}"
        reminder = item.reminder_minutes
        if reminder is None and item.all_day:
            reminder_label = "09:00 on the previous local day (course default)" if course.all_day_reminders else "off (course default)"
        else:
            default = CLASS_REMINDER_MINUTES if item.kind == "meeting" else course.timed_reminder_minutes
            minutes = default if reminder is None else reminder
            reminder_label = "off" if minutes == -1 else f"{minutes} minutes before"
            if reminder is None:
                reminder_label += " (course default)"
        self.say(
            f"Tags: {', '.join(item.tags) or 'none'} | Kind: {item.kind} | Time zone: {course.timezone}\n"
            f"Representation: {representation}\nReminder: {reminder_label}"
            + (" (disabled while done)" if item.done else "")
        )
        for e in item.evidence:
            source = self.store.source(e.source_id)
            status = " [removed syllabus; check any merged details]" if self.store.source_removed(source.id) else ""
            self.say(f"Source: {source.name}{status}{f' v{source.version}' if source.page_ocr else ''}, SHA-256 {source.digest[:12]}, page {e.page or '-'}, {'OCR' if e.ocr else 'text/manual'}\n  {e.context}\n  {e.inference}")
        for warning in item.warnings:
            self.say("Review note: " + warning)
        target = self.store.setting("target")
        if target:
            from syllabus_app.sync import Target
            mapping = self.store.mapping(item.id, Target(**target).key)
            if mapping:
                self.say("Selected-target sync: " + mapping["outcome"])

    def review(self) -> None:
        course = self.course()
        mode = self.choose("Review", ["Import proposals", "Saved work", "Needs dates", "Removed work", "Class meetings"])
        if mode == 4:
            review_meetings(self)
            return
        if mode == 0:
            items = self.store.candidates(course.id)
        else:
            items = [i for i in self.store.items(course.id) if (i.review_status == "removed") == (mode == 3) and (mode != 2 or not i.day or i.date_status == "needs_date")]
        if not items:
            self.say("Nothing in this list. Add manually, paste an update, or import later.")
            return
        item = items[self.choose("Choose work", [self.label(i) for i in items])]
        self.show(item)
        if mode == 0:
            self.review_proposal(item)
        else:
            self.edit_menu(item)

    def review_proposal(self, candidate: WorkItem) -> None:
        existing = self.store.items(candidate.course_id)
        matches = suggested_matches(candidate, existing)
        for match in matches:
            self.say("Possible existing match (requires your decision): " + self.label(match))
        action = self.choose("Proposal — existing corrections are preserved until you decide", ["Keep as new draft", "Match to existing work", "Discard proposal", "Leave pending", "Correct proposal before keeping or merging"])
        if action == 0:
            if not matches or self.yes("Possible matches exist. Save as a separate work item anyway"):
                self.store.decide_candidate(candidate, candidate)
        elif action == 1:
            if not existing:
                self.say("No existing work to match; keep this as a new draft.")
                return
            old = existing[self.choose("Choose the same task (including manually entered work)", [self.label(i) for i in existing])]
            self.show(old)
            self.say(f"Proposed date/time: {candidate.day or 'Needs date'} {candidate.start or 'all-day'} {candidate.end or ''}\nExisting date/time: {old.day or 'Needs date'} {old.start or 'all-day'} {old.end or ''}")
            options = ["Keep my fields; attach new evidence"]
            if candidate.day:  # An undated proposal has no date to accept.
                options.append("Accept proposed date/time; retain my title and organization")
            decision = self.choose("Merge decision", [*options, "Cancel"])
            if decision != len(options) and self.yes("Save this merge as a draft for review"):
                merge_candidate(self.store, candidate, old, decision == 1)
        elif action == 2 and self.yes("Discard this proposal"):
            self.store.decide_candidate(candidate, None)
        elif action == 4:
            title = self.value("Proposed title", clean_text, candidate.title)
            kind = self.kind(candidate.kind)
            day, start, end = self.dates(candidate)
            corrected = replace(candidate, title=title, kind=kind, day=day, start=start, end=end,
                                all_day=start is None, date_status="needs_review" if day else "needs_date")
            self.show(corrected)
            if self.yes("Save the corrected proposal in the inbox without merging yet"):
                correct_proposal(self.store, candidate, corrected)

    def edit_menu(self, item: WorkItem) -> None:
        action = self.choose("Work actions", ["Edit title/date/time/kind", "Importance / tags / done / reminder", "Confirm date and representation", "Remove (preview calendar deletion later)", "Restore removed work as draft", "Review remote conflict", "Back"])
        updated = None
        if action == 0:
            if item.review_status == "removed":
                raise ValueError("Restore removed work before editing")
            title = self.value("Title", clean_text, item.title)
            kind = self.kind(item.kind)
            day, start, end = self.dates(item)
            updated = revise(item, title=title, kind=kind, day=day, start=start, end=end, all_day=start is None, date_status="needs_review" if day else "needs_date")
        elif action == 1:
            if item.review_status == "removed":
                raise ValueError("Restore removed work before organizing")
            important = self.yes("Important", item.important)
            def parse_tags(text: str) -> tuple[str, ...]:
                tags = () if text == "-" else tuple(dict.fromkeys(clean_text(t, 50) for t in text.split(",")))
                if len(tags) > 20:
                    raise ValueError("Use at most 20 tags")
                return tags
            tags = self.value("Comma-separated tags (- clears)", parse_tags, ", ".join(item.tags) or "-")
            done = self.yes("Done", item.done)
            def parse_reminder(text: str) -> int | None:
                if text == "default":
                    return None
                try:
                    value = int(text)
                    if -1 <= value <= MAX_REMINDER_MINUTES:
                        return value
                except ValueError:
                    pass
                raise ValueError(f"Use default, -1 (off), or 0–{MAX_REMINDER_MINUTES} minutes")
            reminder = self.value("Reminder minutes (default or -1 off)", parse_reminder, "default" if item.reminder_minutes is None else str(item.reminder_minutes))
            updated = revise(item, important=important, tags=tags, done=done, reminder_minutes=reminder)
        elif action == 2:
            updated = confirm_item(self.store, item, self.store.course(item.course_id))
            self.say("Confirm the shown source, course year, date, time zone, all-day/point-duration choice, and reminder plan.")
        elif action == 3:
            updated = revise(item, review_status="removed")
        elif action == 4:
            if item.review_status != "removed":
                raise ValueError("This work is not removed")
            if not self.confirm_restore(item):
                return
            updated = revise(item)
        elif action == 5:
            self.remote_conflict(item)
        if updated:
            self.show(updated)
            if self.yes("Save this change"):
                if action == 0:
                    save_correction(self.store, item, updated)
                else:
                    self.store.save_item(updated, item.revision)
                self.say("Saved. No calendar write occurred.")
                if updated.review_status == "draft":
                    self.say("Confirm this revision, then Sync to change or cancel its Google reminder. The previously sent reminder remains active until then.")

    def confirm_restore(self, item: WorkItem) -> bool:
        """Restoring a class onto a date that already has one needs an explicit yes."""
        if item.kind != "meeting":
            return True
        same_day = self.store.meeting_conflicts(item, self.store.items(item.course_id), overlap_only=False)
        if not same_day:
            return True
        self.say(f"A class already exists on {item.day}; restoring this one would leave two classes that day.")
        for saved in same_day:
            self.say("  " + self.label(saved))
        if self.yes("Restore this class anyway"):
            return True
        self.say("Nothing changed.")
        return False

    def week(self) -> None:
        timezone = self.value("Weekly display time zone", lambda s: canonical_zone(s).key, self.course().timezone)
        selected = self.value("Any date in the week (YYYY-MM-DD)", date.fromisoformat, self.now().astimezone(zone(timezone)).date().isoformat())
        include_done = self.yes("Include done work in the selected week", True)
        view = weekly_view(self.store, self.now(), timezone, selected, include_done)
        self.say(f"Week: {view.start} through {view.end} (exclusive), {timezone}")
        self.say("Timed entries show their course-local time zone; week membership uses the selected display zone. All-day entries retain their date.")
        for warning in view.warnings:
            self.say("Check: " + warning)
        for title, items in [("Selected week", view.week), ("Overdue unfinished deadlines (after their end)", view.overdue),
                             ("Needs review (dated drafts, never overdue)", view.needs_review), ("Needs dates (never overdue)", view.needs_dates)]:
            self.say(title)
            for item in items:
                self.say("  " + self.label(item))
        self.say("Sync failures / pending operations (all dates, including removed work)")
        for failure in view.sync_failures:
            self.say(f"  {self.label(failure.item)}\n    {failure.target}: {failure.message}")
        available = list(dict.fromkeys((*view.week, *view.overdue, *view.needs_review, *view.needs_dates, *(f.item for f in view.sync_failures))))
        if available and self.yes("Edit or complete work from this view"):
            item = available[self.choose("Choose work", [self.label(i) for i in available])]
            self.show(item)
            self.edit_menu(item)

    def connections(self) -> None:
        if isinstance(self.provider, SimulatedProvider):
            action = self.choose("Simulation connection (no Google account)", ["Select writable test calendar", "Disconnect (preserve mappings)", "Clear app events through date"])
            if action == 2:
                self.clear_calendar()
                return
            if action == 1:
                self.store.set_setting("target", None)
                return
        else:
            action = self.choose("Google Calendar", ["Use saved login / choose calendar", "Sign in or reconnect", "Disconnect and remove saved authorization", "Reminder setup help", "Clear app events through date"])
            if action == 4:
                self.clear_calendar()
                return
            if action == 3:
                self.say("Google delivers popup reminders after the terminal exits. Keep calendar.google.com open with Settings > Notification settings > Alerts, or enable Calendar notifications in your mobile app and OS. Browser desktop notifications also need site permission. Focus/Do Not Disturb can suppress delivery. Test on your device. See docs/google-calendar.md.")
                return
            if action == 2:
                if self.yes("Remove this app's saved Google login on this computer; keep events, local work and mappings"):
                    connection = self.connection or GoogleConnection(Path(self.store.setting("google_client") or default_client_path()))
                    result = connection.disconnect(self.store.setting("google_account"))
                    self.provider = None
                    self.store.set_setting("google_client", None)
                    self.store.set_setting("google_account", None)
                    self.store.set_setting("target", None)
                    self.say(result.message)
                return
            path = self.file_path("Google Desktop credentials JSON file", str(self.connection.client_path if self.connection else default_client_path()))
            connection = GoogleConnection(path)
            while True:
                try:
                    provider = connection.open(login=action == 1, write=self.say)
                    break
                except SignInTimedOut:
                    if not self.yes("Sign-in timed out. Try again", True):
                        connection.close()
                        raise
                except BaseException:
                    connection.close()
                    raise
            if self.connection:
                self.connection.close()
            self.connection, self.provider = connection, provider
            self.store.set_setting("google_client", str(path.resolve()))
            self.store.set_setting("google_account", connection.account)
        if self.provider is None:
            raise ValueError("Connect Google Calendar first")
        targets = self.provider.calendars()
        if not any(t.writable for t in targets):
            raise ValueError("This account has no writable calendars. Connect an account with permission to edit a calendar.")
        target = targets[self.choose("Choose a calendar", [f"{t.name} — {t.account} — {'writable' if t.writable else 'read-only'}" for t in targets], disabled=frozenset(i for i, t in enumerate(targets) if not t.writable))]
        if self.yes("Select this target; previous mappings will be retained"):
            chosen = select_target(self.store, self.provider, target.calendar_id)
            if note := unrecorded_warning(self.store, self.provider, chosen):
                self.say("Warning: " + note)

    def clear_calendar(self, cutoff: date | None = None) -> int:
        if not isinstance(self.provider, ClearProvider):
            raise ValueError("Connect and select a calendar through Connections before clearing it")
        cutoff = cutoff or self.value("Clear through date (inclusive YYYY-MM-DD)", date.fromisoformat)
        plan = preview_clear(self.store, self.provider, cutoff)
        target, job = plan.target, plan.job
        self.say(f"{'SIMULATION' if target.service == 'simulation' else 'GOOGLE CALENDAR'} — {target.name}\nAccount: {target.account}\nCalendar ID: {target.calendar_id}\nThrough {job['cutoff']} inclusive; event start dates in {target.timezone or 'UTC'}.")
        self.say("Only app-created events are included. Local work remains; unchanged items will not be resent by Sync.")
        if plan.previous:
            self.say("Unfinished clear: resume its original cutoff or cancel remaining deletions.")
            for entry in job["events"]:
                if entry["status"] == "skipped":
                    self.say(f"Previously skipped {entry['remote']['payload'].get('summary', entry['remote']['id'])}: {entry['message']}")
        for warning in plan.warnings:
            self.say(warning)
        if plan.blocker:
            self.say(plan.blocker)
            return 1
        if plan.orphans:
            self.say(f"{len(plan.orphans)} more app event(s) are NOT selected because this workspace has no record of them:")
            for orphan in plan.orphans:
                self.say(f"  NOT SELECTED {orphan['title']} | {orphan['day']} | ID {orphan['id']} - {orphan['reason']}")
            if self.yes(f"Also delete these {len(plan.orphans)} event(s)"):
                plan = preview_clear(self.store, self.provider, cutoff, frozenset(o["id"] for o in plan.orphans))
                target, job = plan.target, plan.job
        pending = [e for e in job["events"] if e["status"] in {"pending", "retry"}]
        if not pending:
            self.say("No eligible events to clear.")
            return int(bool(plan.warnings))
        for entry in pending:
            remote = entry["remote"]
            start = remote["payload"]["start"]
            display_start = start.get("date")
            if "dateTime" in start:
                display_start = datetime.fromisoformat(start["dateTime"]).astimezone(zone(target.timezone or "UTC")).isoformat(timespec="minutes")
            self.say(f"  DELETE {remote['payload'].get('summary', remote['id'])} | {display_start} | ID {remote['id']}")
        self.say(f"{len(pending)} event(s) in this preview. Deletion removes their reminders too.")
        if plan.previous and self.choose("Unfinished clear", ["Resume remaining deletions", "Cancel remaining deletions (verify earlier results only)"]) == 1:
            results = execute_clear(self.store, self.provider, plan, cancel=True)
        else:
            phrase = f"DELETE {target.calendar_id} THROUGH {job['cutoff']}"
            if not self.confirm_clear(phrase):
                self.say("Cancelled; no deletion was requested.")
                return 2
            results = execute_clear(self.store, self.provider, plan)
        for result in results:
            self.say(f"{result.status.upper()}: {result.title} — {result.message}")
        if self.store.clear_job(target.key):
            self.say("Clear unfinished. Run the command again or use Connections to resume/cancel before Sync.")
        return int(any(r.status in {"retry", "skipped"} for r in results) or bool(plan.warnings)
                   or any(e["status"] == "skipped" for e in job["events"]))

    def sync(self) -> None:
        if not self.provider:
            self.connections()
            return
        self.verify_calendar()
        plan = preview(self.store, self.provider)
        service = "SIMULATION ONLY" if plan.target.service == "simulation" else "GOOGLE CALENDAR"
        self.say(f"{service} — target: {plan.target.name}, account {plan.target.account}, ID {plan.target.calendar_id}, time zone {plan.target.timezone or 'course default'}")
        for warning in plan.warnings:
            self.say("Needs attention before sending: " + warning)
        for op in plan.operations:
            self.say(f"  {op.kind.upper()}: {op.title} (revision {op.revision})")
            if op.payload:
                self.show_event(op.payload)
            elif op.kind == "delete" and op.before and op.before.get("last_payload"):
                self.show_event(op.before["last_payload"])
            if op.kind == "reconcile":
                pending = (op.before or {})["pending"]
                self.say(f"    Previously authorized {pending['kind'].upper()}, revision {pending['revision']}.\n    Reconcile that operation; changed local drafts are not sent.")
                if pending["payload"]:
                    self.show_event(pending["payload"])
        if not plan.operations:
            self.say("No approved changes. Needs dates, drafts, and unchanged items are not sent.")
        elif self.yes("Apply exactly this preview to the selected calendar, including listed deletions"):
            for result in execute(self.store, self.provider, plan):
                self.say(f"{result.title}: {result.status} — {result.message}")
                if result.link:
                    self.say("  Open event: " + result.link)

    def verify_calendar(self) -> None:
        """Explicit check of sent events against Google (one list request) as part of every Sync."""
        if self.provider is None:
            raise ValueError("Connect Google Calendar first")
        if not hasattr(self.provider, "app_events"):
            return  # a connection that cannot list events has nothing to compare
        try:
            report = check_calendar(self.store, self.provider)
        except ProviderError as error:
            self.say(f"Could not check the calendar for outside changes: {error}")
            return
        for finding in report.findings:
            self.say(f"Changed outside the app: {finding.title} - {finding.detail}. Open it and choose Review remote conflict.")
        for warning in report.warnings:
            self.say("Note: " + warning)

    def export_ics(self) -> None:
        counts = course_counts(self.store)
        chosen = None
        if len(counts) > 1:
            pick = self.choose("Courses to export", [f"All courses ({sum(n for _, n in counts)} events)",
                                                     *(f"{c.name} — {c.term} {c.year} ({n} events)" for c, n in counts)])
            chosen = {counts[pick - 1][0].id} if pick else None
        exported = build_calendar(self.store, self.now(), chosen)
        content, count = exported.content, exported.count
        for message in exported.skipped:
            self.say("Skipped, could not be built: " + message)
        self.say(f"Export {count} confirmed dated events{' from the selected course' if chosen else ' across all courses'}. This is a file snapshot; importing it does not establish Google sync mappings. Calendar importers may ignore alarms/colors and may duplicate repeated imports. Prefer direct Sync for managed updates and verified reminders.")
        path = self.file_path("Output .ics path", save=True)
        if path.suffix.lower() != ".ics":
            raise ValueError("Use an .ics filename")
        if self.yes(f"{'Replace existing' if path.exists() else 'Write'} file {path}"):
            save_calendar(path, content)
            self.say(f"Exported {count} events to {path}.")

    def show_event(self, payload: dict[str, Any]) -> None:
        self.say("    " + payload.get("summary", "Untitled event"))
        for name in ("start", "end"):
            value = payload.get(name, {})
            self.say(f"    {name.title()}: {value.get('date', value.get('dateTime', 'unspecified'))} {value.get('timeZone', '')}")
        self.say("    Color: " + COLORS.get(payload.get("colorId", ""), "provider default"))
        reminders = payload.get("reminders", {})
        reminder_text = "calendar default" if reminders.get("useDefault") else ", ".join(
            f"{r['minutes']} minutes before ({r['method']})" for r in reminders.get("overrides", [])
        ) or "off"
        self.say("    Reminders: " + reminder_text)
        if "transparency" in payload:
            self.say("    Visibility: Private; shown as " + ("Busy" if payload["transparency"] == "opaque" else "Free"))
        self.say("    " + payload.get("description", "No description"))

    def remote_conflict(self, item: WorkItem) -> None:
        if not self.provider:
            raise ValueError("Connect a provider first")
        remote = inspect_conflict(self.store, self.provider, item.id)
        self.say(f"Current remote version: {remote.version if remote else 'missing'}")
        if remote:
            self.show_event(remote.payload)
        else:
            self.say("A later Sync would propose recreation.")
        if self.yes("Use this reviewed version for the next Sync preview (allow local overwrite/recreation)"):
            accept_remote_version(self.store, self.provider, item.id, remote)


def run_session(directory: Path, *, simulate: bool = False, setup: bool = False, clear_through: date | None = None,
                terminal_factory: Callable[..., Terminal] = Terminal, write: Callable[[str], None] = print) -> int:
    """Own connections on the calling thread; both interfaces use these workflows."""
    store = simulation = connection = terminal = None
    try:
        store = Store(directory / "work.sqlite3")
        provider: Provider | None = None
        if simulate:
            simulation = SimulatedProvider(directory / "simulation.sqlite3")
            provider = simulation
        elif saved := store.setting("google_client"):
            connection = GoogleConnection(Path(saved))
            try:
                provider = connection.open()
            except ProviderError as error:
                write(str(error))
        terminal = terminal_factory(store, provider, connection=connection, write=write)
        if clear_through is not None:
            try:
                return terminal.clear_calendar(clear_through)
            except (Back, EOFError, KeyboardInterrupt):
                write("Clear cancelled; any saved progress is retained for retry.")
                return 2
        terminal.run(setup=setup or (not simulate and not store.courses()))
        return 0
    except (ValueError, ProviderError, OSError, sqlite3.Error) as error:
        write(f"Could not open the application: {error}")
        return 1
    finally:
        active_connection = terminal.connection if terminal else connection
        if active_connection:
            active_connection.close()
        if simulation:
            simulation.close()
        if store:
            store.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Review syllabus work and explicitly sync approved deadlines to Google Calendar")
    parser.add_argument("--data-dir", type=Path, help="Override the OS user-data directory")
    parser.add_argument("--simulate", action="store_true", help="Use a persistent local fake calendar; never contacts Google")
    parser.add_argument("--plain", action="store_true", help="Use numbered text prompts instead of the interactive interface")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--setup", action="store_true", help="Run guided Google and course setup again")
    mode.add_argument("--clear-through", type=date.fromisoformat, metavar="YYYY-MM-DD", help="Preview and confirm clearing app-created events through this date")
    args = parser.parse_args()
    try:
        directory = args.data_dir or data_directory()
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    use_data_directory(directory)
    configure_logging(directory)
    if not args.plain and sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        from syllabus_app.tui import CalendarApp
        result = CalendarApp(directory, simulate=args.simulate, setup=args.setup, clear_through=args.clear_through).run()
        if not result:
            print("Saved work is ready for next time.")
        return result or 0
    return run_session(directory, simulate=args.simulate, setup=args.setup, clear_through=args.clear_through)


if __name__ == "__main__":
    raise SystemExit(main())
