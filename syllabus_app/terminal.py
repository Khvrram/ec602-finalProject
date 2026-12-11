"""Interactive local review. Prompts are kept out of domain/store/provider code."""

import argparse
import difflib
import json
from dataclasses import replace
from datetime import date, datetime, timedelta
import os
from pathlib import Path
import sqlite3
import sys
from collections.abc import Sequence
from typing import Any, Callable, Literal

from syllabus_app.application import (
    add_manual,
    confirm_item,
    correct_proposal,
    import_file,
    import_text,
    merge_candidate,
    pasted_identity,
    reconfirm_work,
    reconfirmable,
    save_correction,
    suggested_matches,
    weekly_view,
)
from syllabus_app.calendar_clear import ClearProvider, execute_clear, preview_clear
from syllabus_app.domain import (
    CLASS_REMINDER_MINUTES,
    COLORS,
    MAX_REMINDER_MINUTES,
    canonical_zone,
    Course,
    Kind,
    Source,
    WorkItem,
    clean_text,
    new_id,
    revise,
    zone,
)
from syllabus_app.inputs import (
    check_wall_time,
    clean_title,
    parse_clock,
    parse_day,
    parse_day_text,
    parse_reminder,
    parse_tags,
    parse_timezone,
)
from syllabus_app.evidence_text import evidence_line
from syllabus_app.flow import Back, MenuBack, Quiet, Step, Stop, held
from syllabus_app.google import GoogleConnection
from syllabus_app.google_auth import SignInTimedOut, default_client_path
from syllabus_app.logs import configure_logging
from syllabus_app.paths import data_directory, use_data_directory
from syllabus_app.ics import build_calendar, course_counts, save_calendar
from syllabus_app.meeting_review import review_meetings
from syllabus_app.meetings import DAY_NAMES
from syllabus_app.simulation import SimulatedProvider
from syllabus_app.sources import ReadCancelled
from syllabus_app.store import CourseEmptying, Store
from syllabus_app.sync import (
    Provider,
    ProviderError,
    accept_remote_version,
    check_calendar,
    cleared_items,
    execute,
    inspect_conflict,
    preview,
    select_target,
    Target,
    send_cleared_again,
    unrecorded_warning,
)
from syllabus_app.work_rules import (
    duplicate_of,
    keep_state,
    saved_form,
    saved_note,
    synced_anywhere,
    toggled_done,
    with_events,
)


NOTHING_CHANGED = "Cancelled — nothing was changed."
# What a file prompt asks for; the interactive Browse window lists only matching files.
FileKind = Literal["syllabus", "credentials"]
PRACTICE_FOLDER = "practice"  # --simulate without --data-dir lives here, apart from the real saved work
WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}


