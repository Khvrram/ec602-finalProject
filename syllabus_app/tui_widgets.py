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
from textual.widgets import Button, Checkbox, DirectoryTree, Input, OptionList, Select, Static, TextArea
from textual.widgets.option_list import Option

from syllabus_app.terminal import expanded_path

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
    kind: Literal["choice", "input", "file", "multiline", "delete", "form"] = "input"
    value: str = ""
    options: tuple[str, ...] = ()
    disabled: frozenset[int] = frozenset()
    selected: int = 0
    hint: str = ""
    error: str = ""
    home: bool = False
    save_path: bool = False
    phrase: str = ""
    fields: tuple[Field, ...] = ()
    submit_label: str = "Continue"


class FilePicker(ModalScreen[Path | None]):
    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, value: str) -> None:
        super().__init__()
        try:
            start = expanded_path(value) if value else Path.home()
            self.folder = start.parent if not start.is_dir() else start
        except (ValueError, OSError):
            self.folder = Path.home()
        if not self.folder.is_dir():
            self.folder = Path.home()
        self.selected_file: Path | None = None

    def compose(self) -> ComposeResult:
        with Vertical(id="file-dialog"):
            yield Static("Choose a file", classes="prompt-title")
            yield Static("Enter a folder path, or expand folders below. Select a file, then Use file.", classes="hint")
            with Horizontal(id="folder-bar"):
                yield Input(str(self.folder), id="folder")
                yield Button("Go", id="folder-go")
                yield Button("Up", id="folder-up")
            yield DirectoryTree(self.folder, id="file-tree")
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
            case "use-file":
                if self.selected_file and self.selected_file.is_file():
                    self.dismiss(self.selected_file)


class PromptPane(Vertical):
    """One prompt instance per decision prevents stale clicks answering the next one."""

    def __init__(self, prompt: Prompt, submit: Callable[[Answer], None], cancel: Callable[[], None]) -> None:
        super().__init__(classes="prompt " + prompt.kind + (" home" if prompt.home else ""))
        self.prompt, self.submit_answer, self.cancel_answer = prompt, submit, cancel
        self.answered = False

    def compose(self) -> ComposeResult:
        prompt = self.prompt
        yield Static(Text(prompt.title), classes="prompt-title")
        if prompt.hint:
            yield Static(Text(prompt.hint), classes="hint")
        if prompt.kind == "choice":
            if len(prompt.options) > 3:
                yield Input(placeholder="Search choices…", id="filter", select_on_focus=False)
            yield OptionList(*(Option(Text(label), id=str(i), disabled=i in prompt.disabled)
                               for i, label in enumerate(prompt.options)), id="choices", markup=False, compact=True)
        elif prompt.kind == "multiline":
            yield TextArea(prompt.value, id="paste", soft_wrap=True, show_line_numbers=False)
        elif prompt.kind == "form":
            with VerticalScroll(id="fields"):
                with Grid(id="form-grid"):
                    for field in prompt.fields:
                        with Vertical(classes="form-field" + (" full" if field.key == "title" else "")):
                            if isinstance(field.value, bool):
                                yield Checkbox(field.label, field.value, id=field.key)
                            else:
                                yield Static(Text(field.label), classes="field-label")
                                if field.choices:
                                    yield Select([(Text(label), value) for label, value in field.choices], value=field.value, allow_blank=False, id=field.key)
                                else:
                                    yield Input(field.value, id=field.key)
        else:
            if prompt.kind == "delete":
                yield Static(Text(prompt.phrase), id="delete-phrase")
            yield Input(prompt.value, id="answer", placeholder="Type the exact phrase above" if prompt.kind == "delete" else "", select_on_focus=True)
        yield Static(Text(prompt.error), id="validation", classes="error")
        with Horizontal(classes="prompt-buttons"):
            yield Button(prompt.submit_label, id="submit", variant="error" if prompt.kind == "delete" else "primary", disabled=prompt.kind == "delete")
            if prompt.kind == "file" and not prompt.save_path:
                yield Button("Browse…", id="browse")
            yield Button("Back", id="back", disabled=prompt.home)

    def on_mount(self) -> None:
        prompt = self.prompt
        if prompt.kind == "choice":
            choices = self.query_one(OptionList)
            choices.highlighted = prompt.selected
            choices.focus()
        elif prompt.kind == "multiline":
            self.query_one(TextArea).focus()
        elif prompt.kind == "form":
            self.query_one("#fields").query("Input, Select, Checkbox").first().focus()
            self.call_after_refresh(self.query_one("#fields", VerticalScroll).scroll_home, animate=False)
        else:
            self.query_one("#answer", Input).focus()

    def send(self, answer: Answer) -> None:
        if self.answered:
            return
        self.answered = True
        self.disabled = True
        self.submit_answer(answer)

    def cancel(self) -> None:
        if not self.answered and not self.prompt.home:
            self.answered = True
            self.disabled = True
            self.cancel_answer()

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
                self.query_one("#validation", Static).update("Enter the exact phrase to enable deletion, or choose Back.")
                return
            self.send(answer)

    @on(Input.Changed, "#filter")
    def filter_choices(self, event: Input.Changed) -> None:
        choices = self.query_one(OptionList)
        choices.clear_options().add_options(
            Option(Text(label), id=str(i), disabled=i in self.prompt.disabled)
            for i, label in enumerate(self.prompt.options) if event.value.casefold() in label.casefold()
        )
        choices.highlighted = next((i for i, option in enumerate(choices.options) if not option.disabled), None)
        empty = choices.highlighted is None
        self.query_one("#submit", Button).disabled = empty
        self.query_one("#validation", Static).update("No available matches. Change or clear the search." if empty else "")

    @on(Input.Changed, "#answer")
    def changed(self, event: Input.Changed) -> None:
        if self.prompt.kind == "delete":
            self.query_one("#submit", Button).disabled = event.value != self.prompt.phrase

    @on(Input.Changed, "#day")
    def date_changed(self, event: Input.Changed) -> None:
        if self.prompt.kind == "form":
            self.query_one("#submit", Button).label = "Save without date" if event.value.strip() in {"", "-"} else "Save and confirm"

    @on(Input.Submitted)
    def input_entered(self, event: Input.Submitted) -> None:
        event.stop()
        if event.input.id == "filter":
            self.submit()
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
                self.cancel()
            case "browse":
                self.app.push_screen(FilePicker(self.query_one("#answer", Input).value), self.picked)

    def picked(self, path: Path | None) -> None:
        if path is not None and not self.answered:
            field = self.query_one("#answer", Input)
            field.value = str(path)
            field.focus()
