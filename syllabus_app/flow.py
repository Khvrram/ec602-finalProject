"""Control flow shared by the plain and interactive prompts: cancelling and stepping back through chained questions."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class Back(Exception):
    """The student cancelled the current question (Esc in the interface, /back in plain mode)."""


class MenuBack(Back):
    """Back at a menu itself, with nothing in progress: there is nothing to cancel, only a menu to leave."""


class Stop(Exception):
    """A chained flow ends here with nothing to do (its reason was already said)."""


@dataclass(frozen=True)
class Quiet:
    """An answer worked out without asking; stepping back passes over it."""

    value: Any = None


# One question in a chain: step(previous_answer, answers_so_far) returns the answer.
type Step = Callable[[Any, list[Any]], Any]


def held(current: Any, ask: Callable[[Any], Any]) -> Step:
    """A question that starts from `current` and, after stepping back, from its own previous answer."""
    memory: list[Any] = []

    def step(_previous: Any, _so_far: list[Any]) -> Any:
        memory[:] = [ask(memory[0] if memory else current)]
        return memory[0]

    return step
