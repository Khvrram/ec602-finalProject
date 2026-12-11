"""Interactive terminal presentation over the shared local/Google workflows."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from threading import Event
from typing import Any, Callable, cast

from rich.text import Text
from textual import on
from textual.css.query import NoMatches
from textual.widget import Widget
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.events import Resize
from textual.message import Message
from textual.widgets import Footer, Header, Input, LoadingIndicator, RichLog, Static
from textual.worker import Worker, WorkerState

from syllabus_app.application import (
    accept_corrected_proposal,
    add_manual,
    confirm_item,
    merge_candidate,
    save_correction,
    suggested_matches,
    suggested_merge,
)
from syllabus_app.domain import Course, Kind, Source, WorkItem, new_id, revise
from syllabus_app.google_auth import cancel_authorization
from syllabus_app.sources import ReadCancelled
from syllabus_app.inputs import check_wall_time, clean_title, parse_clock, parse_day_text, parse_reminder, parse_tags
from syllabus_app.work_rules import saved_form, saved_note, toggled_done
from syllabus_app.meeting_review import review_meetings
from syllabus_app.terminal import Back, FileKind, Terminal, input_path, run_session
from syllabus_app.tui_widgets import Answer, Field, Prompt, PromptPane


def literal(value: str) -> str:
    return "".join(c for c in value if c.isprintable() or c in "\n\t")


def text_of(answer: Answer) -> str:
    """A prompt that asks for text must get text; anything else is a defect to report, not to assume away."""
    if not isinstance(answer, str):
        raise TypeError("The interface returned a form where text was expected")
    return answer


def form_of(answer: Answer) -> dict[str, str | bool]:
    if not isinstance(answer, dict):
        raise TypeError("The interface returned text where a form was expected")
    return answer


class FieldError(ValueError):
    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass
class Request:
    prompt: Prompt
    ready: Event = field(default_factory=Event)
    answer: Answer | None = None


class Output(Message):
    def __init__(self, value: str) -> None:
        super().__init__()
        self.value = literal(value)


class Context(Message):
    def __init__(self, sidebar: str, status: str) -> None:
        super().__init__()
        self.sidebar, self.status = literal(sidebar), literal(status)


class Question(Message):
    def __init__(self, request: Request) -> None:
        super().__init__()
        self.request = request


class Busy(Message):
    """What a long operation is doing right now; replaces the stale prompt while it runs."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.text = literal(text)


class Finished(Message):
    def __init__(self, code: int) -> None:
        super().__init__()
        self.code = code


class ActivityLog(RichLog):
    class Resized(Message):
        pass

    def on_resize(self, event: Resize) -> None:
        super().on_resize(event)
        self.post_message(self.Resized())


