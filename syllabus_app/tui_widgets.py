"""Terminal widgets: choices, forms and a file picker. No storage or calendar writes."""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Literal

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, Checkbox, DirectoryTree, Input, OptionList, Select, Static, TextArea
from textual.widgets.option_list import Option

from syllabus_app.terminal import FileKind, expanded_path

type Answer = str | dict[str, str | bool]


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    value: str | bool = ""
    choices: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Prompt:
    title: str
    kind: Literal["choice", "input", "file", "multiline", "delete", "form", "review"] = "input"
    value: str = ""
    options: tuple[str, ...] = ()
    disabled: frozenset[int] = frozenset()
    selected: int = 0
    hint: str = ""
    error: str = ""
    home: bool = False
    save_path: bool = False
    files: FileKind = "syllabus"  # which files Browse shows
    phrase: str = ""
    fields: tuple[Field, ...] = ()
    submit_label: str = "Continue"
    cancel_label: str = "Back"
    error_field: str = ""
    body: str = ""
    edited: bool = False  # the form already holds typed changes (it was redrawn after an error)


# What Browse lists for each kind of file prompt, and how its hint names them.
FILE_KINDS: dict[FileKind, tuple[str, frozenset[str]]] = {
    "syllabus": ("PDF, text and Markdown files", frozenset({".pdf", ".txt", ".md", ".markdown", ".text"})),
    "credentials": ("JSON files (the Google Desktop credentials file)", frozenset({".json"})),
}


class CandidateTree(DirectoryTree):
    """Hide dot-folders and show only the files the current prompt can use."""

    def __init__(self, path: Path, suffixes: frozenset[str], *, id: str | None = None) -> None:
        self.suffixes = suffixes
        super().__init__(path, id=id)

    def filter_paths(self, paths):
        return [p for p in paths if not p.name.startswith(".") and (p.suffix.lower() in self.suffixes or is_folder(p))]


