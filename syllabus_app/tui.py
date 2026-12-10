"""Interactive terminal presentation over the shared local/Google workflows."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from threading import Event
from typing import Callable, cast

from rich.text import Text
from textual import on
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.events import Resize
from textual.message import Message
from textual.widgets import Footer, Header, Input, LoadingIndicator, RichLog, Static
from textual.worker import Worker, WorkerState

from syllabus_app.application import accept_corrected_proposal, add_manual, confirm_item, import_file, import_text, merge_candidate, save_correction, suggested_matches, suggested_merge
from syllabus_app.domain import Kind, WorkItem, clean_text, new_id, revise
from syllabus_app.google_auth import cancel_authorization
from syllabus_app.meeting_review import review_meetings
from syllabus_app.terminal import Back, Terminal, input_path, run_session
from syllabus_app.tui_widgets import Answer, Field, Prompt, PromptPane


def literal(value: str) -> str:
    return "".join(c for c in value if c.isprintable() or c in "\n\t")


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

    def context(self) -> None:
        courses = self.store.courses()
        selected = self.store.setting("course")
        course = self.store.course_or_none(selected)
        target = self.store.setting("target")
        items = [item for item in self.store.items() if item.review_status != "removed"]
        ready = sum(item.review_status == "confirmed" for item in items)
        undated = sum(not item.day for item in items)
        pending = sum(len(self.store.candidates(c.id)) for c in courses)
        calendar = target["name"] if target else "Choose a calendar"
        account = target["account"] if target else "Nothing is sent until Sync"
        mode = "PRACTICE · no Google writes" if self.ui.simulate else "GOOGLE CALENDAR"
        self.ui.post_message(Context(
            f"CURRENT COURSE\n{course.name if course else 'Create a course'}\n{course.term + ' ' + str(course.year) if course else ''}\n{course.timezone if course else ''}\n\n{mode}\n{calendar}\n{account}\n\nYOUR WORK\n{ready} confirmed\n{len(items) - ready} drafts\n{undated} need a date\n{pending} import proposals\n\nEnter  choose / continue\nTab    next field\nEsc    back\nCtrl+Q quit",
            f"{course.name if course else 'No course selected'}  •  {calendar}" + ("  •  PRACTICE" if self.ui.simulate else ""),
        ))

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
        answer = self.request(Prompt(literal(prompt), value=default or "", hint="Enter to continue · Esc to go back"))
        assert isinstance(answer, str)
        answer = answer.strip()
        if answer == "/back":
            raise Back
        return answer if answer or default is None else default

    def choose(self, prompt: str, options: list[str], *, disabled: frozenset[int] = frozenset(), default: int | None = None, home: bool = False) -> int:
        available = [i for i in range(len(options)) if i not in disabled]
        if not available:
            raise ValueError("No available choices. Check the connection or add work first.")
        selected = default if default in available else available[0]
        answer = self.request(Prompt("What would you like to do?" if home else literal(prompt), "choice",
                                     options=tuple(literal(option) for option in options), disabled=disabled,
                                     selected=selected, home=home, submit_label="Select",
                                     hint="↑ / ↓ choose · Enter select · Ctrl+F search"))
        assert isinstance(answer, str)
        return int(answer)

    def value[T](self, prompt: str, parse: Callable[[str], T], default: str | None = None) -> T:
        value, error = default or "", ""
        while True:
            answer = self.request(Prompt(literal(prompt), value=value, error=error, hint="Use the suggested value, or edit it. Enter continues."))
            assert isinstance(answer, str)
            value = answer.strip()
            if value == "/back":
                raise Back
            try:
                return parse(value if value or default is None else default)
            except ValueError as exc:
                error = literal(str(exc))

    def yes(self, prompt: str, default: bool = False) -> bool:
        return self.choose(prompt, ["No / keep reviewing", "Yes / approve"], default=int(default)) == 1

    def file_path(self, prompt: str, default: str | None = None, *, save: bool = False) -> Path:
        value, error = default or "", ""
        while True:
            answer = self.request(Prompt(prompt, "file", value=value, error=error, save_path=save,
                                         hint="Include the filename. Spaces and quoted paths are accepted."))
            assert isinstance(answer, str)
            value = answer
            try:
                return input_path(value, existing=not save)
            except (ValueError, OSError) as exc:
                error = literal(str(exc))

    def paste(self) -> str:
        answer = self.request(Prompt("Paste an announcement or schedule", "multiline", submit_label="Import text",
                                     hint="Paste all lines here. Ctrl+Enter imports · Esc cancels."))
        assert isinstance(answer, str)
        return answer

    def class_decision(self, count: int) -> str:
        return ["no", "yes", "details"][self.choose(f"Save {count} class sessions?", ["Keep reviewing / cancel", "Save the shown sessions", "Show source details"])]

    def confirm_clear(self, phrase: str) -> bool:
        answer = self.request(Prompt("Confirm calendar deletion", "delete", phrase=phrase, submit_label="Delete events",
                                     hint="Review the calendar and every event above. Type this exact phrase:"))
        return answer == phrase

    def home_actions(self) -> list[tuple[str, Callable[[], None]]]:
        return [("Add exam or special date", self.quick_add), ("Import a syllabus", self.import_syllabus),
                ("Review suggested work", self.inbox), ("My work / edit dates", self.saved_work),
                ("Class meetings", lambda: review_meetings(self)), ("Paste an announcement", self.announcement),
                ("Weekly review", self.week), ("Google Calendar / connections", self.connections),
                ("Sync changes", self.sync), ("Courses / colors", self.courses),
                ("Syllabi / remove imports", self.syllabi), ("Export calendar file", self.export_ics)]

    def import_syllabus(self) -> None:
        course = self.course()
        source = import_file(self.store, course, self.file_path("Choose a syllabus PDF or text file"))
        self.show_import(source)

    def announcement(self) -> None:
        source = import_text(self.store, self.course(), self.paste())
        self.show_import(source)

    def inbox(self) -> None:
        course = self.course()
        items = self.store.candidates(course.id)
        if not items:
            self.say("No pending proposals. Import a syllabus, paste an announcement, or use Add exam or special date.")
            return
        item = items[self.choose("Choose a proposal to review", [self.label(item) for item in items])]
        self.show(item)
        self.review_proposal(item)

    def saved_work(self) -> None:
        saved = self.store.items(self.course().id)
        items = [item for item in saved if item.review_status != "removed"]
        removed = [item for item in saved if item.review_status == "removed"]
        if not saved:
            self.say("No saved work yet. Choose Add exam or special date, or import a syllabus.")
            return
        options = [self.label(item) for item in items]
        if removed:
            options.append(f"Removed work ({len(removed)}) — view or restore")
        selected = self.choose("Choose work to view or edit", options)
        if selected == len(items):
            item = removed[self.choose("Removed work — restore only if wanted", [self.label(item) for item in removed])]
        else:
            item = items[selected]
        self.show(item)
        self.edit_menu(item)

    def review_proposal(self, candidate: WorkItem) -> None:
        existing = self.store.items(candidate.course_id)
        matches = suggested_matches(candidate, existing)
        suggestion = suggested_merge(candidate, existing)
        if suggestion:
            old = suggestion.target
            result = candidate if suggestion.accept_date else old
            self.say(f"MERGE PREVIEW\nSaved: {self.label(old)}\nProposed: {self.label(candidate)}\nResult: {result.day or 'Needs date'} {result.start or 'all-day'} {result.end or ''}\nThe saved title, tags, importance, completion and identity stay intact. New evidence is attached. This saves a draft; Sync is separate.")
            label = f"Suggested — merge with {old.title}; {'use the newly supplied date' if suggestion.accept_date else 'keep my saved date/time'}"
        elif matches:
            self.say("The match is ambiguous or needs a manual decision. Custom / fix lets you choose the correct exam and dates.")
            label = "Suggested — leave pending; a match needs your decision"
        else:
            label = "Suggested — keep as a new draft"
        action = self.choose("Review this proposal", [label, "Custom / fix", "Leave pending", "Discard proposal"], default=0)
        if action == 0:
            if suggestion:
                merge_candidate(self.store, candidate, suggestion.target, suggestion.accept_date)
                self.say("Merged into the same saved task. Open My work to confirm it before Sync.")
            elif not matches:
                self.store.decide_candidate(candidate, candidate)
                self.say("Draft saved. Open My work to confirm its date before Sync.")
        elif action == 1:
            self.custom_proposal(candidate, existing, matches)
        elif action == 3 and self.yes("Discard this proposal?"):
            self.store.decide_candidate(candidate, None)

    def custom_proposal(self, candidate: WorkItem, existing: list[WorkItem], matches: list[WorkItem]) -> None:
        available = [item for item in existing if item.review_status != "removed"]
        available.sort(key=lambda item: item not in matches)
        action = self.choose("Save this imported work", ["Merge into existing work", "Edit and save as a separate item", "Back"],
                             disabled=frozenset() if available else frozenset({0}))
        if action == 2:
            return
        old = None
        template = candidate
        if action == 0:
            old = available[self.choose("Choose the same exam or task", [self.label(item) for item in available])]
            self.show(old)
            self.say(f"Imported date: {candidate.day or 'Needs date'} {candidate.start or 'all-day'} {candidate.end or ''}. Review the form to choose the final details. Saving updates this same item and attaches the new source.")
            template = old
            if not old.day and candidate.day:
                template = replace(old, day=candidate.day, start=candidate.start, end=candidate.end,
                                   all_day=candidate.all_day, date_status=candidate.date_status, warnings=candidate.warnings)
        changed = self.work_form(template, heading="Merge into saved work" if old else "Review imported work")
        accept_corrected_proposal(self.store, candidate, changed, old)
        self.say("Saved locally. Choose Sync changes to send confirmed work to Google.")

    def quick_add(self) -> None:
        if not self.store.setting("course"):
            self.say("Create or select the course for this exam first.")
            self.courses()
        course = self.course()
        item = self.work_form(None)
        add_manual(self.store, course, item.title, item.day, item.start, item.end, item.kind,
                   important=item.important, tags=item.tags, done=item.done, reminder_minutes=item.reminder_minutes, reviewed=True)
        self.say("Saved and confirmed locally. Choose Sync changes to send it to Google." if item.day else "Saved in Needs dates. Add a date through My work when it is known.")

    def work_form(self, old: WorkItem | None, *, heading: str | None = None) -> WorkItem:
        course = self.store.course(old.course_id) if old else self.course()
        self.say(f"Date/time uses {course.timezone}. A blank end displays a timed deadline for {course.point_minutes} minutes.\nDefault reminder: {'off' if course.timed_reminder_minutes == -1 else str(course.timed_reminder_minutes) + ' minutes before'} for timed work; {'09:00 the previous day' if course.all_day_reminders else 'off'} for all-day work. Done disables its reminder after Sync.")
        values: dict[str, str | bool] = {
            "title": old.title if old else "", "kind": old.kind if old else "exam",
            "day": old.day or "" if old else "", "start": old.start or "" if old else "", "end": old.end or "" if old else "",
            "important": old.important if old else False, "tags": ", ".join(old.tags) if old else "",
            "done": old.done if old else False, "reminder": "default" if not old or old.reminder_minutes is None else str(old.reminder_minutes),
        }
        error = ""
        while True:
            fields = (
                Field("title", "Title", values["title"]),
                Field("kind", "Type", values["kind"], (("Exam", "exam"), ("Assignment / deadline", "assignment"), ("Other special date", "other"), ("Group work", "group"), ("Class meeting", "meeting"))),
                Field("day", "Date (YYYY-MM-DD)", values["day"]),
                Field("start", "Start (HH:MM, optional)", values["start"]),
                Field("end", "End (HH:MM, optional)", values["end"]),
                Field("important", "Important", values["important"]),
                Field("tags", "Tags (comma-separated)", values["tags"]),
                Field("done", "Done", values["done"]),
                Field("reminder", "Reminder (default / minutes / -1 off)", values["reminder"]),
            )
            answer = self.request(Prompt(heading or ("Edit work" if old else "Add exam or special date"), "form", fields=fields, error=error,
                                         hint=f"{course.name} · {course.timezone} · Blank date: Needs dates. Blank start: all-day. Tab moves fields; Ctrl+Enter saves locally.",
                                         submit_label="Save and confirm" if str(values["day"]).strip() not in {"", "-"} else "Save without date"))
            assert isinstance(answer, dict)
            values = answer
            try:
                def text(key: str) -> str:
                    return str(values[key]).strip()
                day = text("day") if text("day") not in {"", "-"} else None
                start = text("start") if text("start") not in {"", "-"} else None
                end = text("end") if text("end") not in {"", "-"} else None
                if not day and (start or end):
                    raise ValueError("Add a date for these times, or clear the times to keep the item undated.")
                if end and not start:
                    raise ValueError("Add a start time before an end time.")
                reminder = text("reminder")
                try:
                    reminder_minutes = None if reminder == "default" else int(reminder)
                except ValueError:
                    raise ValueError("Reminder: use default, -1 (off), or 0–40320 minutes.") from None
                tags = () if text("tags") in {"", "-"} else tuple(dict.fromkeys(clean_text(t, 50) for t in text("tags").split(",")))
                template = old or WorkItem(new_id(), course.id, "New work")
                changed = replace(template, title=clean_text(text("title")), kind=cast(Kind, text("kind")),
                                  day=day, start=start, end=end, all_day=start is None, date_status="needs_review" if day else "needs_date",
                                  review_status="draft", important=bool(values["important"]), tags=tags, done=bool(values["done"]),
                                  reminder_minutes=reminder_minutes)
                return confirm_item(self.store, changed, course) if day else replace(changed, revision=changed.revision + 1)
            except ValueError as exc:
                error = literal(str(exc))

    def edit_menu(self, item: WorkItem) -> None:
        if item.review_status == "removed":
            if self.confirm_restore(item) and self.yes("Restore this removed item as a draft for review? Sync is separate."):
                self.store.save_item(revise(item), item.revision)
                self.say("Restored locally as a draft. Review and confirm before Sync.")
            return
        can_confirm = bool(item.day)
        suggested = "confirm the current date and reminder" if can_confirm and item.review_status != "confirmed" else "keep the saved details"
        action = self.choose("Work actions", [f"Suggested — {suggested}", "Custom / fix", "Mark not done" if item.done else "Mark done", "Remove this item", "Review remote conflict", "Back"], default=0)
        if action == 0 and can_confirm and item.review_status != "confirmed":
            approved = confirm_item(self.store, item, self.store.course(item.course_id))
            self.store.save_item(approved, item.revision)
            self.say("Confirmed locally. Choose Sync changes when ready.")
        elif action == 1:
            changed = self.work_form(item)
            if replace(changed, revision=item.revision) != item:
                save_correction(self.store, item, changed)
            self.say("Saved locally. Sync changes sends the update to Google.")
        elif action == 2:
            changed = replace(item, done=not item.done, review_status="draft")
            changed = confirm_item(self.store, changed, self.store.course(item.course_id)) if item.day else revise(changed)
            self.show(changed)
            if self.yes("Save this completion change? Sync is required to change its Google reminder."):
                self.store.save_item(changed, item.revision)
        elif action == 3 and self.yes("Remove this item locally and propose its calendar deletion at the next Sync?"):
            self.store.save_item(revise(item, review_status="removed"), item.revision)
            self.say("Marked for removal. Review Sync changes to delete the Google event.")
        elif action == 4:
            self.remote_conflict(item)


class CalendarApp(App[int]):
    TITLE = "Syllabus Calendar"
    SUB_TITLE = "Review · confirm · sync"
    ENABLE_COMMAND_PALETTE = False
    BINDINGS = [Binding("escape", "back", "Back"), Binding("ctrl+f", "search", "Search"),
                Binding("ctrl+enter", "submit", "Continue"), Binding("ctrl+q", "quit", "Quit", priority=True)]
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
    .prompt { height: 11; border: round #56baa1; padding: 0 1; }
    .prompt.choice { height: 17; }
    .prompt.choice.home { height: 24; }
    .prompt.form { height: 28; }
    .prompt.multiline { height: 18; }
    .prompt.delete { height: 13; border: round #ee8b8b; }
    .prompt-title { height: auto; max-height: 3; text-style: bold; color: #e7edf3; }
    .hint { height: auto; max-height: 3; color: #a3b7c7; }
    #choices { height: 1fr; min-height: 2; border: none; padding: 0; background: #101820; }
    #choices > .option-list--option-highlighted { background: #255949; color: #ffffff; text-style: bold; }
    #choices > .option-list--option-disabled { color: #657683; }
    Input { height: 3; margin: 0; border: tall #2b4452; background: #162630; }
    Input:focus { border: tall #79dfc5; }
    #filter { height: 3; }
    #paste, #fields { height: 1fr; min-height: 3; }
    #paste { border: solid #2b4452; }
    #form-grid { grid-size: 2; grid-columns: 1fr 1fr; grid-gutter: 0 1; height: auto; }
    .form-field { height: 4; }
    .form-field.full { column-span: 2; }
    .field-label { height: 1; }
    Select { margin: 0; }
    Checkbox { height: 3; }
    Checkbox > .toggle--button { background: #162630; color: #162630; }
    Checkbox.-on > .toggle--button { background: #162630; color: #79dfc5; }
    .error { height: auto; max-height: 3; color: #ffa89e; }
    .prompt-buttons { height: 3; }
    Button { margin-right: 1; min-width: 10; }
    #delete-phrase { height: auto; max-height: 3; color: #ffd095; }
    #busy { height: 3; }
    .compact #sidebar { display: none; }
    .short .prompt.choice, .short .prompt.choice.home { height: 14; }
    .short .prompt.form { height: 16; }
    .short .prompt.multiline { height: 13; }
    .short .hint { max-height: 1; }
    FilePicker { align: center middle; background: #000000 50%; }
    #file-dialog { width: 90%; height: 90%; border: round #79dfc5; background: #101820; padding: 1; }
    #folder-bar { height: 3; }
    #folder { width: 1fr; }
    #file-tree { height: 1fr; }
    #selected-file { height: auto; max-height: 3; color: #b7cbd7; }
    """

    def __init__(self, directory: Path, *, simulate: bool = False, setup: bool = False, clear_through: date | None = None) -> None:
        super().__init__()
        self.directory, self.simulate, self.setup, self.clear_through = directory, simulate, setup, clear_through
        self.stopping = Event()
        self.session_finished = Event()
        self.active_request: Request | None = None
        self.session_worker: Worker[None] | None = None
        self.failure: BaseException | None = None
        self.output_lines: list[str] = []

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("Opening saved work…", id="status", markup=False)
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

    def on_resize(self, event: Resize) -> None:
        self.set_class(event.size.width < 100, "compact")
        self.set_class(event.size.height < 34, "short")

    @on(ActivityLog.Resized)
    def activity_resized(self) -> None:
        self.call_after_refresh(self.reflow_output)

    def reflow_output(self) -> None:
        # RichLog wraps when writing, not when resized. Replay this action's text.
        log = self.query_one("#activity", RichLog)
        log.clear()
        for line in self.output_lines:
            log.write(Text(line))

    def serve(self) -> None:
        def write(value: str) -> None:
            self.post_message(Output(value))
        try:
            code = run_session(self.directory, simulate=self.simulate, setup=self.setup, clear_through=self.clear_through,
                               terminal_factory=lambda *args, **kwargs: InteractiveTerminal(*args, app=self, **kwargs),
                               write=write)
            self.post_message(Finished(code))
        finally:
            self.session_finished.set()

    @on(Output)
    def output(self, event: Output) -> None:
        self.output_lines.append(event.value)
        self.query_one("#activity", RichLog).write(Text(event.value))

    @on(Context)
    def context(self, event: Context) -> None:
        self.query_one("#sidebar", Static).update(event.sidebar)
        self.query_one("#status", Static).update(event.status)

    @on(Question)
    async def question(self, event: Question) -> None:
        request = event.request
        if self.stopping.is_set():
            request.ready.set()
            return
        self.active_request = request
        host = self.query_one("#prompt-host", Vertical)
        await host.remove_children()
        await host.mount(PromptPane(request.prompt, lambda answer: self.reply(request, answer), lambda: self.reply(request, None)))
        self.query_one("#busy").display = False

    def reply(self, request: Request, answer: Answer | None) -> None:
        if self.active_request is not request or request.ready.is_set():
            return
        self.active_request = None
        if request.prompt.home and answer is not None:
            self.output_lines.clear()
            self.query_one("#activity", RichLog).clear()
        self.query_one("#busy").display = True
        self.query_one("#status", Static).update("Working…" if not self.stopping.is_set() else "Finishing the current action before closing…")
        request.answer = answer
        request.ready.set()

    async def action_back(self) -> None:
        if self.screen is not self.screen_stack[0]:
            return
        panes = list(self.query(PromptPane))
        if panes:
            panes[0].cancel()

    def action_submit(self) -> None:
        if self.screen is self.screen_stack[0]:
            panes = list(self.query(PromptPane))
            if panes:
                panes[0].submit()

    def action_search(self) -> None:
        fields = list(self.screen.query("#filter"))
        if fields:
            cast(Input, fields[0]).focus()

    async def action_quit(self) -> None:
        self.stopping.set()
        cancel_authorization()  # a sign-in waiting for the browser would otherwise delay closing
        if self.active_request:
            self.reply(self.active_request, None)
        self.query_one("#status", Static).update("Finishing the current action before closing…")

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
            self.exit(1, message="The interface stopped unexpectedly. Reopen saved work with --plain and report the step that failed.")