class InteractiveTerminal(Terminal):
    def __init__(self, *args, app: CalendarApp, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.ui = app
        self.memo: dict[str, tuple[tuple[int, int], Any]] = {}

    match_hint = "Use Custom / fix to choose the matching saved work."
    conflict_hint = "Open it in My work / edit dates, choose it, then Review remote conflict."
    sync_menu = "Sync changes"
    saved_work_menu = "My work / edit dates"
    meetings_menu = "Class meetings"
    inbox_menu = "Review suggested work"

    @staticmethod
    def interrupted_code(code: int) -> int:
        return 0  # closing the window is a normal exit, not a failure

    def data_key(self) -> tuple[int, int]:
        """Changes whenever saved work changes, here (rows changed) or in another window (data_version)."""
        db = self.store.db
        return db.total_changes, db.execute("PRAGMA data_version").fetchone()[0]

    def cached[T](self, name: str, compute: Callable[[], T]) -> T:
        """Reuse a result until the saved data changes; `context()` runs before every prompt."""
        key = self.data_key()
        hit = self.memo.get(name)
        if hit is None or hit[0] != key:
            hit = self.memo[name] = (key, compute())
        return hit[1]

    def counts(self) -> tuple[int, int, int, int]:
        """Confirmed, dated drafts, undated drafts and pending proposals for the selected course."""
        return self.cached("counts", self.count_work)

    def count_work(self) -> tuple[int, int, int, int]:
        selected = self.store.setting("course")
        items = [i for i in self.store.items(selected) if i.review_status != "removed"] if selected else []
        ready = sum(i.review_status == "confirmed" for i in items)
        undated = sum(i.review_status != "confirmed" and not i.day for i in items)
        drafts = sum(i.review_status != "confirmed" and bool(i.day) for i in items)
        pending = len(self.store.candidates(selected)) if selected else 0
        return ready, drafts, undated, pending

    def context(self) -> None:
        sidebar, status = self.cached("context", self.describe_context)
        self.ui.post_message(Context(sidebar, status))

    def describe_context(self) -> tuple[str, str]:
        course = self.store.course_or_none(self.store.setting("course"))
        target = self.store.setting("target")
        ready, drafts, undated, pending = self.counts()
        calendar = target["name"] if target else "Choose a calendar"
        account = target["account"] if target else "Nothing is sent until Sync"
        mode = "PRACTICE · no Google writes" if self.ui.simulate else "GOOGLE CALENDAR"
        name = course.name if course else "Create a course"
        when = f"{course.term} {course.year}" if course else ""
        sidebar = (
            f"CURRENT COURSE\n{name}\n{when}\n{course.timezone if course else ''}\n\n{mode}\n{calendar}\n{account}\n\n"
            f"YOUR WORK (this course)\n{ready} confirmed\n{drafts} drafts with a date\n{undated} need a date\n"
            f"{pending} import proposals\n\nEnter  choose / continue\nTab    next field\nEsc    back\nCtrl+Q quit"
        )
        status = (
            f"{course.name if course else 'No course selected'}  •  {calendar}  •  {ready} ready, "
            f"{drafts + undated} drafts, {pending} to review" + ("  •  PRACTICE" if self.ui.simulate else "")
        )
        return sidebar, status

    def request(self, prompt: Prompt) -> Answer:
        if self.ui.stopping.is_set():
            raise EOFError
        self.context()
        request = Request(prompt)
        self.ui.post_message(Question(request))
        while not request.ready.wait(0.1):
            if self.ui.stopping.is_set():
                raise EOFError
        if self.ui.stopping.is_set():
            raise EOFError
        if request.answer is None:
            raise Back
        return request.answer

    def ask(self, prompt: str, default: str | None = None) -> str:
        answer = text_of(
            self.request(Prompt(literal(prompt), value=default or "", hint="Enter to continue · Esc to go back"))
        ).strip()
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
        available = [i for i in range(len(options)) if i not in disabled]
        if not available:
            raise ValueError("No available choices. Check the connection or add work first.")
        selected = default if default in available else available[0]
        answer = self.request(
            Prompt(
                "What would you like to do?" if home else literal(prompt),
                "choice",
                options=tuple(literal(option) for option in options),
                disabled=disabled,
                selected=selected,
                home=home,
                submit_label="Select",
                hint="↑ / ↓ choose · Enter select · Esc back" + (" · Ctrl+F search" if len(options) > 8 else ""),
            )
        )
        return int(text_of(answer))

    def value[T](
        self, prompt: str, parse: Callable[[str], T], default: str | None = None, blank: str | None = None
    ) -> T:
        value, error = default or "", ""
        hint = "Enter keeps the suggested value, or edit it" if default else "Type a value, then Enter"
        hint += (" · clear the field to leave it blank" if blank is not None else "") + " · Esc steps back"
        while True:
            value = text_of(self.request(Prompt(literal(prompt), value=value, error=error, hint=hint))).strip()
            if value == "/back":
                raise Back
            try:
                if not value and blank is not None:
                    return parse(blank)  # a field the student emptied on purpose is blank, not "use the default"
                return parse(value if value or default is None else default)
            except ValueError as exc:
                error = literal(str(exc))

    def yes(self, prompt: str, default: bool = False) -> bool:
        return self.choose(prompt, ["Yes", "No"], default=0 if default else 1) == 0

    def decide(self, prompt: str, action: str, cancel: str, default: bool) -> bool:
        return self.choose(prompt, [action, cancel], default=0 if default else 1) == 0

    def approve_preview(
        self, summary: str, lines: list[str], prompt: str, action: str, cancel: str, declined: str, *, default: bool
    ) -> bool:
        """A full-height scrollable review with the target and totals pinned above it."""
        for line in lines:
            self.say(line)
        self.say(summary)
        try:
            answer = self.request(
                Prompt(
                    summary,
                    "review",
                    body="\n".join(lines) + "\n\n" + summary,
                    hint=prompt + "  (↑/↓/PgUp/PgDn scroll)",
                    submit_label=action,
                    cancel_label=cancel,
                    selected=int(not default),
                )
            )
        except Back:
            answer = "no"
        if answer == "yes":
            return True
        self.say(declined)
        return False

    def file_path(
        self, prompt: str, default: str | None = None, *, save: bool = False, files: FileKind = "syllabus"
    ) -> Path:
        value, error = default or "", ""
        while True:
            value = text_of(
                self.request(
                    Prompt(
                        prompt,
                        "file",
                        value=value,
                        error=error,
                        save_path=save,
                        files=files,
                        hint="Include the filename. Spaces and quoted paths are accepted.",
                    )
                )
            )
            try:
                return input_path(value, existing=not save)
            except (ValueError, OSError) as exc:
                error = literal(str(exc))

    def paste(self) -> str:
        return text_of(
            self.request(
                Prompt(
                    "Paste an announcement or schedule",
                    "multiline",
                    submit_label="Import text",
                    hint="Paste all lines here. Ctrl+S or Ctrl+Enter imports, or press Tab to the Import text button and Enter. "
                    "Esc cancels.",
                )
            )
        )

    def class_decision(self, count: int) -> str:
        noun = "class session" if count == 1 else "class sessions"
        return ["yes", "no", "details"][
            self.choose(
                f"Save {count} {noun}?",
                ["Save the shown sessions", "Keep reviewing / cancel", "Show source details"],
                default=0,
            )
        ]

    def confirm_clear(self, phrase: str) -> bool:
        answer = self.request(
            Prompt(
                "Confirm calendar deletion",
                "delete",
                phrase=phrase,
                submit_label="Delete events",
                hint="Review the calendar and every event above. Type this exact phrase:",
            )
        )
        return answer == phrase

    def home_actions(self) -> list[tuple[str, Callable[[], None]]]:
        pending = self.counts()[3]
        review = f"Review suggested work ({pending})" if pending else "Review suggested work"
        actions: list[tuple[str, Callable[[], None]]] = [
            ("Add exam or special date", self.quick_add),
            ("Import a syllabus", self.import_syllabus),
            (review, self.inbox),
            ("My work / edit dates", self.saved_work),
            ("Class meetings", lambda: review_meetings(self)),
            ("Paste an announcement", self.announcement),
            ("Weekly review", self.week),
            ("Google Calendar / connections", self.connections),
            ("Sync changes", self.sync),
            ("Courses / colors", self.courses),
            ("Syllabi / remove imports", self.syllabi),
            ("Export calendar file", self.export_ics),
        ]
        if not self.store.setting("course"):
            actions.insert(0, ("Create a course (start here)", self.courses))
        return actions

    file_prompt = "Choose a syllabus PDF or text file"

    def import_syllabus(self) -> None:
        self.import_from_file(self.course())

    def announcement(self) -> None:
        self.import_pasted(self.course())

    cancel_hint = "press Esc to cancel"

    def read_source(self, course: Course, path: Path) -> Source | None:
        self.ui.start_cancellable()
        try:
            return super().read_source(course, path)
        finally:
            self.ui.cancellable.clear()

    def read_progress(self, page: int, total: int, ocr: bool) -> None:
        if self.ui.cancel_read.is_set():
            raise ReadCancelled
        super().read_progress(page, total, ocr)
        self.ui.post_message(
            Busy(
                f"Reading page {page} of {total}"
                + (" with OCR" if ocr else "")
                + " — press Esc to cancel (nothing is saved)"
            )
        )

    def inbox(self) -> None:
        course = self.course()
        total = len(self.store.candidates(course.id))
        if not total:
            self.say("No pending proposals. Import a syllabus, paste an announcement, or use Add exam or special date.")
            return
        reviewed = 0
        try:
            while items := self.store.candidates(course.id):
                position = f"Proposal {min(reviewed + 1, total)} of {total}"
                item = items[
                    self.choose(f"{position} — choose one to review (Esc stops)", [self.label(i) for i in items])
                ]
                self.show(item)
                before = len(items)
                self.review_proposal(item)
                after = len(self.store.candidates(course.id))
                reviewed += before - after
                if after >= before:  # left pending or cancelled: do not loop on the same item
                    break
        except Back:
            pass
        self.review_summary(course.id, reviewed)

    def review_summary(self, course_id: str, reviewed: int) -> None:
        items = [i for i in self.store.items(course_id) if i.review_status != "removed"]
        ready = sum(i.review_status == "confirmed" for i in items)
        left = len(self.store.candidates(course_id))
        undated = sum(not i.day for i in items)
        drafts = sum(i.review_status != "confirmed" and bool(i.day) for i in items)
        self.say(
            f"Review summary: {reviewed} proposals decided, {left} still pending. "
            f"Saved work: {ready} ready for Sync, {drafts} dated drafts to confirm, {undated} missing dates."
        )
        if (
            reviewed
            and ready
            and self.proceed(
                "Go to Sync now to review these changes?",
                "Go to Sync",
                cancel="Not now",
                declined="Not syncing now — nothing was sent.",
                default=False,
            )
        ):
            self.sync()

    def saved_work(self) -> None:
        saved = self.store.items(self.course().id)

        def order(item: WorkItem) -> tuple[int, str, str]:
            group = 2 if item.done else 0 if not item.day else 1
            return (group, item.day or "", item.start or "")

        items = sorted((item for item in saved if item.review_status != "removed"), key=order)
        removed = [item for item in saved if item.review_status == "removed"]
        if not saved:
            self.say("No saved work yet. Choose Add exam or special date, or import a syllabus.")
            return
        options = [self.label(item) for item in items]
        if removed:
            options.append(f"Removed work ({len(removed)}) — view or restore")
        selected = self.choose("Choose work to view or edit (needs dates first, then upcoming, done last)", options)
        if selected == len(items):
            item = removed[self.choose("Removed work — restore only if wanted", [self.label(item) for item in removed])]
        else:
            item = items[selected]
        self.show(item)
        self.edit_menu(item)

    def review_proposal(self, candidate: WorkItem) -> None:
        existing = [i for i in self.store.items(candidate.course_id) if i.review_status != "removed"]
        matches = suggested_matches(candidate, existing)
        suggestion = suggested_merge(candidate, existing)
        course = self.store.course(candidate.course_id)
        if suggestion:
            old = suggestion.target
            result = candidate if suggestion.accept_date else old
            self.say(
                f"MERGE PREVIEW\nSaved: {self.label(old)}\nProposed: {self.label(candidate)}\nResult: {result.day or 'Needs date'} {result.start or 'all-day'} {result.end or ''}\nThe saved title, tags, importance, completion and identity stay intact. New evidence is attached. This saves a draft; Sync is separate."
            )
            label = f"Suggested — merge with {old.title}; {'use the newly supplied date' if suggestion.accept_date else 'keep my saved date/time'}"
        elif matches:
            self.say(
                "The match is ambiguous or needs a manual decision. Custom / fix lets you choose the correct exam and dates."
            )
            label = "Suggested — leave pending; a match needs your decision"
        else:
            label = "Suggested — keep as a new draft"
        options, keys = [label, "Custom / fix"], ["suggested", "custom"]
        if not matches and candidate.day and candidate.date_status != "needs_date":
            options.append(f"Save and confirm — {candidate.day} {candidate.start or 'all-day'} ({course.timezone})")
            keys.append("confirm")
        options += ["Leave pending", "Discard proposal"]
        keys += ["pending", "discard"]
        action = keys[self.choose("Review this proposal", options, default=0)]
        if action == "suggested":
            if suggestion:
                merge_candidate(self.store, candidate, suggestion.target, suggestion.accept_date)
                self.say(
                    f"Merged into {suggestion.target.title} as a draft. Open {self.saved_work_menu} to confirm it before Sync."
                )
            elif not matches:
                self.store.decide_candidate(candidate, candidate)
                self.say(
                    f"Kept {candidate.title} as a draft. Open {self.saved_work_menu} to confirm its date before Sync."
                )
            else:
                self.say(
                    f"Left pending: {candidate.title}. Choose Custom / fix to decide which saved work it belongs to."
                )
        elif action == "custom":
            self.custom_proposal(candidate, existing, matches)
        elif action == "confirm":
            self.keep_and_confirm(candidate, matches)
        elif action == "pending":
            self.say(f"Left pending: {candidate.title}. It stays in {self.inbox_menu}.")
        elif self.proceed(
            "Discard this proposal?",
            "Discard proposal",
            cancel="Keep proposal",
            declined="Proposal kept — nothing was discarded.",
        ):
            self.store.decide_candidate(candidate, None)
            self.say(f"Discarded proposal: {candidate.title}.")

    def custom_proposal(self, candidate: WorkItem, existing: list[WorkItem], matches: list[WorkItem]) -> None:
        available = sorted(existing, key=lambda item: item not in matches)
        usable = [m for m in matches if m in available]
        # Merging is the default only when exactly one saved item plausibly matches.
        default = 0 if usable else 1
        action = self.choose(
            "Save this imported work",
            ["Merge into existing work", "Edit and save as a separate item", "Back"],
            disabled=frozenset() if available else frozenset({0}),
            default=default,
        )
        if action == 2:
            self.say("Back: nothing changed; the proposal is still pending.")
            return
        old = None
        template = candidate
        if action == 0:
            imported = f"imported: {candidate.day or 'Needs date'} {candidate.start or 'all-day'}"
            labels = [f"{self.label(item)}  [{imported}]" for item in available]
            placeholder = len(usable) != 1
            pick = self.choose(
                "Choose the same exam or task", (["— choose the matching saved item —"] if placeholder else []) + labels
            )
            if placeholder:
                if pick == 0:
                    self.say("No saved item chosen, so nothing was merged. The proposal is still pending.")
                    return
                pick -= 1
            old = available[pick]
            self.show(old)
            self.say(
                f"Imported date: {candidate.day or 'Needs date'} {candidate.start or 'all-day'} {candidate.end or ''}. Review the form to choose the final details. Saving updates this same item and attaches the new source."
            )
            template = old
            if not old.day and candidate.day:
                template = replace(
                    old,
                    day=candidate.day,
                    start=candidate.start,
                    end=candidate.end,
                    all_day=candidate.all_day,
                    date_status=candidate.date_status,
                    warnings=candidate.warnings,
                )
        changed = self.work_form(template, heading="Merge into saved work" if old else "Review imported work")
        course = self.store.course(candidate.course_id)
        if not self.confirm_not_duplicate(
            course,
            changed.title,
            changed.day,
            changed.start,
            ignore=old.id if old else None,
            kind=changed.kind,
            end=changed.end,
        ):
            return
        saved = accept_corrected_proposal(self.store, candidate, changed, old)
        self.say(
            f"Saved {saved.title}{' (merged into the existing item)' if old else ''} and confirmed it locally. "
            + saved_note(self.store, saved)
            if saved.review_status == "confirmed"
            else f"Saved {saved.title} as a draft. " + saved_note(self.store, saved)
        )

    def quick_add(self) -> None:
        if not self.store.setting("course"):
            self.say("Create or select the course for this exam first.")
            self.courses()
        course = self.course()
        item = self.work_form(None)
        if not self.confirm_not_duplicate(course, item.title, item.day, item.start, kind=item.kind, end=item.end):
            return
        saved = add_manual(
            self.store,
            course,
            item.title,
            item.day,
            item.start,
            item.end,
            item.kind,
            important=item.important,
            tags=item.tags,
            done=item.done,
            reminder_minutes=item.reminder_minutes,
            reviewed=True,
        )
        self.say(
            f"Saved and confirmed {saved.title} locally. " + saved_note(self.store, saved)
            if item.day
            else f"Saved {saved.title} in Needs dates. Add a date through My work when it is known."
        )

    KINDS = (
        ("Exam", "exam"),
        ("Assignment / deadline", "assignment"),
        ("Other special date", "other"),
        ("Group work", "group"),
        ("Class meeting", "meeting"),
    )

    @staticmethod
    def form_values(old: WorkItem | None) -> dict[str, str | bool]:
        return {
            "title": old.title if old else "",
            "kind": old.kind if old else "exam",
            "day": old.day or "" if old else "",
            "start": old.start or "" if old else "",
            "end": old.end or "" if old else "",
            "important": old.important if old else False,
            "tags": ", ".join(old.tags) if old else "",
            "done": old.done if old else False,
            "reminder": "default" if not old or old.reminder_minutes is None else str(old.reminder_minutes),
        }

    def form_fields(self, values: dict[str, str | bool]) -> tuple[Field, ...]:
        return (
            Field("title", "Title", values["title"]),
            Field("kind", "Type", values["kind"], self.KINDS),
            Field("day", "Date (YYYY-MM-DD)", values["day"]),
            Field("start", "Start (HH:MM, optional)", values["start"]),
            Field("end", "End (HH:MM, optional)", values["end"]),
            Field("important", "Important", values["important"]),
            Field("tags", "Tags (comma-separated)", values["tags"]),
            Field("done", "Done", values["done"]),
            Field("reminder", "Reminder (default / minutes / -1 off)", values["reminder"]),
        )

    def parse_form(self, values: dict[str, str | bool], old: WorkItem | None, course: Course) -> WorkItem:
        """Turn the submitted form into saved-form work; a FieldError names the field to fix."""

        def text(key: str) -> str:
            return str(values[key]).strip()

        def checked[T](key: str, parse: Callable[[str], T]) -> T:
            try:
                return parse(text(key))
            except ValueError as exc:
                raise FieldError(key, str(exc)) from None

        title = checked("title", clean_title)
        day = checked("day", lambda v: parse_day_text(v, "Date")) if text("day") not in {"", "-"} else None
        start = checked("start", lambda v: parse_clock(v, "Start time")) if text("start") not in {"", "-"} else None
        end = checked("end", lambda v: parse_clock(v, "End time")) if text("end") not in {"", "-"} else None
        if not day and (start or end):
            raise FieldError("day", "Add a date for these times, or clear the times to keep the item undated.")
        if end and not start:
            raise FieldError("start", "Add a start time before an end time.")
        if start and end and end <= start:
            raise FieldError("end", "End time must be later than the start time on the same day.")
        for key, clock, label in (("start", start, "Start time"), ("end", end, "End time")):
            if day and clock:
                checked(key, lambda _, clock=clock, label=label: check_wall_time(day, clock, course.timezone, label))
        reminder_minutes = checked("reminder", parse_reminder)
        tags = checked("tags", parse_tags)
        template = old or WorkItem(new_id(), course.id, "New work")
        return saved_form(
            self.store,
            template,
            course,
            title=title,
            kind=cast(Kind, text("kind")),
            day=day,
            start=start,
            end=end,
            all_day=start is None,
            important=bool(values["important"]),
            tags=tags,
            done=bool(values["done"]),
            reminder_minutes=reminder_minutes,
        )

    def work_form(self, old: WorkItem | None, *, heading: str | None = None) -> WorkItem:
        course = self.store.course(old.course_id) if old else self.course()
        reminder = "off" if course.timed_reminder_minutes == -1 else f"{course.timed_reminder_minutes} minutes before"
        self.say(
            f"Date/time uses {course.timezone}. A blank end displays a timed deadline for {course.point_minutes} minutes.\n"
            f"Default reminder: {reminder} for timed work; {'09:00 the previous day' if course.all_day_reminders else 'off'} "
            "for all-day work. Done disables its reminder after Sync."
        )
        values = original = self.form_values(old)
        error, error_field = "", ""
        while True:
            dated = str(values["day"]).strip() not in {"", "-"}
            values = form_of(
                self.request(
                    Prompt(
                        heading or ("Edit work" if old else "Add exam or special date"),
                        "form",
                        fields=self.form_fields(values),
                        error=error,
                        error_field=error_field,
                        edited=values != original,
                        hint=f"{course.name} · {course.timezone} · Blank date: Needs dates. Blank start: all-day. Tab moves fields; "
                        "Enter on the last field or Ctrl+S saves locally. Esc closes an open dropdown first, then asks before "
                        "discarding.",
                        submit_label="Save and confirm" if dated else "Save without date",
                    )
                )
            )
            try:
                return self.parse_form(values, old, course)
            except FieldError as exc:
                error, error_field = literal(str(exc)), exc.field
            except ValueError as exc:
                error, error_field = literal(str(exc)), ""

    def edit_menu(self, item: WorkItem) -> None:
        if item.review_status == "removed":
            self.restore_removed(item)
            return
        can_confirm = bool(item.day)
        suggested = (
            "confirm the current date and reminder"
            if can_confirm and item.review_status != "confirmed"
            else "keep the saved details"
        )
        action = self.choose(
            "Work actions",
            [
                f"Suggested — {suggested}",
                "Custom / fix",
                "Mark not done" if item.done else "Mark done",
                "Remove this item",
                "Review remote conflict",
                "Back",
            ],
            default=0,
        )
        course = self.store.course(item.course_id)
        if action == 0:
            self.confirm_or_keep(item, course)
        elif action == 1:
            self.custom_edit(item)
        elif action == 2:
            self.toggle_done(item, course)
        elif action == 3:
            self.remove_item(item)
        elif action == 4:
            self.remote_conflict(item)
        else:
            self.say("Back: nothing changed.")

    def restore_removed(self, item: WorkItem) -> None:
        if self.confirm_restore(item) and self.proceed(
            "Restore this removed item as a draft for review? Sync is separate.",
            "Restore as draft",
            cancel="Keep removed",
            declined="Kept removed — nothing was changed.",
        ):
            restored = revise(item)
            self.store.save_item(restored, item.revision)
            self.say(f"Restored {item.title} locally as a draft. Review and confirm it before Sync.")

    def confirm_or_keep(self, item: WorkItem, course: Course) -> None:
        if item.day and item.review_status != "confirmed":
            approved = confirm_item(self.store, item, course)
            self.store.save_item(approved, item.revision)
            self.say(f"Confirmed {item.title} locally. " + saved_note(self.store, approved))
        else:
            self.say(
                "Kept the saved details; nothing changed." + ("" if item.day else " Choose Custom / fix to add a date.")
            )

    def custom_edit(self, item: WorkItem) -> None:
        changed = self.work_form(item)
        if replace(changed, revision=item.revision) != item:
            course = self.store.course(item.course_id)
            if not self.confirm_not_duplicate(
                course, changed.title, changed.day, changed.start, ignore=item.id, kind=changed.kind, end=changed.end
            ):
                return
            save_correction(self.store, item, changed)
            self.say(
                f"Saved {changed.title}{' and confirmed it' if changed.review_status == 'confirmed' else ' as a draft'}. "
                + saved_note(self.store, changed)
            )
        else:
            self.say("No changes to save.")

    def toggle_done(self, item: WorkItem, course: Course) -> None:
        changed = toggled_done(self.store, item, course)
        self.show(changed)
        verb = "Mark done" if changed.done else "Mark not done"
        if self.proceed(
            f"{verb}: {item.title}? Sync updates its Google reminder.",
            verb,
            cancel="Don't change",
            declined="Not changed — completion was not updated.",
        ):
            self.store.save_item(changed, item.revision)
            self.say(
                f"{'Marked done' if changed.done else 'Marked not done'}: {item.title}"
                + (" (still a draft; it was not confirmed)." if changed.review_status == "draft" else ".")
                + " "
                + saved_note(self.store, changed)
            )

    def remove_item(self, item: WorkItem) -> None:
        if self.proceed(
            f"Remove {item.title} locally?",
            "Remove item",
            cancel="Keep item",
            declined="Item kept — nothing was removed.",
        ):
            removed = revise(item, review_status="removed")
            self.store.save_item(removed, item.revision)
            self.say(f"Marked {item.title} for removal. " + saved_note(self.store, removed))


class CalendarApp(App[int]):
    TITLE = "Syllabus Calendar"
    SUB_TITLE = "Review · confirm · sync"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [
        Binding("escape", "back", "Back"),
        Binding("ctrl+f", "search", "Search"),
        Binding("ctrl+enter", "submit", "Continue"),
        Binding("ctrl+s", "submit", "Continue", show=False),
        Binding("f2", "submit", "Continue", show=False),
        Binding("ctrl+q", "quit", "Quit", priority=True),
    ]
    CSS = """
    Screen { background: #101820; color: #e7edf3; }
    Header { background: #152530; color: #79dfc5; }
    Footer { background: #152530; }
    #status { height: 1; padding: 0 1; color: #a3b7c7; }
    #body { height: 1fr; }
    #sidebar { width: 27; padding: 1; border-right: solid #2b4452; color: #b7cbd7; }
    #main { width: 1fr; padding: 0 1; }
    #activity { height: 1fr; min-height: 3; border: round #2b4452; padding: 0 1; scrollbar-gutter: stable; }
    #prompt-host { height: auto; }
    .prompt { height: auto; border: round #56baa1; padding: 0 1; }
    .prompt.delete { border: round #ee8b8b; }
    .prompt-title { height: auto; max-height: 3; text-style: bold; color: #e7edf3; }
    .hint { height: auto; max-height: 3; color: #a3b7c7; }
    #choices { height: auto; min-height: 2; border: none; padding: 0; background: #101820; }
    #choices > .option-list--option-highlighted { background: #1f7a60; color: #ffffff; text-style: bold; }
    #choices > .option-list--option-disabled { color: #8fa3b1; }
    Input { height: 3; margin: 0; border: tall #3d6073; background: #162630; }
    Input:focus { border: tall #79dfc5; }
    #filter { height: 3; }
    #paste { border: solid #2b4452; }
    #fields { height: auto; min-height: 3; }
    #review-body { border: solid #2b4452; padding: 0 1; }
    #form-grid { grid-size: 2; grid-columns: 1fr 1fr; grid-gutter: 0 1; height: auto; }
    .form-field { height: auto; }
    .form-field.full { column-span: 2; }
    .field-label { height: 1; }
    #form-grid Input { height: 1; border: none; padding: 0 1; background: #22394a; }
    #form-grid Input:focus { background: #2d5068; }
    Select { margin: 0; }
    Checkbox { height: 1; border: none; padding: 0; background: transparent; }
    Checkbox > .toggle--button { background: #101820; color: #101820; }
    Checkbox.-on > .toggle--button { background: #101820; color: #101820; }
    Checkbox:focus > .toggle--label { text-style: bold; background: #1f7a60; color: #ffffff; }
    .error { height: auto; max-height: 3; color: #ffa89e; }
    .prompt-buttons { height: 3; }
    Button { margin-right: 1; min-width: 10; }
    #delete-phrase { height: auto; max-height: 3; color: #ffd095; }
    #busy { height: 3; }
    #toosmall { display: none; padding: 1 2; color: #ffd095; }
    .toosmall #toosmall { display: block; }
    .toosmall #body, .toosmall #status { display: none; }
    .compact #sidebar { display: none; }
    .reviewing #activity { display: none; }
    .short .prompt.choice .prompt-buttons { display: none; }
    .short #filter { display: none; }
    .short .hint { max-height: 1; }
    .short Input { height: 1; border: none; padding: 0 1; background: #22394a; }
    .short Button { height: 1; border: none; min-width: 10; }
    .short #busy { height: 1; }
    .short .prompt-buttons { height: 1; }
    FilePicker { align: center middle; background: #000000 50%; }
    #file-dialog { width: 90%; height: 90%; border: round #79dfc5; background: #101820; padding: 1; }
    #folder-bar { height: 3; }
    #shortcuts { height: 3; }
    #folder { width: 1fr; }
    #file-tree { height: 1fr; }
    #selected-file { height: auto; max-height: 3; color: #b7cbd7; }
    """

    def __init__(
        self, directory: Path, *, simulate: bool = False, setup: bool = False, clear_through: date | None = None
    ) -> None:
        super().__init__()
        self.directory, self.simulate, self.setup, self.clear_through = directory, simulate, setup, clear_through
        self.stopping = Event()
        self.session_finished = Event()
        self.active_request: Request | None = None
        self.session_worker: Worker[None] | None = None
        self.failure: BaseException | None = None
        self.output_lines: list[str] = []
        self.cancellable = Event()  # set while a file import can be cancelled between pages
        self.cancel_read = Event()
        self.activity = asyncio.Condition()  # notified when a prompt is mounted or the session ends (tests wait on it)

    async def announce(self) -> None:
        async with self.activity:
            self.activity.notify_all()

    def start_cancellable(self) -> None:
        self.cancel_read.clear()
        self.cancellable.set()

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Opening saved work…", id="status", markup=False)
        yield Static("", id="toosmall", markup=False)
        with Horizontal(id="body"):
            yield Static("Loading…", id="sidebar", markup=False)
            with Vertical(id="main"):
                yield ActivityLog(id="activity", markup=False, highlight=False, wrap=True, min_width=1)
                yield LoadingIndicator(id="busy")
                yield Vertical(id="prompt-host")
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#activity", RichLog).border_title = "Review details and results"
        self.session_worker = self.run_worker(self.serve, thread=True, exit_on_error=False)

    def find(self, selector: str) -> Widget | None:
        """Late events (output, context, resize) can arrive after the screen is gone, e.g. after Ctrl+Q."""
        try:
            return self.query_one(selector)
        except NoMatches:
            return None

    def on_resize(self, event: Resize) -> None:
        self.set_class(event.size.width < 100, "compact")
        self.set_class(event.size.height < 34, "short")
        small = event.size.width < 60 or event.size.height < 16
        self.set_class(small, "toosmall")
        notice = self.find("#toosmall")
        if isinstance(notice, Static):
            notice.update(
                f"Please enlarge the window: this screen needs at least 60 columns by 16 rows (now {event.size.width} by {event.size.height}). "
                "Your work is saved; nothing is lost while you resize."
            )
        for pane in self.query(PromptPane):
            pane.hold(small)  # a prompt nobody can see must not answer keys (a blind Ctrl+S once sent events)
            pane.fit()

    @on(ActivityLog.Resized)
    def activity_resized(self) -> None:
        self.call_after_refresh(self.reflow_output)

    def reflow_output(self) -> None:
        # RichLog wraps when writing, not when resized. Replay this action's text.
        log = self.find("#activity")
        if not isinstance(log, RichLog):
            return
        at_end = log.scroll_y >= log.max_scroll_y - 1
        offset = log.scroll_y
        log.clear()
        for line in self.output_lines:
            log.write(Text(line), scroll_end=at_end)
        if not at_end:
            self.call_after_refresh(log.scroll_to, y=offset, animate=False)

    def serve(self) -> None:
        def write(value: str) -> None:
            self.post_message(Output(value))

        try:
            code = run_session(
                self.directory,
                simulate=self.simulate,
                setup=self.setup,
                clear_through=self.clear_through,
                terminal_factory=lambda *args, **kwargs: InteractiveTerminal(*args, app=self, **kwargs),
                write=write,
            )
            self.post_message(Finished(code))
        finally:
            self.session_finished.set()

    @on(Output)
    def output(self, event: Output) -> None:
        self.output_lines.append(event.value)
        log = self.find("#activity")
        if isinstance(log, RichLog):
            log.write(Text(event.value))

    @on(Context)
    def context(self, event: Context) -> None:
        sidebar, status = self.find("#sidebar"), self.find("#status")
        if isinstance(sidebar, Static) and isinstance(status, Static):
            sidebar.update(event.sidebar)
            status.update(event.status)

    @on(Busy)
    async def busy(self, event: Busy) -> None:
        status, host = self.find("#status"), self.find("#prompt-host")
        if isinstance(status, Static) and self.active_request is None:
            status.update("Cancelling after this page…" if self.cancel_read.is_set() else event.text)
        if isinstance(host, Vertical) and self.active_request is None:
            await host.remove_children()  # the answered prompt is stale while the work runs

    @on(Question)
    async def question(self, event: Question) -> None:
        request = event.request
        if self.stopping.is_set():
            request.ready.set()
            return
        self.active_request = request
        host = self.find("#prompt-host")
        if not isinstance(host, Vertical):
            request.ready.set()
            return
        await host.remove_children()
        await host.mount(
            PromptPane(request.prompt, lambda answer: self.reply(request, answer), lambda: self.reply(request, None))
        )
        self.set_class(request.prompt.kind == "review", "reviewing")
        for pane in self.query(PromptPane):
            pane.hold(self.has_class("toosmall"))
        busy = self.find("#busy")
        if busy:
            busy.display = False
        await self.announce()

    def reply(self, request: Request, answer: Answer | None) -> None:
        if self.active_request is not request or request.ready.is_set():
            return
        self.active_request = None
        if request.prompt.home and answer is not None:
            self.output_lines.clear()
            log = self.find("#activity")
            if isinstance(log, RichLog):
                log.clear()
        busy, status = self.find("#busy"), self.find("#status")
        if busy:
            busy.display = True
        self.set_class(False, "reviewing")
        if isinstance(status, Static):
            status.update("Working…" if not self.stopping.is_set() else "Finishing the current action before closing…")
        request.answer = answer
        request.ready.set()

    async def action_back(self) -> None:
        if self.screen is not self.screen_stack[0]:
            return
        if self.cancellable.is_set() and not self.cancel_read.is_set():
            self.cancel_read.set()  # Esc during a file import stops it at the next page; nothing is saved.
            status = self.find("#status")
            if isinstance(status, Static):
                status.update("Cancelling after this page…")
            return
        if self.has_class("toosmall"):
            return
        focused = self.focused
        if isinstance(focused, Input) and focused.id == "filter" and focused.value:
            focused.value = ""  # The first Esc clears the search; it never cancels the question.
            return
        panes = list(self.query(PromptPane))
        if panes:
            panes[0].cancel()

    def action_submit(self) -> None:
        if self.screen is self.screen_stack[0] and not self.has_class("toosmall"):
            panes = list(self.query(PromptPane))
            if panes:
                panes[0].submit()

    def action_search(self) -> None:
        fields = [] if self.has_class("toosmall") else list(self.screen.query("#filter"))
        if fields:
            fields[0].display = True
            cast(Input, fields[0]).focus()

    async def action_quit(self) -> None:
        self.stopping.set()
        if self.cancellable.is_set():
            self.cancel_read.set()  # quitting during an import stops the read at the next page and saves nothing
        cancel_authorization()  # a sign-in waiting for the browser would otherwise delay closing
        if self.active_request:
            self.reply(self.active_request, None)
        status = self.find("#status")
        if isinstance(status, Static):
            status.update("Finishing the current action before closing…")

    def on_unmount(self) -> None:
        self.stopping.set()
        if self.active_request:
            self.active_request.ready.set()

    @on(Finished)
    def finished(self, event: Finished) -> None:
        message = Text("\n".join(self.output_lines)) if event.code or self.clear_through else None
        self.exit(event.code, message=message)

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        if event.worker is self.session_worker and event.state == WorkerState.ERROR:
            self.failure = event.worker.error
            self.stopping.set()
            self.call_later(self.announce)
            self.exit(
                1,
                message="The interface stopped unexpectedly. Reopen saved work with --plain and report the step that failed.",
            )