def print_line(text: str) -> None:
    """Print and flush, so progress reaches a pipe or log while a long step runs."""
    print(text, flush=True)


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
    def __init__(
        self,
        store: Store,
        provider: Provider | None = None,
        read: Callable[[str], str] = input,
        write: Callable[[str], None] = print_line,
        now: Callable[[], datetime] | None = None,
        connection: GoogleConnection | None = None,
    ) -> None:
        self.store, self.provider, self.read, self.write = store, provider, read, write
        self.now = now or (lambda: datetime.now().astimezone())
        self.connection = connection
        self.in_action = False  # True while a menu action (not the menu itself) is waiting for input

    sync_menu = "Sync"
    saved_work_menu = "Review > Saved work"
    meetings_menu = "Review > Class meetings"
    inbox_menu = "Review > Import proposals"

    def say(self, text: str) -> None:
        # Source data can include terminal escape codes. Never interpret them.
        self.write("".join(c for c in text if c.isprintable() or c in "\n\t"))

    def ask(self, prompt: str, default: str | None = None) -> str:
        answer = self.read(prompt + (f" [{default}]" if default else "") + ": ").strip()
        if "\x00" in answer:
            self.say(
                "The input is not UTF-8 text (it looks like UTF-16, for example from a PowerShell > redirect). "
                "Save the answers as UTF-8 and run again."
            )
            raise EOFError
        if answer == "/back":
            raise Back
        return answer if answer or default is None else default

    def choose(
        self,
        prompt: str,
        options: list[str],
        *,
        disabled: frozenset[int] = frozenset(),
        default: int | None = None,
        home: bool = False,
    ) -> int:
        if not options or all(index in disabled for index in range(len(options))):
            raise ValueError("No available choices. Check the connection or add work first.")
        self.say(prompt)
        for index, label in enumerate(options, 1):
            self.say(f"  {index}. {label}")
        while True:
            answer = self.ask("Number (or /back)", str(default + 1) if default is not None else None)
            if answer.isdecimal() and 1 <= int(answer) <= len(options) and int(answer) - 1 not in disabled:
                return int(answer) - 1
            if len(options) == 1:
                self.say("Type 1 to choose the only option, or /back.")
            else:
                self.say(f"Choose a number from 1 to {len(options)}; unavailable choices cannot be selected.")

    def file_path(
        self, prompt: str, default: str | None = None, *, save: bool = False, files: FileKind = "syllabus"
    ) -> Path:
        return self.value(prompt, lambda value: input_path(value, existing=not save), default)

    def paste(self) -> str:
        self.say(
            "Paste lines; finish with a line containing only . (a pasted line that is just . can be typed as ..). "
            "Type /back as the first line to cancel."
        )
        lines: list[str] = []
        while (line := self.read("").rstrip("\r\n")) != ".":
            if not lines and line.strip() == "/back":
                raise Back
            lines.append("." if line == ".." else line)
        return "\n".join(lines)

    def class_decision(self, count: int) -> str:
        noun = "class session" if count == 1 else "class sessions"
        return self.ask(f"Save {count} new {noun} locally and finish this proposal? yes / no / details", "yes").lower()

    def confirm_clear(self, phrase: str) -> bool:
        return self.ask(f"To delete exactly these events, type {phrase}", "") == phrase

    def sequence(self, steps: Sequence[Step]) -> list[Any]:
        """Ask chained questions. Back (Esc, or /back) re-asks the previous question with the answer it had;
        at the first question it leaves the whole flow. A step is `step(previous_answer, answers_so_far)`."""
        answers: list[Any] = []
        quiet: set[int] = set()
        index = 0
        while index < len(steps):
            try:
                answer = steps[index](answers[index] if index < len(answers) else None, answers[:index])
            except Back:
                index -= 1
                while index >= 0 and index in quiet:  # steps that asked nothing are stepped over
                    index -= 1
                if index < 0:
                    raise
                continue
            if isinstance(answer, Quiet):
                quiet.add(index)
                answer = answer.value
            else:
                quiet.discard(index)
            if index < len(answers):
                answers[index] = answer
            else:
                answers.append(answer)
            index += 1
        return answers

    def submenu(self, prompt: str, entries: Sequence[tuple[str, Callable[[], None]]]) -> None:
        """A menu whose chosen action can be cancelled with Back (Esc, /back): that returns to this menu,
        and Back at the menu itself leaves it."""
        while True:
            try:
                choice = self.choose(prompt, [label for label, _ in entries])
            except Back:
                raise MenuBack from None
            try:
                entries[choice][1]()
            except MenuBack:
                self.say(f"Left that menu; back at the {prompt} menu. Nothing was changed.")
                continue
            except Back:
                self.say(f"Cancelled. Previously saved work is preserved. Back at the {prompt} menu.")
                continue
            return

    def value[T](
        self, prompt: str, parse: Callable[[str], T], default: str | None = None, blank: str | None = None
    ) -> T:
        """Ask for a value. `blank` is what a deliberately emptied field means; the plain prompt cannot tell
        an emptied answer from Enter, so its prompts name the text to type (for example `-`)."""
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
        """A question whose answer is data (a field value). Use `proceed` to confirm a chosen action."""
        while True:
            answer = self.ask(prompt + " (yes/no)", "yes" if default else "no").lower()
            if answer in ("y", "yes", "n", "no"):
                return answer[0] == "y"
            self.say("Type yes or no (y or n); /back cancels.")

    def decide(self, prompt: str, action: str, cancel: str, default: bool) -> bool:
        return self.yes(prompt, default)

    def proceed(
        self, prompt: str, action: str, *, cancel: str = "Cancel", declined: str = NOTHING_CHANGED, default: bool = True
    ) -> bool:
        """Confirm an action the student already chose. Enter performs it (default) and every decline is
        acknowledged, so a transcript never looks the same for done and not done."""
        if self.decide(prompt, action, cancel, default):
            return True
        self.say(declined)
        return False

    def course(self) -> Course:
        current = self.store.setting("course")
        if not current:
            raise ValueError("Create or select a course first")
        course = self.store.course_or_none(current)
        if course is None:
            raise ValueError(
                "The selected course is missing or could not be read. Select or create a course in Courses."
            )
        return course

    def home_actions(self) -> list[tuple[str, Callable[[], None]]]:
        return [
            ("Courses", self.courses),
            ("Import / Add work", self.import_add),
            ("Review / Organize / Needs dates", self.review),
            ("Weekly review", self.week),
            ("Connections", self.connections),
            ("Sync", self.sync),
            ("Export ICS", self.export_ics),
        ]

    def run(self, setup: bool = False) -> int:
        """Run the session; the exit code is 0 for a normal quit and nonzero when input ended mid-action."""
        self.greet()
        code = 0
        try:
            if setup:
                try:
                    self.setup()
                except Back:
                    self.say("Setup paused. Continue through Courses and Connections at any time.")
            self.main_loop()
        except KeyboardInterrupt:
            self.say("\nInterrupted; unsubmitted edits were cancelled.")
            code = self.interrupted_code(130)
        except EOFError:
            self.say("\nInput ended; unsubmitted edits were cancelled.")
            code = self.interrupted_code(1 if self.in_action else 0)
        self.say("Saved work is ready for next time.")
        return code

    @staticmethod
    def interrupted_code(code: int) -> int:
        return code

    def greet(self) -> None:
        self.say("Syllabus Calendar — review locally, then approve Sync when ready.")
        if isinstance(self.provider, SimulatedProvider):
            self.say("SIMULATION: Sync changes a local test calendar only. No Google events or notifications are sent.")
        else:
            self.say("Google Calendar: writes require an approved preview. Local work is saved between sessions.")
        for note in self.store.upgrade_notes:  # Only the run that upgraded the saved work has any.
            self.say("Check: " + note)

    def main_loop(self) -> None:
        failures, reported = 0, None
        while True:
            self.in_action = False
            try:
                actions = self.home_actions()
                selected = self.store.course_or_none(self.store.setting("course"))
                label = selected.name if selected else "no course selected"
                if (note := self.store.unreadable_note()) != reported:
                    reported = note
                    if note:
                        self.say("Check: " + note)
                try:
                    choice = self.choose(f"Main menu — {label}", [label for label, _ in actions] + ["Quit"], home=True)
                except Back:
                    self.say("You are at the main menu already; choose Quit to leave. Nothing was changed.")
                    continue
                failures = 0
                if choice == len(actions):
                    return
                self.in_action = True
                actions[choice][1]()
            except MenuBack:
                self.say("Back at the main menu. Nothing was changed.")
            except Back:
                self.say("Cancelled. Previously saved work is preserved.")
            except (ValueError, ProviderError, OSError, sqlite3.Error) as error:
                self.say(f"Could not complete that step: {error}")
                failures += 1
                if failures >= 3:
                    self.say(
                        "The same problem repeated, so the menu is closing. Saved work is preserved; restart and check Courses."
                    )
                    return
            except (EOFError, KeyboardInterrupt, StopIteration):
                raise
            except Exception as error:  # noqa: BLE001 - last resort: return to the menu instead of aborting
                failures += 1
                if failures > 5:
                    raise
                self.say(
                    f"Something unexpected went wrong ({type(error).__name__}: {error}). "
                    "Saved work was not lost; you are back at the main menu."
                )

    def setup(self) -> None:
        self.say(
            "Guided setup — Google connection, then your course. Cancel to return to the main menu. Saved courses and calendar mappings are retained."
        )
        self.say(
            "Google requires a Desktop app credentials JSON and browser consent. Instructions: https://github.com/Khvrram/ec602-finalProject/blob/main/docs/google-calendar.md"
        )
        if self.yes("Connect or select Google now (choose no if credentials are not ready)"):
            try:
                self.connections()
            except (ProviderError, ValueError, OSError) as error:
                self.say(f"Google setup paused: {error}. Retry in Connections; local work is available now.")
        else:
            self.say("Skipped Google for now. Local work is available; connect later from Connections.")
        if not self.store.courses():
            self.say("Create your first course. Choose Create course below; no syllabus is required.")
            self.courses()
        elif self.yes("Create, select, or adjust a course now"):
            self.courses()
        else:
            self.say("Kept your saved courses as they are.")
        self.say(
            "Setup finished. Add work, import a syllabus, or paste an announcement from the main menu. Review class meetings and deadlines before Sync. Google sends reminders after the app closes; check notification permissions in Connections > Reminder setup help."
        )

    def courses(self) -> None:
        self.submenu(
            "Courses",
            [
                ("Create course (no syllabus required)", self.create_course),
                ("Select course", self.select_course),
                ("Edit selected course / color / defaults", self.edit_course),
                ("Syllabi / remove imports", self.syllabi),
                (
                    "More course actions (re-confirm work, restore syllabus, delete or restore a course)",
                    self.course_tools,
                ),
            ],
        )

    def create_course(self) -> None:
        def name(previous: Any, _: list[Any]) -> str:
            return self.value("Course name/code", lambda s: clean_text(s, 100), previous)

        def term(previous: Any, _: list[Any]) -> str:
            return self.value("Term", lambda s: clean_text(s, 100), previous or "Fall")

        def year(previous: Any, so_far: list[Any]) -> int:
            number = self.number(
                "Course year (confirm source-year proposals)", 1, 9998, str(previous) if previous else None
            )
            if duplicate := self.store.find_course(so_far[0], so_far[1], number):
                self.say(
                    f"{duplicate.name} for {duplicate.term} {duplicate.year} already exists. "
                    "Select it, or create this course with a different name, term or year."
                )
                raise Stop
            return number

        def timezone(previous: Any, _: list[Any]) -> str:
            return self.value("IANA time zone", lambda s: canonical_zone(s).key, previous or "America/New_York")

        try:
            name_, term_, year_, zone_ = self.sequence([name, term, year, timezone])
        except Stop:
            return
        course = Course.create(name_, term_, year_, zone_)
        self.say(
            f"Color: {COLORS[course.color]}. Point deadlines display for 15 minutes.\nDefault reminders: timed 24 "
            "hours before; all-day 09:00 on the previous local day. Done work disables reminders on the next Sync."
        )
        if self.proceed(
            "Save this course, time zone and defaults",
            f"Save course {course.name}",
            cancel="Don't save",
            declined="Course not saved — nothing was changed.",
        ):
            self.store.add_course(course)
            self.store.set_setting("course", course.id)
            self.say(
                f"Course saved: {course.name} ({course.term} {course.year}) is now the selected course. "
                "Add manually, paste an update, or import a file whenever available."
            )

    def select_course(self) -> None:
        courses = self.store.courses()
        if not courses:
            self.say("No courses yet. Create one without needing a syllabus.")
            return
        current = self.store.setting("course")
        default = next((i for i, c in enumerate(courses) if c.id == current), 0)
        chosen = self.choose("Select course", [self.course_row(c) for c in courses], default=default)
        if courses[chosen].id == current:
            self.say(f"Already using {courses[chosen].name}; nothing changed.")
        else:
            self.store.set_setting("course", courses[chosen].id)
            self.say(f"Course switched to {courses[chosen].name}.")

    def edit_course(self) -> None:
        old = self.course()

        def number(prompt: str, low: int, high: int, current: int) -> Step:
            return held(current, lambda v: self.number(prompt, low, high, str(v)))

        def text(prompt: str, current: str) -> Step:
            return held(current, lambda v: self.value(prompt, lambda s: clean_text(s, 100), v))

        def color() -> Step:
            def ask(current: str) -> str:
                self.say("Course colors: " + ", ".join(f"{k}={v}" for k, v in COLORS.items()))
                return str(self.number("Color number", 1, 11, str(current)))

            return held(old.color, ask)

        name, term, year, zone_, color_, point, timed, all_day = self.sequence(
            [
                text("Name/code", old.name),
                text("Term", old.term),
                number("Year", 1, 9998, old.year),
                held(old.timezone, lambda v: self.value("IANA time zone", lambda s: canonical_zone(s).key, v)),
                color(),
                number("Point-deadline display minutes", 1, 1440, old.point_minutes),
                number("Timed reminder minutes before (-1 off)", -1, MAX_REMINDER_MINUTES, old.timed_reminder_minutes),
                held(old.all_day_reminders, lambda v: self.yes("All-day reminders at 09:00 on the previous day", v)),
            ]
        )
        updated = replace(
            old,
            name=name,
            term=term,
            year=year,
            timezone=zone_,
            color=color_,
            point_minutes=point,
            timed_reminder_minutes=timed,
            all_day_reminders=all_day,
        )
        if updated == old:
            self.say("No changes to save.")
        elif self.proceed(
            "Save course changes",
            f"Save changes to {old.name}",
            cancel="Don't save",
            declined="Course changes not saved — nothing was changed.",
        ):
            self.say(self.course_saved_message(self.store.update_course(updated, old)))

    def course_row(self, course: Course) -> str:
        live = sum(i.review_status != "removed" for i in self.store.items(course.id))
        return f"{course.name} — {course.term} {course.year} · {course.timezone} · {COLORS[course.color]} · {live} work items"

    @staticmethod
    def course_saved_message(demoted: int) -> str:
        if not demoted:
            return "Course saved. Confirmed work stays confirmed; Sync changes sends any name or color update."
        return (
            f"Course saved. {demoted} confirmed items moved back to draft because their time or reminder changed. "
            "Use Courses > More course actions > Re-confirm work to approve them again."
        )

    def course_tools(self) -> None:
        self.submenu(
            "More course actions",
            [
                ("Re-confirm work returned to review", self.reconfirm_work),
                ("Restore a removed syllabus", self.restore_syllabus),
                ("Remove everything from this course", self.empty_course),
                ("Delete this course", self.delete_course),
                ("Restore a deleted course", self.restore_course),
                ("Repair a course whose time zone cannot be read", self.repair_zone),
            ],
        )

    def repair_zone(self) -> None:
        self.store.courses()  # reading them again refreshes which ones are unreadable
        broken = [identity for kind, identity in self.store.unreadable if kind == "course"]
        if not broken:
            self.say("Every saved course can be read, so there is nothing to repair. Nothing was changed.")
            return
        names = []
        for identity in broken:
            row = self.store.db.execute("SELECT data FROM courses WHERE id=?", (identity,)).fetchone()
            record = json.loads(row[0]) if row else {}
            names.append(f"{record.get('name', identity)} - {record.get('term', '')} {record.get('year', '')}".strip())
        picked = self.choose("Courses that could not be read", names)
        self.say(
            "Only the time zone is replaced; the course's name, work, syllabi and Google links are kept. "
            "Choose the zone the class meets in."
        )
        try:
            (zone,) = self.sequence(
                [lambda previous, _: self.value("IANA time zone", lambda s: canonical_zone(s).key, previous)]
            )
        except Stop:
            return
        try:
            course = self.store.repair_course_zone(broken[picked], zone)
        except ValueError as error:
            self.say(f"The course could not be repaired: {error}. Nothing was changed.")
            return
        self.say(f"{course.name} can be read again with time zone {zone}. Check its class times before the next Sync.")

    @staticmethod
    def emptying_summary(plan: CourseEmptying) -> str:
        """Exact counts by kind, e.g. `2 syllabi, 21 class sessions, 3 exams`; kinds with none are left out."""
        kinds = [i.kind for i in plan.items]
        parts = [
            (len(plan.sources), "syllabus", "syllabi"),
            (kinds.count("meeting"), "class session", "class sessions"),
            (kinds.count("exam"), "exam", "exams"),
            (kinds.count("assignment") + kinds.count("group"), "deadline or assignment", "deadlines and assignments"),
            (kinds.count("other"), "other item", "other items"),
            (len(plan.candidates), "pending suggestion", "pending suggestions"),
            (plan.open_schedules, "open class schedule", "open class schedules"),
        ]
        return ", ".join(f"{n} {one if n == 1 else many}" for n, one, many in parts if n)

    def selected_calendar(self) -> Any:
        saved = self.store.setting("target")
        return Target(**saved) if saved else None

    def empty_course(self) -> None:
        course = self.course()
        plan = self.store.preview_course_emptying(course.id)
        if plan.empty:
            self.say(f"{course.name} has nothing to remove: no syllabi, work or suggestions. Nothing was changed.")
            return
        target = self.selected_calendar()
        sent = with_events(self.store, plan.items)
        here = with_events(self.store, plan.items, target.key) if target else []
        where = f"on {target.name}" if target else "on Google Calendar"
        events = f"{len(here) if target else len(sent)} of them are {where}"
        self.say(
            f"REMOVE EVERYTHING FROM {course.name} ({course.term} {course.year})\n"
            f"This removes {self.emptying_summary(plan)}, even work that was sent to the calendar, work you added "
            f"yourself and work shared between syllabi. {events}; those events stay until you approve their "
            f"deletion in {self.sync_menu}.\n"
            "The course stays, empty. Other courses are untouched."
        )
        for heading, items in [("Remove saved work", plan.items), ("Dismiss suggestion", plan.candidates)]:
            for item in items:
                self.say(f"{heading}: {self.label(item)}")
        self.say(
            "Nothing is removed unless you choose Remove everything. Afterwards you can bring a syllabus back with "
            "More course actions > Restore a removed syllabus, and work you added yourself from "
            f"{self.saved_work_menu} > Removed work."
        )
        if not self.proceed(
            f"Remove everything from {course.name} and apply exactly this preview",
            f"Remove everything from {course.name}",
            cancel="Keep everything",
            default=False,
            declined="Kept — nothing was removed.",
        ):
            return
        self.store.empty_course(plan)
        self.say(
            f"Removed from {course.name}: {self.emptying_summary(plan)}. {events}. The course is still here, empty. "
            "Bring a syllabus back with More course actions > Restore a removed syllabus, or work you added "
            f"yourself from {self.saved_work_menu} > Removed work."
        )
        self.offer_event_deletion(len(sent), len(here), target)

    def offer_event_deletion(self, sent: int, events: int, target: Any) -> None:
        """Follow-up to removing work that is on the calendar. Nothing is deleted from Google until the student
        approves the Sync preview, whose own approval defaults to not sending when it deletes events."""
        if not sent:
            self.say("None of the removed work was sent to Google, so Sync has nothing to delete.")
            return
        if target is not None and not events:
            self.say(
                f"None of it is on {target.name}. Its {sent} Google events are on other calendars; "
                f"{self.sync_menu} proposes deleting them when you sync to those calendars."
            )
            return
        events = events if target is not None else sent
        next_sync = f"The next Sync will propose deleting these {events} events."
        if self.provider is None or target is None:
            self.say(next_sync)
            return
        if self.proceed(
            f"Delete their {events} events from {target.name} now? You see the exact Sync preview first and nothing "
            "is deleted until you approve it",
            f"Delete their {events} events from {target.name} now",
            cancel="Not now",
            declined=next_sync,
        ):
            self.sync()

    def delete_course(self) -> None:
        course = self.course()
        plan = self.store.preview_course_deletion(course.id)
        self.say(
            f"DELETE {course.name} ({course.term} {course.year})\n"
            f"Remove {len(plan.items)} saved items, dismiss {len(plan.candidates)} suggestions and hide {plan.syllabi} syllabi. "
            f"Other courses are untouched.\n{plan.synced} items have Google events; those events stay until you approve their "
            "deletion in Sync changes."
        )
        for item in plan.items:
            self.say("Remove saved work: " + self.label(item))
        self.say(
            "Nothing is deleted unless you choose Delete. You can bring the course back later with More course actions > Restore a deleted course."
        )
        if not self.proceed(
            f"Delete {course.name} and apply exactly this preview",
            f"Delete {course.name}",
            cancel="Keep course",
            default=False,
            declined="Course kept — nothing was deleted.",
        ):
            return
        self.store.delete_course(plan)
        remaining = self.store.courses()
        if remaining and self.store.course_or_none(self.store.setting("course")) is None:
            self.store.set_setting("course", remaining[0].id)
            self.say(f"Switched to {remaining[0].name}, your next course.")
        self.say(
            f"Course {course.name} deleted: {len(plan.items)} saved items removed, {len(plan.candidates)} suggestions dismissed, "
            f"{plan.syllabi} syllabi hidden. Open {self.sync_menu} to review calendar deletions; create or select another course to continue. "
            "To undo this, use More course actions > Restore a deleted course."
        )

    def restore_course(self) -> None:
        deleted = self.store.deleted_courses()
        if not deleted:
            self.say("No deleted courses to restore.")
            return
        course = deleted[self.choose("Deleted courses", [f"{c.name} — {c.term} {c.year}" for c in deleted])]
        plan = self.store.preview_course_restore(course.id)
        if plan.legacy:
            self.say(
                f"RESTORE {course.name} ({course.term} {course.year})\nIt was deleted before its work was recorded, so only the course returns; "
                "its removed work cannot be matched to this deletion. Nothing is sent to Google."
            )
        else:
            self.say(
                f"RESTORE {course.name} ({course.term} {course.year})\nReturn {len(plan.items)} items removed by the deletion to My work as drafts, "
                f"return {len(plan.candidates)} suggestions to Review suggested work and reopen {plan.schedules} class schedules. "
                "Work you removed on purpose before the deletion stays removed. Nothing is sent to Google."
            )
            for heading, items in [("Return as draft", plan.items), ("Return suggestion", plan.candidates)]:
                for item in items:
                    self.say(f"{heading}: {self.label(item)}")
        if not self.proceed(
            f"Restore {course.name} and apply exactly this preview",
            f"Restore {course.name}",
            cancel="Leave deleted",
            declined=f"Course left deleted — {course.name} was not restored.",
        ):
            return
        self.store.restore_course(plan)
        self.say(
            f"Course {course.name} restored: {len(plan.items)} items returned as drafts, {len(plan.candidates)} suggestions returned, "
            f"{plan.schedules} class schedules reopened. Confirm the drafts before {self.sync_menu}; Sync then proposes any calendar changes for them."
        )

    def restore_syllabus(self) -> None:
        course = self.course()
        removed = self.store.removed_sources(course.id)
        if not removed:
            self.say(f"No removed syllabi for {course.name}.")
            return
        source = removed[
            self.choose(f"Removed syllabi for {course.name}", [f"{s.name} — version {s.version}" for s in removed])
        ]
        plan = self.store.preview_source_restore(source.id)
        lines = [
            f"RESTORE {source.name} TO {course.name}",
            f"Return {len(plan.candidates)} suggestions to Review suggested work.",
            f"Return {len(plan.items)} items removed with it to My work as drafts.",
        ]
        if plan.reopen_schedule:
            lines.append("Reopen its class schedule for review.")
        if plan.legacy:
            lines.append(
                "Removed before removals were recorded: every suggestion it dismissed returns, "
                "including any you discarded yourself."
            )
        self.say("\n".join([*lines, "Items you removed on purpose stay removed. Nothing is sent to Google."]))
        for heading, items in [("Return suggestion", plan.candidates), ("Return as draft", plan.items)]:
            for item in items:
                self.say(f"{heading}: {self.label(item)}")
        if not self.proceed(
            f"Restore this syllabus to {course.name} and apply exactly this preview",
            "Restore syllabus",
            cancel="Leave removed",
            declined=f"Syllabus left removed — {source.name} was not restored.",
        ):
            return
        self.store.restore_source(plan)
        self.say(
            f"Syllabus {source.name} restored: {len(plan.candidates)} suggestions returned to review and {len(plan.items)} items returned as drafts. "
            "Review its suggestions and class schedule again; confirm any restored drafts before Sync."
        )

    def reconfirm_work(self) -> None:
        course = self.course()
        items = reconfirmable(self.store, course)
        if not items:
            self.say("No work is waiting for re-confirmation.")
            return
        self.say(f"RE-CONFIRM {len(items)} items in {course.name}; their dates and times stay exactly as saved.")
        for item in items:
            self.say("  " + self.label(item))
        if not self.proceed(
            f"Confirm these {len(items)} items again (no calendar write; Sync is separate)",
            f"Confirm {len(items)} items",
            cancel="Leave in review",
            declined="Left in review — nothing was confirmed.",
        ):
            return
        approved, skipped = reconfirm_work(self.store, course, items)
        self.say(
            f"Confirmed {len(approved)} items." + "".join(f"\n  Needs attention: {message}" for message in skipped)
        )

    def syllabi(self) -> None:
        course = self.course()
        sources = self.store.imported_sources(course.id)
        if not sources:
            restorable = self.store.removed_sources(course.id)
            self.say(
                "No active syllabus imports for this course. Import a file or paste an announcement."
                + (
                    f" {len(restorable)} removed syllabus(es) can be brought back with "
                    "Courses > More course actions > Restore a removed syllabus."
                    if restorable
                    else ""
                )
            )
            return
        source = sources[
            self.choose(f"Syllabi for {course.name}", [f"{s.name} — version {s.version}" for s in sources])
        ]
        self.show_import(source)
        action = self.choose("Syllabus actions", ["Back / keep syllabus", "Remove this syllabus and its work"])
        if action == 0:
            self.say(f"Kept {source.name} — nothing was removed from {course.name}.")
            return
        plan = self.store.preview_source_removal(source.id)
        self.say(
            f"REMOVE {source.name} FROM {course.name}\nDismiss {len(plan.candidates)} pending suggestions and this source's class schedule.\nRemove {len(plan.remove)} saved items. Keep {len(plan.keep)} items shared with other sources as drafts for review."
        )
        for heading, items in [
            ("Dismiss suggestion", plan.candidates),
            ("Remove saved work", plan.remove),
            ("Keep; review merged work", plan.keep),
        ]:
            for item in items:
                self.say(f"{heading}: {self.label(item)}")
        self.say(
            f"Source history is retained. Importing the identical file again will not bring its suggestions back. Google events remain until you approve their deletion in {self.sync_menu}; repeat Sync for each calendar you used."
        )
        if self.proceed(
            f"Remove this syllabus from {course.name} and apply exactly this local preview",
            "Remove syllabus",
            cancel="Keep syllabus",
            declined=f"Syllabus kept — nothing was removed from {course.name}.",
        ):
            self.store.remove_source(plan)
            sent = sum(synced_anywhere(self.store, item) for item in plan.remove)
            self.say(
                f"Syllabus {source.name} removed: {len(plan.candidates)} suggestions dismissed, "
                f"{len(plan.remove)} saved items removed, {len(plan.keep)} shared items kept as drafts."
                + (
                    f" {sent} of them have Google events; {self.sync_menu} proposes their deletion for your approval."
                    if sent
                    else " None of the removed work was sent to Google, so Sync has nothing to delete."
                )
                + (f" Review the kept drafts in {self.saved_work_menu}." if plan.keep else "")
            )

    def show_import(self, source: Source, known: Source | None = None) -> None:
        pending = [
            i for i in self.store.candidates(source.course_id) if any(e.source_id == source.id for e in i.evidence)
        ]
        dated = sum(bool(i.day) for i in pending)
        schedules = [
            p for p in self.store.meeting_proposals(source.course_id, include_reviewed=True) if p.source_id == source.id
        ]
        warnings = [w for w in source.warnings if not (pending and w.startswith("No exact dated deadlines"))]
        open_schedule = any(p.source_id == source.id for p in self.store.meeting_proposals(source.course_id))
        if known and not pending and not open_schedule:
            self.say(
                f"This file was already imported (version {known.version}); nothing new to review. Nothing was sent."
            )
            return
        if known:
            self.say(f"This file was already imported (version {known.version}); nothing new was added.")
        pages = len(source.page_ocr)
        scanned = sum(source.page_ocr)
        read = f"Read {pages} page{'s' if pages != 1 else ''}" + (f" ({scanned} by OCR)" if scanned else "")
        self.say(
            f"Source: {source.name}, version {source.version}. {read}. {len(pending)} pending work "
            f"suggestion{'s' if len(pending) != 1 else ''}"
            f" ({dated} with a date, {len(pending) - dated} missing a date). Nothing was sent.\n" + "\n".join(warnings)
        )
        for proposal in schedules:
            for pattern in proposal.patterns:
                self.say(
                    f"Detected classes: {', '.join(DAY_NAMES[d] for d in pattern.weekdays)} {pattern.start or '?'}–{pattern.end or '?'}"
                )
            if proposal.dated:
                self.say(f"Detected {len(proposal.sessions)} dated class sessions.")
            self.say(f"Open {self.meetings_menu} to confirm semester dates and times, or review this schedule again.")
        if not schedules:
            self.say(
                "No class schedule detected in this source. Paste labeled lecture times or add a meeting manually."
            )
        if pending:
            self.say(f"Open {self.inbox_menu} for exams and deadlines. Class meetings are reviewed separately.")

    def import_add(self) -> None:
        course = self.course()
        self.submenu(
            "Import / Add work",
            [
                ("PDF or UTF-8 text/Markdown", lambda: self.import_from_file(course)),
                ("Paste announcement", lambda: self.import_pasted(course)),
                ("Add manually", lambda: self.add_manual_work(course)),
            ],
        )

    def import_from_file(self, course: Course) -> None:
        path = self.file_path(self.file_prompt)
        known = self.known_source(course, path.read_bytes())
        if (source := self.read_source(course, path)) is not None:
            self.show_import(source, known)

    def import_pasted(self, course: Course) -> None:
        text = self.paste()
        known = self.known_source(course, pasted_identity(text))
        self.show_import(import_text(self.store, course, text), known)

    cancel_hint = "press Ctrl+C to cancel"
    match_hint = "Use Match to existing work, or Correct proposal before keeping or merging."
    conflict_hint = "Open it in Review > Saved work, choose it, then Review remote conflict."
    file_prompt = "File path"

    def read_progress(self, page: int, total: int, ocr: bool) -> None:
        """Per-page progress while a file is read; only the slow scanned pages are announced."""
        if ocr:
            self.say(f"Reading page {page} of {total} (scanned page, using OCR)...")

    def read_source(self, course: Course, path: Path) -> Source | None:
        """Import a file with per-page progress. Cancelling between pages saves nothing from this file."""
        if path.suffix.lower() == ".pdf":
            self.say(
                f"Reading {path.name}. Scanned pages use OCR and can take about a minute; {self.cancel_hint} "
                "between pages. Saved work is not affected."
            )
        else:
            self.say(f"Reading {path.name}. Saved work is not affected.")
        try:
            return import_file(self.store, course, path, self.read_progress)
        except (KeyboardInterrupt, ReadCancelled):
            self.say("Import cancelled; nothing was saved from this file and your saved work is intact.")
            return None

    def known_source(self, course: Course, content: bytes) -> Source | None:
        import hashlib

        return self.store.find_source(course.id, hashlib.sha256(content).hexdigest())

    def add_manual_work(self, course: Course) -> None:
        title, kind, *when = self.sequence([self.title_step(), self.kind_step(), *self.date_steps(course)])
        day, start, end = self.as_dates(*when)
        if not self.confirm_not_duplicate(course, title, day, start, kind=kind, end=end):
            return
        label = "Save and confirm this dated work (ready for Sync)" if day else "Save this draft (it needs a date)"
        if self.proceed(label, "Save", cancel="Don't save", declined="Not saved — nothing was changed."):
            item = add_manual(self.store, course, title, day, start, end, kind, reviewed=bool(day))
            self.say(
                f"Saved {item.title} ({'confirmed' if day else 'draft, needs a date'}). " + saved_note(self.store, item)
            )

    def confirm_class_fits(
        self, course: Course, title: str, day: str | None, start: str | None, end: str | None, ignore: str | None
    ) -> bool:
        """A class added by hand that overlaps a saved class on the same day is asked about, not saved silently."""
        probe = WorkItem(
            ignore or new_id(), course.id, title, kind="meeting", day=day, start=start, end=end, all_day=start is None
        )
        clashes = self.store.meeting_conflicts(probe, self.store.items(course.id))
        if not clashes:
            return True
        self.say(f"A saved class already overlaps that time on {day}:")
        for saved in clashes:
            self.say("  " + self.label(saved))
        return self.proceed(
            "Save an overlapping class anyway",
            "Save another class",
            cancel="Don't save",
            declined="Not saved — the existing class was kept.",
            default=False,
        )

    def confirm_not_duplicate(
        self,
        course: Course,
        title: str,
        day: str | None,
        start: str | None,
        ignore: str | None = None,
        *,
        kind: str | None = None,
        end: str | None = None,
    ) -> bool:
        same = duplicate_of(self.store.items(course.id), title, day, start, ignore=ignore)
        if same is None:
            return kind != "meeting" or not day or self.confirm_class_fits(course, title, day, start, end, ignore)
        self.say(f"Saved work already exists with this title, date and time: {self.label(same)}")
        return self.proceed(
            f"Save a second copy of {same.title} on {day}",
            "Save another copy",
            cancel="Don't save",
            declined="Not saved — the existing item was kept.",
            default=False,
        )

    def kind(self, default: str = "assignment") -> Kind:
        kinds: list[Kind] = ["assignment", "exam", "other", "group", "meeting"]
        while True:
            answer = self.ask("Kind (assignment/exam/other/group/meeting)", default).strip().lower()
            for kind in kinds:
                if answer == kind:
                    return kind
            self.say("Choose one of the listed kinds: assignment, exam, other, group, meeting.")

    def title_step(self, label: str = "Work title", current: str | None = None) -> Step:
        return lambda previous, _: self.value(label, clean_title, previous or current)

    def kind_step(self, current: str = "assignment") -> Step:
        return lambda previous, _: self.kind(previous or current)

    def date_steps(self, course: Course, item: WorkItem | None = None) -> list[Step]:
        """Date, start and end as three chained questions; `-` leaves a field out (Needs date, all-day, point).
        Times are checked against the course zone as they are typed, so a daylight-saving gap is refused here."""

        def clock_value(label: str, day: str) -> Callable[[str], str]:
            return lambda value: (
                value if value == "-" else check_wall_time(day, parse_clock(value, label), course.timezone, label)
            )

        def day(previous: Any, _: list[Any]) -> str:
            return self.value(
                "Date YYYY-MM-DD (use - for Needs date)",
                lambda value: value if value == "-" else parse_day_text(value, "Date"),
                previous or (item.day if item and item.day else "-"),
                blank="-",
            )

        def start(previous: Any, so_far: list[Any]) -> str | Quiet:
            if so_far[-1] == "-":
                return Quiet("-")
            return self.value(
                "Start HH:MM (use - for all-day)",
                clock_value("Start time", so_far[-1]),
                previous or (item.start if item and item.start else "-"),
                blank="-",
            )

        def end(previous: Any, so_far: list[Any]) -> str | Quiet:
            if "-" in so_far[-2:]:
                return Quiet("-")

            def parse(value: str) -> str:
                value = clock_value("End time", so_far[-2])(value)
                if value != "-" and value <= so_far[-1]:
                    raise ValueError("End must be later than the start on the same day")
                return value

            return self.value(
                "End HH:MM (use - for a point deadline)",
                parse,
                previous or (item.end if item and item.end else "-"),
                blank="-",
            )

        return [day, start, end]

    @staticmethod
    def as_dates(day: str, start: str, end: str) -> tuple[str | None, str | None, str | None]:
        if day == "-":
            return None, None, None
        return day, None if start == "-" else start, None if start == "-" or end == "-" else end

    def label(self, item: WorkItem) -> str:
        course = self.store.course(item.course_id)
        if item.day:
            date_label = item.day + (f" {item.start} {course.timezone}" if item.start else "")
        else:
            date_label = f"date missing (time {item.start} found)" if item.start else "Needs date"
        return f"[{course.name}/{COLORS[course.color]}] {item.title} | {date_label} | {'Important' if item.important else 'Not important'} | {'Done' if item.done else 'Not done'} | {self.status_text(item)}"

    @staticmethod
    def status_text(item: WorkItem) -> str:
        if item.review_status == "removed":
            return "removed"
        if item.review_status == "confirmed":
            return "confirmed" if item.date_status == "resolved" else "confirmed, date to re-check"
        if not item.day or item.date_status == "needs_date":
            return "draft, needs a date"
        return "draft, date needs your confirmation"

    def show(self, item: WorkItem, details: bool = False) -> None:
        self.say(self.label(item))
        course = self.store.course(item.course_id)
        representation = (
            "all-day, exclusive next-day end"
            if item.all_day
            else f"{item.start} to {item.end or str(course.point_minutes) + ' minutes later (point deadline)'}"
        )
        reminder = item.reminder_minutes
        if reminder is None and item.all_day:
            reminder_label = (
                "09:00 on the previous local day (course default)"
                if course.all_day_reminders
                else "off (course default)"
            )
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
        self.show_evidence([item], details)
        for warning in item.warnings:
            self.say("Review note: " + warning)
        target = self.store.setting("target")
        if target:
            mapping = self.store.mapping(item.id, Target(**target).key)
            if mapping:
                self.say("Selected-target sync: " + mapping["outcome"])

    def show_evidence(self, items: Sequence[WorkItem], details: bool = True) -> None:
        """What each item was read from: one plain sentence, or with `details` the whole source line, how the
        date was inferred and the file fingerprint. The same evidence is printed once however many items share it."""
        printed: set[tuple[str, int | None, str, str]] = set()
        for item in items:
            for e in item.evidence:
                if (key := (e.source_id, e.page, e.context, e.inference)) in printed:
                    continue
                printed.add(key)
                source = self.store.source(e.source_id)
                removed = (
                    " [removed syllabus; check any merged details]" if self.store.source_removed(source.id) else ""
                )
                self.say(
                    f"Source: {source.name}{removed}{f' v{source.version}' if source.page_ocr else ''}, "
                    f"{f'page {e.page}' if e.page else 'typed in'}{', read by OCR' if e.ocr else ''}"
                    f"{f', SHA-256 {source.digest[:12]}' if details else ''}\n  "
                    + (
                        f"{e.context}\n  {e.inference}"
                        if details
                        else evidence_line(e, item.title, source.name) + (f"\n  {e.inference}" if e.inference else "")
                    )
                )

    def review(self) -> None:
        course = self.course()
        self.submenu(
            "Review",
            [
                (name, lambda mode=mode: self.review_list(course, mode))
                for mode, name in enumerate(["Import proposals", "Saved work", "Needs dates", "Removed work"])
            ]
            + [("Class meetings", lambda: review_meetings(self))],
        )

    def review_list(self, course: Course, mode: int) -> None:
        if mode == 0:
            items = self.store.candidates(course.id)
        else:
            items = [
                i
                for i in self.store.items(course.id)
                if (i.review_status == "removed") == (mode == 3)
                and (mode != 2 or not i.day or i.date_status == "needs_date")
            ]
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
        existing = [i for i in self.store.items(candidate.course_id) if i.review_status != "removed"]
        matches = suggested_matches(candidate, existing)
        for match in matches:
            self.say("Possible existing match (requires your decision): " + self.label(match))
        action = self.choose(
            "Proposal — existing corrections are preserved until you decide",
            [
                "Keep as new draft",
                "Match to existing work",
                "Discard proposal",
                "Leave pending",
                "Correct proposal before keeping or merging",
                "Keep and confirm (date looks right)",
            ],
        )
        if action == 0:
            if not matches or self.proceed(
                "Possible matches exist. Save as a separate work item anyway",
                "Save as separate item",
                cancel="Don't save",
                declined="Not saved — the proposal is still pending.",
                default=False,
            ):
                self.store.decide_candidate(candidate, candidate)
                self.say(f"Kept {candidate.title} as a draft. Confirm it in {self.saved_work_menu} before Sync.")
        elif action == 1:
            self.merge_proposal(candidate, existing)
        elif action == 2:
            if self.proceed(
                "Discard this proposal",
                "Discard proposal",
                cancel="Keep proposal",
                declined="Proposal kept — nothing was discarded.",
            ):
                self.store.decide_candidate(candidate, None)
                self.say(f"Discarded proposal: {candidate.title}.")
        elif action == 3:
            self.say(f"Left pending: {candidate.title}. Open {self.inbox_menu} whenever you are ready to decide.")
        elif action == 4:
            self.correct_pending(candidate)
        else:
            self.keep_and_confirm(candidate, matches)

    def merge_proposal(self, candidate: WorkItem, existing: list[WorkItem]) -> None:
        if not existing:
            self.say("No existing work to match; keep this as a new draft.")
            return
        old = existing[
            self.choose("Choose the same task (including manually entered work)", [self.label(i) for i in existing])
        ]
        self.show(old)
        self.say(
            f"Proposed date/time: {candidate.day or 'Needs date'} {candidate.start or 'all-day'} {candidate.end or ''}\nExisting date/time: {old.day or 'Needs date'} {old.start or 'all-day'} {old.end or ''}"
        )
        options = ["Keep my fields; attach new evidence"]
        if candidate.day:  # An undated proposal has no date to accept.
            options.append("Accept proposed date/time; retain my title and organization")
        decision = self.choose("Merge decision", [*options, "Cancel"])
        if decision == len(options):
            self.say("Merge cancelled — the proposal is still pending.")
        elif self.proceed(
            "Save this merge as a draft for review",
            "Save merge as draft",
            cancel="Don't merge",
            declined="Merge not saved — the proposal is still pending.",
        ):
            merge_candidate(self.store, candidate, old, decision == 1)
            self.say(f"Merged into {old.title} as a draft. Confirm it in {self.saved_work_menu} before Sync.")

    def correct_pending(self, candidate: WorkItem) -> None:
        title, kind, *when = self.sequence(
            [
                self.title_step("Proposed title", candidate.title),
                self.kind_step(candidate.kind),
                *self.date_steps(self.store.course(candidate.course_id), candidate),
            ]
        )
        day, start, end = self.as_dates(*when)
        corrected = replace(
            candidate,
            title=title,
            kind=kind,
            day=day,
            start=start,
            end=end,
            all_day=start is None,
            date_status="needs_review" if day else "needs_date",
        )
        self.show(corrected)
        if self.proceed(
            "Save the corrected proposal in the inbox without merging yet",
            "Save corrected proposal",
            cancel="Don't save",
            declined="Correction not saved — the proposal is unchanged.",
        ):
            correct_proposal(self.store, candidate, corrected)
            self.say(
                f"Corrected proposal saved: {corrected.title}. It is still pending; decide it in {self.inbox_menu}."
            )

    def keep_and_confirm(self, candidate: WorkItem, matches: list[WorkItem]) -> None:
        """Save a valid dated proposal as confirmed work in one step; ambiguous or invalid ones stay pending."""
        course = self.store.course(candidate.course_id)
        if matches:
            self.say(f"Possible matches exist, so this cannot be confirmed automatically. {self.match_hint}")
            return
        try:
            approved = confirm_item(self.store, candidate, course)
        except ValueError as error:
            self.say(f"Cannot confirm this proposal yet: {error}. It is still pending.")
            return
        day_note = " ".join(w for w in candidate.warnings if "year" in w.casefold())
        self.say(
            f"{approved.title}: {approved.day} {approved.start or 'all-day'} ({course.timezone}). {day_note}".strip()
        )
        if self.proceed(
            "Save this proposal as confirmed work",
            "Save and confirm",
            cancel="Don't save",
            declined="Not saved — the proposal is still pending.",
        ):
            self.store.decide_candidate(candidate, replace(approved, revision=1))
            self.say(f"Saved and confirmed {approved.title}. " + saved_note(self.store, approved))

    def finish_save(self, previous: WorkItem, updated: WorkItem, result: str) -> None:
        note = saved_note(self.store, updated)
        if updated.review_status not in {"confirmed", "removed"} and synced_anywhere(self.store, previous):
            note += " Its Google event keeps the earlier details until you confirm this revision and Sync."
        self.say(f"{result} No calendar write occurred. {note}")

    def edit_menu(self, item: WorkItem) -> None:
        action = self.choose(
            "Work actions",
            [
                "Edit title/date/time/kind",
                "Importance / tags / done / reminder",
                "Confirm date and representation",
                "Remove (preview calendar deletion later)",
                "Restore removed work as draft",
                "Review remote conflict",
                "Mark done / not done",
                "Back",
            ],
        )
        if action == 7:
            self.say("Back: nothing changed.")
            return
        if action == 5:
            self.remote_conflict(item)
            return
        course = self.store.course(item.course_id)
        changes = {
            0: self.change_fields,
            1: self.change_organization,
            2: self.change_confirm,
            3: self.change_removal,
            4: self.change_restore,
            6: self.change_done,
        }
        change = changes[action](item, course)
        if change is None:
            return
        updated, result, ask, verb = change
        self.show(updated)
        if self.proceed(ask, verb, cancel="Don't save", declined="Not saved — nothing was changed."):
            if action == 0:
                save_correction(self.store, item, updated)
            else:
                self.store.save_item(updated, item.revision)
            self.finish_save(item, updated, result)

    def change_fields(self, item: WorkItem, course: Course) -> tuple[WorkItem, str, str, str] | None:
        if item.review_status == "removed":
            raise ValueError("Restore removed work before editing")
        title, kind, *when = self.sequence(
            [self.title_step("Title", item.title), self.kind_step(item.kind), *self.date_steps(course, item)]
        )
        day, start, end = self.as_dates(*when)
        if (title, kind, day, start, end) == (item.title, item.kind, item.day, item.start, item.end):
            self.say("No changes to save.")
            return None
        if not self.confirm_not_duplicate(course, title, day, start, ignore=item.id, kind=kind, end=end):
            return None
        updated = saved_form(
            self.store, item, course, title=title, kind=kind, day=day, start=start, end=end, all_day=start is None
        )
        if day:
            return updated, "Saved and confirmed.", "Save and confirm this change", "Save and confirm"
        return updated, "Saved as a draft that needs a date.", "Save this change (it needs a date)", "Save draft"

    def change_organization(self, item: WorkItem, course: Course) -> tuple[WorkItem, str, str, str] | None:
        if item.review_status == "removed":
            raise ValueError("Restore removed work before organizing")
        important, tags, done, reminder = self.sequence(
            [
                held(item.important, lambda v: self.yes("Important", v)),
                held(
                    item.tags, lambda v: self.value("Comma-separated tags (- clears)", parse_tags, ", ".join(v) or "-")
                ),
                held(item.done, lambda v: self.yes("Done", v)),
                held(
                    item.reminder_minutes,
                    lambda v: self.value(
                        "Reminder minutes (default or -1 off)", parse_reminder, "default" if v is None else str(v)
                    ),
                ),
            ]
        )
        if (important, tags, done, reminder) == (item.important, item.tags, item.done, item.reminder_minutes):
            self.say("No changes to save.")
            return None
        updated = keep_state(
            self.store, item, course, important=important, tags=tags, done=done, reminder_minutes=reminder
        )
        return updated, "Saved.", "Save this change", "Save"

    def change_confirm(self, item: WorkItem, course: Course) -> tuple[WorkItem, str, str, str] | None:
        if item.review_status == "confirmed":
            self.say("Already confirmed; nothing to change.")
            return None
        updated = confirm_item(self.store, item, course)
        self.say(
            "Confirm the shown source, course year, date, time zone, all-day/point-duration choice, and reminder plan."
        )
        return updated, "Confirmed locally.", "Confirm this work", "Confirm"

    def change_removal(self, item: WorkItem, course: Course) -> tuple[WorkItem, str, str, str] | None:
        if item.review_status == "removed":
            self.say("Already removed; nothing to change.")
            return None
        return revise(item, review_status="removed"), "Marked for removal.", "Remove this work locally", "Remove work"

    def change_restore(self, item: WorkItem, course: Course) -> tuple[WorkItem, str, str, str] | None:
        if item.review_status != "removed":
            raise ValueError("This work is not removed")
        if not self.confirm_restore(item):
            return None
        return revise(item), "Restored as a draft.", "Restore this work as a draft", "Restore"

    def change_done(self, item: WorkItem, course: Course) -> tuple[WorkItem, str, str, str] | None:
        updated = toggled_done(self.store, item, course)
        if updated.done:
            return updated, "Marked done.", "Mark this work done", "Mark done"
        return updated, "Marked not done.", "Mark this work not done", "Mark not done"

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
        return self.proceed(
            "Restore this class anyway",
            "Restore the second class",
            cancel="Keep removed",
            declined="Not restored — the class stays removed and nothing was changed.",
            default=False,
        )

    def week(self) -> None:
        timezone = self.value("Weekly display time zone", parse_timezone, self.course().timezone)
        selected = self.value(
            "Any date in the week (YYYY-MM-DD)",
            lambda text: parse_day(text, "Week date"),
            self.now().astimezone(zone(timezone)).date().isoformat(),
        )
        include_done = self.yes("Include done work in the selected week", True)
        view = self.show_week(timezone, selected, include_done)
        available = list(
            dict.fromkeys(
                (
                    *view.week,
                    *view.overdue,
                    *view.needs_review,
                    *view.needs_dates,
                    *(f.item for f in view.sync_failures),
                )
            )
        )
        if not (available and self.yes("Edit or complete work from this view")):
            self.say("Weekly review finished; nothing was changed.")
            return
        item = available[self.choose("Choose work", [self.label(i) for i in available])]
        self.show(item)
        self.edit_menu(item)
        self.say("Updated view:")
        self.show_week(timezone, selected, include_done)

    def show_week(self, timezone: str, selected: date, include_done: bool):
        view = weekly_view(self.store, self.now(), timezone, selected, include_done)
        self.say(f"Week of {view.start} through {view.end - timedelta(days=1)} ({timezone})")
        self.say(
            "Timed entries show their course-local time zone; week membership uses the selected display zone. All-day entries retain their date."
        )
        for warning in view.warnings:
            self.say("Check: " + warning)
        for title, items in [
            ("Selected week", view.week),
            ("Overdue unfinished deadlines (after their end)", view.overdue),
            ("Needs review (dated drafts, never overdue)", view.needs_review),
            ("Needs dates (never overdue)", view.needs_dates),
        ]:
            self.say(title + (f" — {len(items)}" if items else " — none"))
            names = [self.store.course(i.course_id).name for i in items]
            for course_name in dict.fromkeys(names):
                if len(set(names)) > 1:
                    self.say(f"  {course_name}")
                for item, name in zip(items, names):
                    if name == course_name:
                        self.say("  " + self.label(item))
        self.say("Sync failures / pending operations (all dates, including removed work)")
        for failure in view.sync_failures:
            self.say(f"  {self.label(failure.item)}\n    {failure.target}: {failure.message}")
        return view

    def connections(self) -> None:
        finished = (
            self.simulated_connections() if isinstance(self.provider, SimulatedProvider) else self.google_connections()
        )
        if finished:
            return
        if self.provider is None:
            raise ValueError("Connect Google Calendar first")
        self.pick_calendar(self.provider)

    def simulated_connections(self) -> bool:
        """The simulated menu; True when its action was the whole job."""
        action = self.choose(
            "Simulation connection (no Google account)",
            ["Select writable test calendar", "Disconnect (preserve mappings)", "Clear app events through date"],
        )
        if action == 2:
            self.clear_calendar()
        elif action == 1:
            self.store.set_setting("target", None)
            self.say("Calendar disconnected; no calendar is selected now. Local work and sync mappings are kept.")
        return action != 0

    def google_connections(self) -> bool:
        action = self.choose(
            "Google Calendar",
            [
                "Use saved login / choose calendar",
                "Sign in or reconnect",
                "Disconnect and remove saved authorization",
                "Reminder setup help",
                "Clear app events through date",
            ],
        )
        if action == 4:
            self.clear_calendar()
        elif action == 3:
            self.say(
                "Google delivers popup reminders after the terminal exits. Keep calendar.google.com open with Settings > Notification settings > Alerts, or enable Calendar notifications in your mobile app and OS. Browser desktop notifications also need site permission. Focus/Do Not Disturb can suppress delivery. Test on your device. See docs/google-calendar.md."
            )
        elif action == 2:
            self.disconnect_google()
        else:
            self.sign_in(login=action == 1)
        return action >= 2

    def disconnect_google(self) -> None:
        if self.proceed(
            "Remove this app's saved Google login on this computer; keep events, local work and mappings",
            "Disconnect",
            cancel="Stay connected",
            declined="Still connected — nothing was changed.",
        ):
            connection = self.connection or GoogleConnection(
                Path(self.store.setting("google_client") or default_client_path())
            )
            result = connection.disconnect(self.store.setting("google_account"))
            self.provider = None
            self.store.set_setting("google_client", None)
            self.store.set_setting("google_account", None)
            self.store.set_setting("target", None)
            self.say(result.message)

    def sign_in(self, *, login: bool) -> None:
        path = self.file_path(
            "Google Desktop credentials JSON file",
            str(self.connection.client_path if self.connection else default_client_path()),
            files="credentials",
        )
        connection = GoogleConnection(path)
        while True:
            try:
                provider = connection.open(login=login, write=self.say)
                break
            except SignInTimedOut:
                if not self.proceed(
                    "Sign-in timed out. Try again",
                    "Try signing in again",
                    cancel="Stop signing in",
                    declined="Sign-in stopped — Google was not connected.",
                ):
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

    def pick_calendar(self, provider: Provider) -> None:
        targets = provider.calendars()
        if not any(t.writable for t in targets):
            raise ValueError(
                "This account has no writable calendars. Connect an account with permission to edit a calendar."
            )
        target = targets[
            self.choose(
                "Choose a calendar",
                [f"{t.name} — {t.account} — {'writable' if t.writable else 'read-only'}" for t in targets],
                disabled=frozenset(i for i, t in enumerate(targets) if not t.writable),
            )
        ]
        if self.proceed(
            "Select this target; previous mappings will be retained",
            f"Select {target.name}",
            cancel="Don't select",
            declined="Calendar not changed — nothing was selected.",
        ):
            chosen = select_target(self.store, provider, target.calendar_id)
            if note := unrecorded_warning(self.store, provider, chosen):
                self.say("Warning: " + note)
            self.say(
                f"Calendar selected: {chosen.name} ({chosen.account}). Nothing was sent; choose {self.sync_menu} when ready."
            )

    def clear_calendar(self, cutoff: date | None = None) -> int:
        if not isinstance(self.provider, ClearProvider) or not self.store.setting("target"):
            raise ValueError("Connect and select a calendar through Connections before clearing it")
        cutoff = cutoff or self.value(
            "Clear through date (inclusive YYYY-MM-DD)", lambda text: parse_day(text, "Clear-through date")
        )
        plan = preview_clear(self.store, self.provider, cutoff)
        self.describe_clear(plan)
        if plan.blocker:
            self.say(plan.blocker)
            return 1
        if plan.orphans:
            plan = self.include_orphans(plan, cutoff, self.provider)
        target, job = plan.target, plan.job
        pending = [e for e in job["events"] if e["status"] in {"pending", "retry"}]
        if not pending:
            self.say("No eligible events to clear.")
            return int(bool(plan.warnings))
        for entry in pending:
            self.say(self.clear_line(entry["remote"], target))
        self.say(f"{len(pending)} event(s) in this preview. Deletion removes their reminders too.")
        if (
            plan.previous
            and self.choose(
                "Unfinished clear",
                ["Resume remaining deletions", "Cancel remaining deletions (verify earlier results only)"],
            )
            == 1
        ):
            results = execute_clear(self.store, self.provider, plan, cancel=True)
        else:
            phrase = f"DELETE {target.calendar_id} THROUGH {job['cutoff']}"
            if not self.confirm_clear(phrase):
                self.say("Cancelled; no deletion was requested and no event was changed.")
                return 2
            results = execute_clear(self.store, self.provider, plan)
        for result in results:
            self.say(f"{result.status.upper()}: {result.title} — {result.message}")
        if self.store.clear_job(target.key):
            self.say("Clear unfinished. Run the command again or use Connections to resume/cancel before Sync.")
        return int(
            any(r.status in {"retry", "skipped"} for r in results)
            or bool(plan.warnings)
            or any(e["status"] == "skipped" for e in job["events"])
        )

    def describe_clear(self, plan: Any) -> None:
        target, job = plan.target, plan.job
        self.say(
            f"{'SIMULATION' if target.service == 'simulation' else 'GOOGLE CALENDAR'} — {target.name}\nAccount: {target.account}\nCalendar ID: {target.calendar_id}\nThrough {job['cutoff']} inclusive; the cutoff day is decided in the calendar's time zone, {target.timezone or 'UTC'} "
            "(an evening deadline can fall on the next day there)."
        )
        self.say(
            "Only app-created events are included. Local work remains; unchanged items will not be resent by Sync."
        )
        if plan.previous:
            self.say("Unfinished clear: resume its original cutoff or cancel remaining deletions.")
            for entry in job["events"]:
                if entry["status"] == "skipped":
                    self.say(
                        f"Previously skipped {entry['remote']['payload'].get('summary', entry['remote']['id'])}: {entry['message']}"
                    )
        for warning in plan.warnings:
            self.say(warning)

    def include_orphans(self, plan: Any, cutoff: date, provider: ClearProvider) -> Any:
        """Events this workspace has no record of stay out of the clear unless the student adds them."""
        self.say(
            f"{len(plan.orphans)} more app event(s) are NOT selected because this workspace has no record of them:"
        )
        for orphan in plan.orphans:
            self.say(f"  NOT SELECTED {orphan['title']} | {orphan['day']} | ID {orphan['id']} - {orphan['reason']}")
        if self.proceed(
            f"Also delete these {len(plan.orphans)} event(s)",
            f"Also include {len(plan.orphans)} event(s)",
            cancel="Leave them",
            default=False,
            declined=f"Left out — the {len(plan.orphans)} NOT SELECTED event(s) will not be deleted.",
        ):
            return preview_clear(self.store, provider, cutoff, frozenset(o["id"] for o in plan.orphans))
        return plan

    def clear_line(self, remote: dict[str, Any], target: Any) -> str:
        start = remote["payload"]["start"]
        display_start = start.get("date")
        if "dateTime" in start:
            display_start = (
                datetime.fromisoformat(start["dateTime"])
                .astimezone(zone(target.timezone or "UTC"))
                .isoformat(timespec="minutes")
            )
        return f"  DELETE {remote['payload'].get('summary', remote['id'])} | {display_start}{self.course_time(remote['payload'])} | ID {remote['id']}"

    def course_time(self, payload: dict[str, Any]) -> str:
        """The student's own course-local date and time for an app-created event, when it is known."""
        item_id = payload.get("extendedProperties", {}).get("private", {}).get("item")
        try:
            item = self.store.item(item_id) if item_id else None
            course = self.store.course(item.course_id) if item else None
        except ValueError:
            return ""
        if not item or not course or not item.day:
            return ""
        return f" (course time: {item.day} {item.start or 'all-day'} {course.timezone})"

    def waiting_for_review(self) -> str:
        """Say what Sync leaves out because it still needs review, and where to review it (all courses)."""
        dated = undated = suggestions = schedules = 0
        for course in self.store.courses():
            for item in self.store.items(course.id):
                if item.review_status == "draft":
                    if item.day:
                        dated += 1
                    else:
                        undated += 1
            suggestions += len(self.store.candidates(course.id))
            schedules += len(self.store.meeting_proposals(course.id))
        parts = []
        if dated or undated:
            found = [
                f"{n} {label}" for n, label in ((dated, "dated draft(s)"), (undated, "item(s) missing a date")) if n
            ]
            parts.append(f"{' and '.join(found)} in {self.saved_work_menu}")
        if suggestions:
            parts.append(f"{suggestions} import suggestion(s) in {self.inbox_menu}")
        if schedules:
            parts.append(f"{schedules} class schedule(s) in {self.meetings_menu}")
        if not parts:
            return ""
        return "Not sent until you review and confirm them: " + "; ".join(parts) + "."

    def sync(self) -> None:
        if not self.provider:
            self.connections()
            return
        if not self.store.setting("target"):
            if not self.proceed(
                "No calendar is selected yet. Choose one now",
                "Choose a calendar",
                cancel="Not now",
                declined="Sync skipped — no calendar is selected and nothing was sent.",
            ):
                return
            self.connections()
            if not self.store.setting("target"):
                self.say("No calendar was selected, so nothing was sent. Choose Sync again after selecting one.")
                return
        self.verify_calendar()
        plan = self.offer_cleared(preview(self.store, self.provider))
        lines = self.sync_lines(plan)
        counts = {
            kind: sum(op.kind == kind for op in plan.operations) for kind in ("create", "update", "delete", "reconcile")
        }
        summary = ", ".join(f"{n} {kind}" for kind, n in counts.items() if n) or "no changes"
        waiting = self.waiting_for_review()
        if not plan.operations:
            for line in lines:
                self.say(line)
            self.say("No approved changes. Needs dates, drafts, and unchanged items are not sent.")
            if waiting:
                self.say(waiting)
            return
        if waiting:
            self.say(waiting)
        if self.approve_preview(
            f"TOTAL: {summary} for {plan.target.name} ({plan.target.account}).",
            lines,
            "Apply exactly this preview to the selected calendar, including listed deletions",
            "Send these changes",
            "Don't send",
            "Cancelled — nothing was sent to the calendar.",
            default=not counts["delete"],
        ):
            self.send_changes(plan)

    def offer_cleared(self, plan: Any) -> Any:
        """Confirmed work that a calendar Clear deleted is not re-sent by Sync; say so and offer to send it again."""
        cleared = cleared_items(self.store, plan.target)
        if not cleared:
            return plan
        self.say(f"{len(cleared)} confirmed item(s) were cleared from this calendar earlier and are not sent again:")
        for item in cleared[:10]:
            self.say("  " + self.label(item))
        if len(cleared) > 10:
            self.say(f"  ... and {len(cleared) - 10} more")
        if not self.proceed(
            "Send the cleared items again? Nothing is sent until you approve the preview that follows",
            "Send cleared items again",
            cancel="Leave them cleared",
            declined="Left cleared: they stay confirmed on your list and are not sent.",
            default=False,
        ):
            return plan
        send_cleared_again(self.store, plan.target, cleared)
        self.say(f"{len(cleared)} cleared item(s) will appear as new events in the preview below.")
        if self.provider is None:
            raise ValueError("Connect Google Calendar first")
        return preview(self.store, self.provider)

    def sync_lines(self, plan: Any) -> list[str]:
        service = "SIMULATION ONLY" if plan.target.service == "simulation" else "GOOGLE CALENDAR"
        lines = [
            f"{service} — target: {plan.target.name}, account {plan.target.account}, ID {plan.target.calendar_id}, time zone {plan.target.timezone or 'course default'}"
        ]
        lines += ["Needs attention before sending: " + warning for warning in plan.warnings]
        today = self.now().date().isoformat()
        for op in plan.operations:
            lines.append(f"  {op.kind.upper()}: {op.title} (revision {op.revision})")
            payload = op.payload
            if op.kind == "delete" and not payload:
                payload = (op.before or {}).get("last_payload")
            if (
                op.kind == "create"
                and payload
                and str(payload.get("start", {}).get("dateTime") or payload.get("start", {}).get("date", "9"))[:10]
                < today
            ):
                lines.append(
                    "    Note: this date is in the past; the event is created for the record and its reminder cannot fire."
                )
            earlier = (op.before or {}).get("last_payload")
            if op.kind == "update" and payload and earlier:
                lines += self.diff_lines(earlier, payload)
            elif payload:
                lines += self.event_lines(payload)
            if op.kind == "reconcile":
                pending = (op.before or {})["pending"]
                lines.append(
                    f"    Previously authorized {pending['kind'].upper()}, revision {pending['revision']}.\n    Reconcile that operation; changed local drafts are not sent."
                )
                if pending["payload"]:
                    lines += self.event_lines(pending["payload"])
        return lines

    def send_changes(self, plan: Any) -> None:
        if self.provider is None:
            raise ValueError("Connect Google Calendar first")
        try:
            results = execute(self.store, self.provider, plan)
        except KeyboardInterrupt:
            self.say(
                "Interrupted during Sync. Some changes may already have been written. Run Sync again to reconcile; "
                "it will show exactly what remains."
            )
            return
        practice = plan.target.service == "simulation"
        for result in results:
            message = result.message.replace(" in Google", " in the practice calendar") if practice else result.message
            self.say(f"{result.title}: {result.status} — {message}")
            if result.link:
                self.say("  Open event: " + result.link)
        done = sum(r.status == "success" for r in results)
        self.say(
            f"Sync finished: {done} of {len(results)} changes succeeded"
            + (f"; {len(results) - done} need attention (run Sync again to retry)." if done < len(results) else ".")
        )

    def approve_preview(
        self, summary: str, lines: list[str], prompt: str, action: str, cancel: str, declined: str, *, default: bool
    ) -> bool:
        for line in lines:
            self.say(line)
        self.say(summary)
        return self.proceed(prompt, action, cancel=cancel, declined=declined, default=default)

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
            self.say(f"Changed outside the app: {finding.title} - {finding.detail}. {self.conflict_hint}")
        for warning in report.warnings:
            self.say("Note: " + warning)

    def export_ics(self) -> None:
        counts = course_counts(self.store)
        chosen = None
        if len(counts) > 1:
            pick = self.choose(
                "Courses to export",
                [
                    f"All courses ({sum(n for _, n in counts)} events)",
                    *(f"{c.name} — {c.term} {c.year} ({n} events)" for c, n in counts),
                ],
            )
            chosen = {counts[pick - 1][0].id} if pick else None
        exported = build_calendar(self.store, self.now(), chosen)
        content, count = exported.content, exported.count
        for message in exported.skipped:
            self.say("Skipped, could not be built: " + message)
        if not count and not self.proceed(
            "There are no confirmed dated events to export yet. Write an empty calendar file anyway",
            "Write empty file",
            cancel="Don't write",
            default=False,
            declined="Not exported — no file was written. Confirm dated work first.",
        ):
            return
        self.say(
            f"Export {count} confirmed dated events{' from the selected course' if chosen else ' across all courses'}. This is a file snapshot; importing it does not establish Google sync mappings. Calendar importers may ignore alarms/colors and may duplicate repeated imports. Prefer direct Sync for managed updates and verified reminders."
        )
        path = self.value("Output .ics path", self.ics_target)
        if self.proceed(
            f"{'Replace existing' if path.exists() else 'Write'} file {path}",
            "Replace file" if path.exists() else "Write file",
            cancel="Keep existing file" if path.exists() else "Don't write",
            declined="Not exported — no file was written or replaced.",
            default=not path.exists(),  # Enter never overwrites a file that is already there
        ):
            try:
                save_calendar(path, content)
            except OSError as error:
                self.say(
                    f"Could not write {path}: {error.strerror or 'the folder is not writable'}. The file may be open "
                    "in another program, or the folder may be read-only. Close it or choose another name; nothing was exported."
                )
                return
            self.say(f"Exported {count} events to {path}.")

    @staticmethod
    def ics_target(text: str) -> Path:
        path = expanded_path(text).resolve()
        if path.suffix.lower() != ".ics":
            raise ValueError("Use a filename ending in .ics, for example calendar.ics")
        if path.is_dir():
            raise ValueError("This is a folder. Add a filename ending in .ics")
        if not path.parent.is_dir():
            raise ValueError(f"The folder {path.parent} does not exist. Choose an existing folder.")
        if path.stem.upper() in WINDOWS_RESERVED or any(c in path.name for c in '<>:"|?*'):
            raise ValueError(f"'{path.name}' is not a usable filename on Windows. Pick a different name.")
        return path

    def show_event(self, payload: dict[str, Any]) -> None:
        for line in self.event_lines(payload):
            self.say(line)

    def diff_lines(self, before: dict[str, Any], after: dict[str, Any]) -> list[str]:
        """Only what an update changes: one before -> after line per field, then the description line by line."""
        old, new = dict(self.event_fields(before)), dict(self.event_fields(after))
        lines = [
            f"    Changed {name}: {old.get(name, 'none')}  ->  {new.get(name, 'none')}"
            for name in dict.fromkeys((*old, *new))
            if old.get(name) != new.get(name)
        ]
        before_text, after_text = self.event_description(before), self.event_description(after)
        if before_text != after_text:
            lines.append("    Changed description:")
            for line in difflib.unified_diff(before_text.splitlines(), after_text.splitlines(), lineterm="", n=0):
                if line[:3] not in {"---", "+++"} and not line.startswith("@@"):
                    lines.append(f"      {line[0]} {line[1:]}")
        return lines or ["    Changed: nothing visible here (organization details only)."]

    @staticmethod
    def event_description(payload: dict[str, Any]) -> str:
        return payload.get("description") or "No description"

    @staticmethod
    def event_fields(payload: dict[str, Any]) -> list[tuple[str, str]]:
        fields = [("Title", payload.get("summary", "Untitled event"))]
        for name in ("start", "end"):
            value = payload.get(name, {})
            fields.append(
                (name.title(), f"{value.get('date', value.get('dateTime', 'unspecified'))} {value.get('timeZone', '')}")
            )
        fields.append(("Color", COLORS.get(payload.get("colorId", ""), "provider default")))
        reminders = payload.get("reminders", {})
        fields.append(
            (
                "Reminders",
                "calendar default"
                if reminders.get("useDefault")
                else ", ".join(f"{r['minutes']} minutes before ({r['method']})" for r in reminders.get("overrides", []))
                or "off",
            )
        )
        if "transparency" in payload:
            visibility = "Private; shown as " + ("Busy" if payload["transparency"] == "opaque" else "Free")
            fields.append(("Visibility", visibility))
        return fields

    def event_lines(self, payload: dict[str, Any]) -> list[str]:
        """The event as the student will see it; every description line keeps the same indent."""
        fields = self.event_fields(payload)
        lines = ["    " + fields[0][1], *(f"    {name}: {text.strip()}" for name, text in fields[1:])]
        return lines + ["    " + line for line in self.event_description(payload).splitlines()]

    def remote_conflict(self, item: WorkItem) -> None:
        if not self.provider:
            raise ValueError("Connect a provider first")
        remote = inspect_conflict(self.store, self.provider, item.id)
        self.say(f"Current remote version: {remote.version if remote else 'missing'}")
        if remote:
            self.show_event(remote.payload)
        else:
            self.say("A later Sync would propose recreation.")
        if self.proceed(
            "Use this reviewed version for the next Sync preview (allow local overwrite/recreation)",
            "Use this version",
            cancel="Not now",
            declined="Remote version not accepted — nothing was changed.",
        ):
            accept_remote_version(self.store, self.provider, item.id, remote)
            self.say("Remote version accepted. Choose Sync to preview the resulting changes; nothing was sent.")


