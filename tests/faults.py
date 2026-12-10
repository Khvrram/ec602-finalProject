"""Fault injection for the simulated provider: any call, any attempt, before or after it applies."""

from collections import Counter
from pathlib import Path
from typing import Any

from syllabus_app.simulation import SimulatedProvider
from syllabus_app.sync import RemoteEvent, Target

WRITES = ("create", "update", "delete")


class FaultProvider(SimulatedProvider):
    """Raise a chosen error on the nth call (1-based) of a method.

    `stage="before"` fails without effect; `stage="after"` lets the write apply
    and then loses the reply, the case that needs reconciliation.

        provider.inject("create", 2, TimeoutError("lost"), stage="after")
        provider.fail = ("create", 1, "after")   # shorthand for a TimeoutError
    """

    def __init__(self, path: Path, account: str = "demo-student") -> None:
        super().__init__(path, account)
        self.calls = {kind: 0 for kind in WRITES}
        self.reads: Counter[str] = Counter()
        self.fail: tuple[str, int, str] | None = None
        self.faults: dict[tuple[str, int, str], BaseException] = {}

    def inject(self, method: str, nth: int, error: BaseException, stage: str = "before") -> None:
        self.faults[method, nth, stage] = error

    def count(self, method: str) -> int:
        return self.calls[method] if method in self.calls else self.reads[method]

    def boundary(self, kind: str, stage: str) -> None:
        if stage == "before":
            if kind in self.calls:
                self.calls[kind] += 1
            else:
                self.reads[kind] += 1
        key = (kind, self.count(kind), stage)
        if self.fail == key:
            self.fail = None
            raise TimeoutError("Simulated lost response")
        if key in self.faults:
            raise self.faults.pop(key)

    def _wrapped(self, kind: str, call, *args: Any):
        self.boundary(kind, "before")
        result = call(*args)
        self.boundary(kind, "after")
        return result

    def get(self, target: Target, event_id: str) -> RemoteEvent | None:
        return self._wrapped("get", super().get, target, event_id)

    def app_events(self, target: Target) -> list[RemoteEvent]:
        return self._wrapped("app_events", super().app_events, target)

    def create(self, target: Target, event_id: str, payload: dict[str, Any]):
        return self._wrapped("create", super().create, target, event_id, payload)

    def update(self, target: Target, event_id: str, payload: dict[str, Any], version: str):
        return self._wrapped("update", super().update, target, event_id, payload, version)

    def delete(self, target: Target, event_id: str, version: str) -> None:
        return self._wrapped("delete", super().delete, target, event_id, version)
