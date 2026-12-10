"""Drive the plain terminal with scripted answers that pick numbered menu entries by label (#116).

A script made of menu numbers silently shifts every later answer when a menu entry is added or
reordered, and then fails far away as an "unused answers" assertion. `Pick("Class meetings")`
resolves against the menu the terminal just printed and fails with that menu when the label is gone.
"""

from collections.abc import Sequence

from scripts.rehearse_demo import Pick

from syllabus_app.store import Store
from syllabus_app.sync import Provider
from syllabus_app.terminal import Terminal

__all__ = ["Pick", "Script", "run_plain"]


class Script:
    """A scripted `read`/`write` pair for `Terminal`, recording the whole transcript."""

    def __init__(self, answers: Sequence[str | Pick]) -> None:
        self.entries = iter(answers)
        self.transcript: list[str] = []
        self.failure: AssertionError | None = None

    def read(self, prompt: str) -> str:
        try:
            return self._answer(prompt)
        except AssertionError as error:
            # The terminal's last-resort handler turns exceptions into a message and keeps looping.
            self.failure = self.failure or error
            raise

    def _answer(self, prompt: str) -> str:
        try:
            answer = next(self.entries)
        except StopIteration:
            raise AssertionError(f"The scripted answers ended at {prompt!r}; the flow asks more than the test expects"
                                 ) from None
        if isinstance(answer, Pick):
            answer = answer.resolve(prompt, self.transcript)
        self.transcript.append(prompt + answer)
        return answer

    def write(self, text: str) -> None:
        self.transcript.append(text)

    @property
    def text(self) -> str:
        return "\n".join(self.transcript)

    def assert_consumed(self) -> None:
        if self.failure is not None:
            raise self.failure
        extra = next(self.entries, None)
        assert extra is None, f"The flow ended with unused scripted answers starting at {extra!r}"


def run_plain(store: Store, answers: Sequence[str | Pick], provider: Provider | None = None) -> str:
    """Run the plain main menu to its end; every answer must be consumed. Returns the transcript."""
    script = Script(answers)
    Terminal(store, provider, read=script.read, write=script.write).run()
    script.assert_consumed()
    return script.text