def run_session(
    directory: Path,
    *,
    simulate: bool = False,
    setup: bool = False,
    clear_through: date | None = None,
    terminal_factory: Callable[..., Terminal] = Terminal,
    write: Callable[[str], None] = print_line,
) -> int:
    """Own connections on the calling thread; both interfaces use these workflows."""
    store = simulation = connection = terminal = None
    try:
        if simulate:
            write(f"Practice mode: this workspace is {directory}. It is separate from any real saved work.")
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
            except (ValueError, ProviderError) as error:
                write(f"Cannot clear the calendar: {error}")
                return 1
            except (Back, EOFError, KeyboardInterrupt):
                write("Clear cancelled; any saved progress is retained for retry.")
                return 2
        return terminal.run(setup=setup or (not simulate and not store.courses()))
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


def cli_date(text: str) -> date:
    try:
        return parse_day(text, "--clear-through date")
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from None


def data_dir_argument(text: str) -> Path:
    if not text.strip():
        raise argparse.ArgumentTypeError("--data-dir needs a folder path, but it was empty")
    return Path(text)


def configure_streams() -> None:
    """Never crash on a title the console code page cannot print; piped output is UTF-8."""
    for stream, piped in (
        (sys.stdout, not sys.stdout.isatty()),
        (sys.stderr, not sys.stderr.isatty()),
        (sys.stdin, not sys.stdin.isatty()),
    ):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            encoding = "utf-8-sig" if stream is sys.stdin else "utf-8"  # a BOM must not become part of an answer
            try:
                reconfigure(encoding=encoding, errors="replace") if piped else reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