def is_folder(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def start_folder() -> Path:
    home = Path.home()
    return next((p for p in (home / "Downloads", home / "Documents", home) if is_folder(p)), home)


class FilePicker(ModalScreen[Path | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, value: str, files: FileKind = "syllabus") -> None:
        super().__init__()
        self.described, self.suffixes = FILE_KINDS[files]
        try:
            start = expanded_path(value) if value else start_folder()
            self.folder = start.parent if not start.is_dir() else start
        except (ValueError, OSError):
            self.folder = start_folder()
        if not self.folder.is_dir():
            self.folder = start_folder()
        self.selected_file: Path | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="file-dialog"):
            yield Static("Choose a file", classes="prompt-title")
            yield Static(
                f"Showing {self.described}. Select one, then Use file; then press Continue.", classes="hint"
            )
            with Horizontal(id="folder-bar"):
                yield Input(str(self.folder), id="folder")
                yield Button("Go", id="folder-go")
                yield Button("Up", id="folder-up")
            with Horizontal(id="shortcuts"):
                for name in ("Downloads", "Documents", "Desktop"):
                    yield Button(name, id="go-" + name.lower())
            yield CandidateTree(self.folder, self.suffixes, id="file-tree")
            yield Static("No file selected", id="selected-file", markup=False)
            with Horizontal(classes="prompt-buttons"):
                yield Button("Use file", id="use-file", variant="primary", disabled=True)
                yield Button("Cancel", id="file-cancel")

    def on_mount(self) -> None:
        self.query_one(DirectoryTree).focus()

    def action_cancel(self) -> None:
        self.dismiss(None)

    def open_folder(self, folder: Path) -> None:
        if not folder.is_dir():
            self.query_one("#selected-file", Static).update("Folder not found.")
            return
        try:
            next(folder.iterdir(), None)
        except PermissionError:
            self.query_one("#selected-file", Static).update(
                "Access denied: Windows or macOS does not allow this app to open that folder."
            )
            return
        except OSError as error:
            self.query_one("#selected-file", Static).update(f"Cannot open that folder: {error.strerror or error}")
            return
        self.folder = folder
        self.selected_file = None
        self.query_one("#folder", Input).value = str(folder)
        self.query_one(DirectoryTree).path = folder
        self.query_one("#use-file", Button).disabled = True
        self.query_one("#selected-file", Static).update("Select a file, including its filename.")
        self.query_one(DirectoryTree).focus()

    @on(Input.Submitted, "#folder")
    def folder_entered(self) -> None:
        self.go()

    def go(self) -> None:
        try:
            self.open_folder(expanded_path(self.query_one("#folder", Input).value))
        except (ValueError, OSError):
            self.query_one("#selected-file", Static).update("Enter an accessible folder path.")

    @on(DirectoryTree.FileSelected)
    def file_selected(self, event: DirectoryTree.FileSelected) -> None:
        self.selected_file = event.path
        self.query_one("#selected-file", Static).update(str(event.path))
        self.query_one("#use-file", Button).disabled = False
        self.query_one("#use-file", Button).focus()

    @on(Button.Pressed)
    def button(self, event: Button.Pressed) -> None:
        event.stop()
        match event.button.id:
            case "file-cancel":
                self.action_cancel()
            case "folder-go":
                self.go()
            case "folder-up":
                self.open_folder(self.folder.parent)
            case "go-downloads" | "go-documents" | "go-desktop":
                self.open_folder(Path.home() / str(event.button.id)[3:].title())
            case "use-file":
                if self.selected_file and self.selected_file.is_file():
                    self.dismiss(self.selected_file)


def marked(label: str, on: bool) -> str:
    return f"{'[x]' if on else '[ ]'} {label}"


class PromptPane(Vertical):
    """One prompt instance per decision prevents stale clicks answering the next one."""

    BINDINGS = [
        Binding("up", "review_up", show=False),
        Binding("down", "review_down", show=False),
        Binding("pageup", "review_page_up", show=False),
        Binding("pagedown", "review_page_down", show=False),
        Binding("home", "review_home", show=False),
        Binding("end", "review_end", show=False),
        Binding("left", "review_other", show=False),
        Binding("right", "review_other", show=False),
    ]

    def __init__(self, prompt: Prompt, submit: Callable[[Answer], None], cancel: Callable[[], None]) -> None:
        super().__init__(classes="prompt " + prompt.kind + (" home" if prompt.home else ""))
        self.prompt, self.submit_answer, self.cancel_answer = prompt, submit, cancel
        self.answered = False
        self.confirming = False
        self.held = False
        self.remembered: Widget | None = None

    def compose(self) -> ComposeResult:
        prompt = self.prompt
        yield Static(Text(prompt.title), classes="prompt-title")
        if prompt.hint:
            yield Static(Text(prompt.hint), classes="hint")
        if prompt.kind == "choice":
            if len(prompt.options) > 8:
                yield Input(placeholder="Search choices (Ctrl+F)…", id="filter", select_on_focus=False)
            yield OptionList(
                *(
                    Option(Text(label), id=str(i), disabled=i in prompt.disabled)
                    for i, label in enumerate(prompt.options)
                ),
                id="choices",
                classes="body",
                markup=False,
                compact=True,
            )
        elif prompt.kind == "multiline":
            yield TextArea(prompt.value, id="paste", classes="body", soft_wrap=True, show_line_numbers=False)
        elif prompt.kind == "review":
            with VerticalScroll(id="review-body", classes="body"):
                yield Static(Text(prompt.body), id="review-text")
        elif prompt.kind == "form":
            with VerticalScroll(id="fields", classes="body"):
                with Grid(id="form-grid"):
                    for field in prompt.fields:
                        with Vertical(classes="form-field" + (" full" if field.key == "title" else "")):
                            if isinstance(field.value, bool):
                                yield Checkbox(marked(field.label, field.value), field.value, id=field.key)
                            else:
                                yield Static(Text(field.label), classes="field-label")
                                if field.choices:
                                    yield Select(
                                        [(Text(label), value) for label, value in field.choices],
                                        value=field.value,
                                        allow_blank=False,
                                        id=field.key,
                                        compact=True,
                                    )
                                else:
                                    yield Input(field.value, id=field.key, compact=True)
        else:
            if prompt.kind == "delete":
                yield Static(Text(prompt.phrase), id="delete-phrase")
            yield Input(
                prompt.value,
                id="answer",
                placeholder="Type the exact phrase above" if prompt.kind == "delete" else "",
                select_on_focus=True,
            )
        yield Static(Text(prompt.error), id="validation", classes="error")
        # (display is toggled in on_mount/problem so an empty message takes no row)
        with Horizontal(classes="prompt-buttons"):
            yield Button(
                prompt.submit_label,
                id="submit",
                variant="error" if prompt.kind == "delete" else "primary",
                disabled=prompt.kind == "delete",
            )
            if prompt.kind == "file" and not prompt.save_path:
                yield Button("Browse…", id="browse")
            yield Button(prompt.cancel_label, id="back", disabled=prompt.home)

    def problem(self, text: str) -> None:
        message = self.query_one("#validation", Static)
        message.update(Text(text))
        message.display = bool(text)
        self.fit()

    def fit(self) -> None:
        """Give the scrolling body whatever height is left so title and buttons are never clipped."""
        bodies = list(self.query(".body"))
        if not bodies:
            return
        body = bodies[0]
        reviewing = self.prompt.kind == "review"
        others = sum(w.outer_size.height for w in self.children if w is not body and w.display)
        room = self.app.size.height - 3 - (0 if reviewing else 3) - 2 - others
        room = max(3, room)
        body.styles.max_height = room
        if reviewing or self.prompt.kind == "multiline":
            body.styles.height = room

    def on_resize(self) -> None:
        self.call_after_refresh(self.fit)

    def on_mount(self) -> None:
        self.query_one("#validation", Static).display = bool(self.prompt.error)
        self.call_after_refresh(self.fit)
        prompt = self.prompt
        if prompt.kind == "choice":
            self.query_one(OptionList).highlighted = prompt.selected
        elif prompt.kind == "form":
            self.call_after_refresh(self.query_one("#fields", VerticalScroll).scroll_home, animate=False)
        self.default_focus().focus()

    def default_focus(self) -> Widget:
        """The widget that should have the keyboard when this prompt appears (or comes back)."""
        prompt = self.prompt
        if prompt.kind == "choice":
            return self.query_one(OptionList)
        if prompt.kind == "multiline":
            return self.query_one(TextArea)
        if prompt.kind == "review":
            return self.query_one("#back" if prompt.selected else "#submit", Button)
        if prompt.kind == "form":
            if prompt.error_field and (hit := self.query("#" + prompt.error_field)):
                return hit.first()
            return self.query("#fields Input, #fields Select, #fields Checkbox").first()
        return self.query_one("#answer", Input)

    def hold(self, held: bool) -> None:
        """Stop answering keys while the window is too small to see this prompt; give the keyboard back after."""
        if self.answered or held == self.held:
            return
        self.held = held
        if held:
            focused = self.screen.focused
            self.remembered = focused if focused is not None and self in focused.ancestors else None
            self.disabled = True
            return
        self.disabled = False
        target = self.remembered if self.remembered is not None and self.remembered.is_attached else None
        self.remembered = None
        self.call_after_refresh((target or self.default_focus()).focus)

    def send(self, answer: Answer) -> None:
        if self.answered:
            return
        self.answered = True
        self.disabled = True
        self.submit_answer(answer)

    def dirty(self) -> bool:
        prompt = self.prompt
        if prompt.kind == "multiline":
            return bool(self.query_one(TextArea).text.strip())
        if prompt.kind == "form":
            return prompt.edited or any(self.field_value(f) != f.value for f in prompt.fields)
        return False

    def field_value(self, field: Field) -> str | bool:
        widget = self.query_one("#" + field.key)
        if isinstance(widget, Checkbox):
            return widget.value
        if isinstance(widget, (Input, Select)):
            return str(widget.value)
        return ""

    def cancel(self) -> None:
        if self.answered or self.prompt.home:
            return
        if self.dirty() and not self.confirming:
            self.confirming = True
            self.problem("You have typed changes. Press Esc again to discard them, or keep editing.")
            return
        self.answered = True
        self.disabled = True
        self.cancel_answer()

    def scroll_review(self, action: str) -> None:
        if self.prompt.kind == "review":
            getattr(self.query_one("#review-body", VerticalScroll), action)(animate=False)

    def step_choices(self, direction: int) -> bool:
        """Up/Down in the search box move the highlighted choice (the box keeps the keyboard)."""
        if self.prompt.kind != "choice" or not isinstance(self.screen.focused, Input):
            return False
        choices = self.query_one(OptionList)
        choices.action_cursor_down() if direction > 0 else choices.action_cursor_up()
        return True

    def action_review_up(self) -> None:
        if not self.step_choices(-1):
            self.scroll_review("scroll_up")

    def action_review_down(self) -> None:
        if not self.step_choices(1):
            self.scroll_review("scroll_down")

    def action_review_page_up(self) -> None:
        self.scroll_review("scroll_page_up")

    def action_review_page_down(self) -> None:
        self.scroll_review("scroll_page_down")

    def action_review_other(self) -> None:
        if self.prompt.kind == "review":
            self.screen.focus_next()

    def action_review_home(self) -> None:
        self.scroll_review("scroll_home")

    def action_review_end(self) -> None:
        self.scroll_review("scroll_end")

    def submit(self) -> None:
        if self.answered:
            return
        prompt = self.prompt
        if prompt.kind == "choice":
            option = self.query_one(OptionList).highlighted_option
            if option and not option.disabled and option.id is not None:
                self.send(option.id)
        elif prompt.kind == "multiline":
            self.send(self.query_one(TextArea).text)
        elif prompt.kind == "review":
            self.send("yes")
        elif prompt.kind == "form":
            values: dict[str, str | bool] = {}
            for field in prompt.fields:
                widget = self.query_one("#" + field.key)
                if isinstance(widget, Checkbox):
                    values[field.key] = widget.value
                elif isinstance(widget, Input):
                    values[field.key] = widget.value
                elif isinstance(widget, Select):
                    values[field.key] = str(widget.value)
            self.send(values)
        else:
            answer = self.query_one("#answer", Input).value
            if prompt.kind == "delete" and answer != prompt.phrase:
                self.problem("Enter the exact phrase to enable deletion, or choose Back.")
                return
            self.send(answer)

    @on(Input.Changed, "#filter")
    def filter_choices(self, event: Input.Changed) -> None:
        choices = self.query_one(OptionList)
        choices.clear_options().add_options(
            Option(Text(label), id=str(i), disabled=i in self.prompt.disabled)
            for i, label in enumerate(self.prompt.options)
            if event.value.casefold() in label.casefold()
        )
        choices.highlighted = next((i for i, option in enumerate(choices.options) if not option.disabled), None)
        empty = choices.highlighted is None
        self.query_one("#submit", Button).disabled = empty
        self.problem("No available matches. Change or clear the search." if empty else "")

    @on(Input.Changed, "#answer")
    def changed(self, event: Input.Changed) -> None:
        if self.prompt.kind == "delete":
            self.query_one("#submit", Button).disabled = event.value != self.prompt.phrase

    @on(Input.Changed, "#day")
    def date_changed(self, event: Input.Changed) -> None:
        if self.prompt.kind == "form":
            self.query_one("#submit", Button).label = (
                "Save without date" if event.value.strip() in {"", "-"} else "Save and confirm"
            )

    @on(Checkbox.Changed)
    def checkbox_changed(self, event: Checkbox.Changed) -> None:
        event.checkbox.label = Text(marked(str(event.checkbox.label).split("] ", 1)[-1], event.value))

    @on(Input.Submitted)
    def input_entered(self, event: Input.Submitted) -> None:
        event.stop()
        last = [f.key for f in self.prompt.fields if not isinstance(f.value, bool) and not f.choices][-1:]
        if event.input.id == "filter" or (self.prompt.kind == "form" and event.input.id in last):
            self.submit()  # Enter on the last field of a form saves it.
        elif self.prompt.kind == "form":
            self.screen.focus_next()
        else:
            self.submit()

    @on(OptionList.OptionSelected)
    def selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        if event.option.id is not None and not event.option.disabled:
            self.send(event.option.id)

    @on(Button.Pressed)
    def button(self, event: Button.Pressed) -> None:
        event.stop()
        match event.button.id:
            case "submit":
                self.submit()
            case "back":
                if self.prompt.kind == "review":
                    self.send("no")
                else:
                    self.cancel()
            case "browse":
                self.app.push_screen(
                    FilePicker(self.query_one("#answer", Input).value, self.prompt.files), self.picked
                )

    def picked(self, path: Path | None) -> None:
        if path is not None and not self.answered:
            field = self.query_one("#answer", Input)
            field.value = str(path)
            self.query_one("#submit", Button).focus()  # Enter now continues with this file.