def main() -> int:
    configure_streams()
    parser = argparse.ArgumentParser(
        description="Review syllabus work and explicitly sync approved deadlines to Google Calendar"
    )
    parser.add_argument("--data-dir", type=data_dir_argument, help="Override the OS user-data directory")
    parser.add_argument(
        "--simulate",
        action="store_true",
        help=f"Practice with a local fake calendar in its own '{PRACTICE_FOLDER}' folder (unless --data-dir is "
        "given); never contacts Google and never opens your real saved work",
    )
    parser.add_argument(
        "--plain", action="store_true", help="Use numbered text prompts instead of the interactive interface"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--setup", action="store_true", help="Run guided Google and course setup again")
    mode.add_argument(
        "--clear-through",
        type=cli_date,
        metavar="YYYY-MM-DD",
        help="Preview and confirm clearing app-created events through this date",
    )
    args = parser.parse_args()
    try:
        directory = args.data_dir or (data_directory() / PRACTICE_FOLDER if args.simulate else data_directory())
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    if directory.exists() and not directory.is_dir():
        print(f"--data-dir {directory} is a file, not a folder. Choose a folder for saved work.", file=sys.stderr)
        return 1
    use_data_directory(directory)
    configure_logging(directory)
    if not args.plain and sys.stdin.isatty() and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        from syllabus_app.tui import CalendarApp

        result = CalendarApp(
            directory, simulate=args.simulate, setup=args.setup, clear_through=args.clear_through
        ).run()
        if not result:
            print("Saved work is ready for next time.")
        return result or 0
    return run_session(directory, simulate=args.simulate, setup=args.setup, clear_through=args.clear_through)


if __name__ == "__main__":
    raise SystemExit(main())
