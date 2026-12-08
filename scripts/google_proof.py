"""Controlled Google Calendar experiment; run with ``python -m scripts.google_proof``.

Plans and remote IDs are saved before writes. Only those IDs, with matching
private ownership markers, can be updated or removed. No production sync UI is
claimed here; this is the small capability experiment required by ticket #17.
"""

import argparse
import json
import os
import re
import sys
import tempfile
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.parse import quote
from zoneinfo import ZoneInfo

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from requests import RequestException

from scripts.google_auth import (
    ProofError, data_directory, default_client_path, load_client,
    native_keyring, stored_credentials,
)

APP_MARKER = "syllabus-calendar-sprint1"
BASE_URL = "https://www.googleapis.com/calendar/v3"
type JsonObject = dict[str, Any]


class ApiError(ProofError):
    def __init__(self, status: int) -> None:
        self.status = status
        advice = {
            401: "Run login again; account access expired or was revoked.",
            403: "Check that Calendar API is enabled, both permissions were granted, and the calendar is writable.",
            409: "The event ID already exists; resume the saved run to reconcile it.",
            412: "The remote event changed; review it before retrying.",
            429: "Google rate-limited the request. Wait, then resume the same run.",
        }.get(status, "Resume the same saved run after checking the service.")
        super().__init__(f"Google Calendar returned HTTP {status}. {advice}")


class InterruptedProof(ProofError):
    """An intentional failure probe; the saved plan remains safe to resume."""


class CalendarApi(Protocol):
    def call(
        self, method: str, path: str, *, params: dict[str, str] | None = None,
        body: JsonObject | None = None, etag: str | None = None,
    ) -> JsonObject: ...


class GoogleApi:
    def __init__(self, session: AuthorizedSession) -> None:
        self.session = session

    def call(
        self, method: str, path: str, *, params: dict[str, str] | None = None,
        body: JsonObject | None = None, etag: str | None = None,
    ) -> JsonObject:
        try:
            response = self.session.request(
                method, BASE_URL + path, params=params, json=body,
                headers={"If-Match": etag} if etag else {},
                timeout=(10, 30), allow_redirects=False,
            )
        except GoogleAuthError:
            raise ProofError("Saved Google access could not be refreshed. Run login again.") from None
        except RequestException:
            raise ProofError("Network request failed; its outcome may be unknown. Resume the same saved run, which reuses its event IDs.") from None
        if not 200 <= response.status_code < 300:
            raise ApiError(response.status_code)
        if response.status_code == 204:
            return {}
        try:
            result = response.json()
            if not isinstance(result, dict):
                raise ValueError
            return result
        except ValueError:
            raise ProofError("Google returned an unexpected response; resume the saved run.") from None


@dataclass
class ProofEvent:
    event_id: str
    kind: Literal["all_day", "timed"]
    initial_color: str
    final_color: str
    status: Literal["planned", "created", "updated", "deleted"] = "planned"
    etag: str | None = None


@dataclass
class ProofRun:
    run_id: str
    account_id: str
    calendar_id: str
    timezone: str
    created_at: str
    timed_start: str
    all_day_date: str
    time_min: str
    time_max: str
    events: list[ProofEvent]
    calendar_before: JsonObject
    unrelated_before: dict[str, str]
    checks: dict[str, bool] = field(default_factory=dict)
    observations: JsonObject = field(default_factory=dict)
    schema: int = 1


def run_path(run_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", run_id):
        raise ProofError("Use the full run ID printed by prepare.")
    return data_directory() / "proof" / f"{run_id}.json"


def save_run(path: Path, run: ProofRun) -> None:
    """Atomic checkpoint; a failed write never replaces the previous plan."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(asdict(run), stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_run(path: Path) -> ProofRun:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["events"] = [ProofEvent(**item) for item in raw["events"]]
        run = ProofRun(**raw)
        if (run.schema != 1 or not re.fullmatch(r"[0-9a-f]{32}", run.run_id)
                or len(run.events) != 2 or len({e.event_id for e in run.events}) != 2
                or {e.kind for e in run.events} != {"all_day", "timed"}
                or not run.account_id or not run.calendar_id or run.calendar_id == "primary"):
            raise ValueError
        ZoneInfo(run.timezone)
        date.fromisoformat(run.all_day_date)
        for instant in (run.created_at, run.timed_start, run.time_min, run.time_max):
            if datetime.fromisoformat(instant).tzinfo is None:
                raise ValueError
        for event in run.events:
            if (not re.fullmatch(r"[0-9a-f]{32}", event.event_id)
                    or event.status not in {"planned", "created", "updated", "deleted"}
                    or not re.fullmatch(r"[0-9]+", event.initial_color)
                    or not re.fullmatch(r"[0-9]+", event.final_color)):
                raise ValueError
        return run
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ProofError("The saved proof plan is missing or invalid. Do not guess event IDs for cleanup.") from None


def paged_items(api: CalendarApi, path: str, params: dict[str, str]) -> list[JsonObject]:
    items: list[JsonObject] = []
    seen_tokens: set[str] = set()
    query = dict(params)
    while True:
        response = api.call("GET", path, params=query)
        items.extend(response.get("items", []))
        token = response.get("nextPageToken")
        if not token:
            return items
        if token in seen_tokens:
            raise ProofError("Google repeated a pagination token; no writes were attempted by this read.")
        seen_tokens.add(token)
        query["pageToken"] = token


def calendars(api: CalendarApi) -> list[JsonObject]:
    return paged_items(api, "/users/me/calendarList", {"showHidden": "true"})


def select_calendar(entries: list[JsonObject], choice: str) -> tuple[str, JsonObject]:
    primary = next((c for c in entries if c.get("primary")), None)
    if not primary:
        raise ProofError("Google did not return a primary calendar for this account.")
    selected = primary if choice == "primary" else next((c for c in entries if c.get("id") == choice), None)
    if not selected or selected.get("accessRole") not in {"owner", "writer"}:
        raise ProofError("Select a calendar with permission to create and manage private events.")
    return primary["id"], selected


def event_path(run: ProofRun, event: ProofEvent | None = None) -> str:
    path = f"/calendars/{quote(run.calendar_id, safe='')}/events"
    return path if event is None else path + "/" + quote(event.event_id, safe="")


def calendar_settings(calendar: JsonObject) -> JsonObject:
    keys = ("summary", "timeZone", "colorId", "backgroundColor", "foregroundColor", "defaultReminders", "notificationSettings", "accessRole")
    return {key: calendar.get(key) for key in keys}


def unrelated_versions(api: CalendarApi, run: ProofRun) -> dict[str, str]:
    # Read only IDs/versions in the experiment's date window, not event contents.
    items = paged_items(api, event_path(run), {
        "timeMin": run.time_min, "timeMax": run.time_max, "singleEvents": "true",
        "fields": "items(id,etag),nextPageToken", "maxResults": "2500",
    })
    own_ids = {event.event_id for event in run.events}
    return {item["id"]: item["etag"] for item in items if item["id"] not in own_ids}


def prepare(api: CalendarApi, choice: str, now: datetime, lead_minutes: int = 10) -> ProofRun:
    if now.tzinfo is None or not 5 <= lead_minutes <= 60:
        raise ProofError("Use an aware clock and a reminder test 5–60 minutes ahead.")
    account, calendar = select_calendar(calendars(api), choice)
    zone = ZoneInfo(calendar["timeZone"])
    palette = api.call("GET", "/colors")["event"]
    if not isinstance(palette, dict) or not all(isinstance(key, str) and key.isdecimal() for key in palette):
        raise ProofError("Google returned an invalid event color palette.")
    colors = sorted((str(key) for key in palette), key=int)
    if len(colors) < 3:
        raise ProofError("Google did not return enough event colors for this experiment.")
    today = now.astimezone(zone).date()
    timed_start = (now.astimezone(UTC) + timedelta(minutes=lead_minutes)).replace(microsecond=0)
    run = ProofRun(
        run_id=uuid.uuid4().hex, account_id=account, calendar_id=calendar["id"],
        timezone=calendar["timeZone"], created_at=now.isoformat(), timed_start=timed_start.isoformat(),
        all_day_date=(today + timedelta(days=1)).isoformat(),
        time_min=datetime.combine(today, time(), zone).isoformat(),
        time_max=datetime.combine(today + timedelta(days=3), time(), zone).isoformat(),
        events=[ProofEvent(uuid.uuid4().hex, "all_day", colors[0], colors[2]),
                ProofEvent(uuid.uuid4().hex, "timed", colors[1], colors[1])],
        calendar_before=calendar_settings(calendar), unrelated_before={},
    )
    run.unrelated_before = unrelated_versions(api, run)
    return run


def event_body(run: ProofRun, event: ProofEvent, updated: bool) -> JsonObject:
    prefix = f"[Syllabus Calendar Test {run.run_id[:8]}]"
    course = "Course A" if event.kind == "all_day" else "Course B"
    body: JsonObject = {
        "id": event.event_id, "summary": f"{prefix} [{course}] {event.kind}" + (" — updated" if updated else ""),
        "description": "Controlled Sprint 1 test. Important: yes. Tags: proof. Done: no.",
        "visibility": "private", "transparency": "transparent",
        "colorId": event.final_color if updated else event.initial_color,
        "extendedProperties": {"private": {"app": APP_MARKER, "run": run.run_id}},
        "reminders": {"useDefault": False, "overrides": []},
    }
    if event.kind == "all_day":
        body["start"] = {"date": run.all_day_date}
        body["end"] = {"date": (date.fromisoformat(run.all_day_date) + timedelta(days=1)).isoformat()}
    else:
        start = datetime.fromisoformat(run.timed_start).astimezone(ZoneInfo(run.timezone))
        body["start"] = {"dateTime": start.isoformat(), "timeZone": run.timezone}
        end = (datetime.fromisoformat(run.timed_start).astimezone(UTC) + timedelta(minutes=15)).astimezone(ZoneInfo(run.timezone))
        body["end"] = {"dateTime": end.isoformat(), "timeZone": run.timezone}
        body["reminders"]["overrides"] = [{"method": "popup", "minutes": 1}]
    return body


def matches(actual: Any, expected: Any, key: str = "") -> bool:
    """Compare controlled fields, tolerating server-added fields and UTC spelling."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(matches(actual.get(k), v, k) for k, v in expected.items())
    if key == "dateTime" and isinstance(actual, str):
        return datetime.fromisoformat(actual) == datetime.fromisoformat(expected)
    # Google may omit the empty overrides list when reminders are disabled.
    if key == "overrides" and expected == [] and actual is None:
        return True
    return actual == expected


def require_owned(run: ProofRun, event: ProofEvent, remote: JsonObject) -> None:
    marker = remote.get("extendedProperties", {}).get("private", {})
    if (remote.get("id") != event.event_id or marker.get("app") != APP_MARKER
            or marker.get("run") != run.run_id or remote.get("attendees")):
        raise ProofError("Event ownership or attendee check failed. No update/delete is permitted for this event.")


def get_event(api: CalendarApi, run: ProofRun, event: ProofEvent) -> JsonObject | None:
    try:
        result = api.call("GET", event_path(run, event))
    except ApiError as error:
        if error.status in {404, 410}:
            return None
        raise
    return None if result.get("status") == "cancelled" else result


def check_account(api: CalendarApi, run: ProofRun) -> JsonObject:
    account, selected = select_calendar(calendars(api), run.calendar_id)
    if account != run.account_id:
        raise ProofError("The signed-in account differs from this saved run. Sign in to its original account.")
    return selected


def check_preservation(api: CalendarApi, run: ProofRun, checkpoint: Callable[[], None]) -> None:
    selected = check_account(api, run)
    run.checks["calendar_settings_preserved"] = calendar_settings(selected) == run.calendar_before
    run.checks["unrelated_versions_preserved"] = unrelated_versions(api, run) == run.unrelated_before
    checkpoint()
    if not run.checks["calendar_settings_preserved"] or not run.checks["unrelated_versions_preserved"]:
        raise ProofError("Calendar settings or unrelated event versions changed during the experiment. Review that change; preservation is not proven.")


def apply_run(
    api: CalendarApi, run: ProofRun, checkpoint: Callable[[], None], now: datetime,
    *, interrupt_after_first: bool = False, lose_insert_response: bool = False,
) -> None:
    check_account(api, run)
    checkpoint()  # Write-ahead record, including the chosen IDs, precedes every possible insert.
    for index, event in enumerate(run.events):
        if event.status == "deleted":
            raise ProofError("This run has been cleaned up; prepare a new run for another experiment.")
        initial, final = event_body(run, event, False), event_body(run, event, True)
        remote = get_event(api, run, event)
        if remote is None:
            if event.status != "planned":
                raise ProofError("A previously recorded event is missing; no replacement will be created.")
            if event.kind == "timed" and datetime.fromisoformat(run.timed_start) <= now + timedelta(minutes=2):
                raise ProofError("The test reminder is too close or past. Clean up this run and prepare a new one.")
            try:
                remote = api.call("POST", event_path(run), body=initial, params={"eventLabelVersion": "0"})
            except ApiError as error:
                if error.status != 409:
                    raise
                remote = get_event(api, run, event)
                if remote is None:
                    raise ProofError("Conflicting event ID was not readable. Resume this same run later.") from None
            if lose_insert_response:
                run.checks["lost_insert_response_injected"] = True
                checkpoint()  # The event deliberately remains pending; its remote ID is already saved.
                raise InterruptedProof("Simulated a lost insert response. Resume the same run; do not prepare another.")
        require_owned(run, event, remote)
        if event.status == "updated" and event.etag != remote.get("etag"):
            raise ProofError("A test event changed outside this plan. Review it before updating or cleaning up.")
        if matches(remote, final):
            event.status, event.etag = "updated", remote["etag"]
            checkpoint()
        else:
            if not matches(remote, initial) or (event.etag and event.etag != remote.get("etag")):
                raise ProofError("A test event changed outside this plan. Review it before updating or cleaning up.")
            event.status, event.etag = "created", remote["etag"]
            checkpoint()
            api.call("PATCH", event_path(run, event),
                     body={key: final[key] for key in ("summary", "description", "colorId")},
                     params={"eventLabelVersion": "0"}, etag=event.etag)
            remote = get_event(api, run, event)
            if remote is None:
                raise ProofError("Updated test event could not be read back. Resume this run.")
            require_owned(run, event, remote)
            if not matches(remote, final):
                raise ProofError("Google's stored event does not match the requested fields.")
            event.status, event.etag = "updated", remote["etag"]
            checkpoint()
        if interrupt_after_first and index == 0:
            run.checks["partial_batch_interruption_injected"] = True
            checkpoint()
            raise InterruptedProof("Stopped after the first completed event. Resume this saved run to finish the pending event.")
    run.checks["all_day_and_timed_roundtrip"] = True
    check_preservation(api, run, checkpoint)


def verify_run(api: CalendarApi, run: ProofRun, checkpoint: Callable[[], None]) -> None:
    check_account(api, run)
    for event in run.events:
        remote = get_event(api, run, event)
        if remote is None:
            raise ProofError("A test event is missing; live verification failed.")
        require_owned(run, event, remote)
        if (event.status != "updated" or event.etag != remote.get("etag")
                or not matches(remote, event_body(run, event, True))):
            raise ProofError("A test event does not match the completed run.")
    run.checks["repeat_read_verified"] = True
    check_preservation(api, run, checkpoint)


def cleanup_run(api: CalendarApi, run: ProofRun, checkpoint: Callable[[], None]) -> None:
    check_account(api, run)
    for event in run.events:
        remote = get_event(api, run, event)
        if remote is not None:
            require_owned(run, event, remote)
            if event.status == "deleted" or (event.etag and event.etag != remote.get("etag")):
                raise ProofError("A recorded event changed before cleanup. Review it; no deletion was made for it.")
            if not any(matches(remote, event_body(run, event, updated)) for updated in (False, True)):
                raise ProofError("A test event's fields changed. Cleanup will not discard those changes.")
            api.call("DELETE", event_path(run, event), etag=remote["etag"])
            if get_event(api, run, event) is not None:
                raise ProofError("Deletion was not confirmed. Resume cleanup for this saved run.")
        event.status, event.etag = "deleted", None
        checkpoint()
    run.checks["cleanup_verified"] = True
    check_preservation(api, run, checkpoint)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "apply", "verify", "cleanup", "observe"))
    parser.add_argument("--client", type=Path)
    parser.add_argument("--run")
    parser.add_argument("--calendar", default="primary")
    parser.add_argument("--lead-minutes", type=int, default=10)
    parser.add_argument("--yes", action="store_true", help="Confirm the saved target and controlled event writes/deletions.")
    parser.add_argument("--interrupt-after-first", action="store_true")
    parser.add_argument("--lose-insert-response", action="store_true")
    parser.add_argument("--colors-visible", action="store_true")
    parser.add_argument("--terminal-was-closed", action="store_true")
    parser.add_argument("--received-at", help="Tester-reported reminder receipt, ISO timestamp with offset.")
    parser.add_argument("--notification-client", help="Tester-reported notification app/device.")
    args = parser.parse_args()
    try:
        now = datetime.now(UTC)
        if args.action == "observe":
            run = read_run(run_path(args.run or ""))
            if not (args.colors_visible and args.terminal_was_closed and args.received_at and args.notification_client):
                raise ProofError("Record observations only after the tester reports visible colors and an actual reminder received with the process closed.")
            received = datetime.fromisoformat(args.received_at)
            if received.tzinfo is None or not datetime.fromisoformat(run.created_at) <= received <= now:
                raise ProofError("Provide the actual receipt time with a timezone offset; it cannot be in the future.")
            run.observations = {"colors_visible": True, "terminal_was_closed": True,
                                "received_at": received.isoformat(), "notification_client": args.notification_client,
                                "source": "tester report"}
            save_run(run_path(run.run_id), run)
            print("Tester observation recorded; this is separate from API verification.")
            return 0
        client = load_client(args.client or default_client_path())
        credentials = stored_credentials(client, native_keyring())
        with AuthorizedSession(credentials, refresh_timeout=30) as session:
            api = GoogleApi(session)
            if args.action == "prepare":
                run = prepare(api, args.calendar, now, args.lead_minutes)
                save_run(run_path(run.run_id), run)
                target = "primary" if run.account_id == run.calendar_id else "another writable calendar"
                account_name, _, domain = run.account_id.partition("@")
                print(f"Target: {target}; Google account: {account_name[:1]}***@{domain}; zone: {run.timezone}")
                print(f"Run: {run.run_id}; plan saved locally before any writes.")
                print(f"Two private, transparent test events without attendees; all-day date: {run.all_day_date}.")
                reminder = datetime.fromisoformat(run.timed_start) - timedelta(minutes=1)
                print(f"Reminder expected: {reminder.astimezone(ZoneInfo(run.timezone)).isoformat()}; keep Calendar notifications enabled.")
                print("Next: apply --run RUN_ID --yes. The --yes flag confirms this saved target and test plan.")
                return 0
            run = read_run(run_path(args.run or ""))

            def checkpoint() -> None:
                save_run(run_path(run.run_id), run)

            if args.action in {"apply", "cleanup"} and not args.yes:
                raise ProofError("Review the saved plan, then use --yes to confirm its target and controlled writes.")
            if args.action == "apply":
                apply_run(api, run, checkpoint, now, interrupt_after_first=args.interrupt_after_first,
                          lose_insert_response=args.lose_insert_response)
                print("PASS: both event types, updates, colors/reminder settings, and preservation checks. The proof process is exiting; notification receipt still needs a tester observation.")
            elif args.action == "verify":
                verify_run(api, run, checkpoint)
                print("PASS: saved event identities and expected fields verified; no event writes.")
            else:
                cleanup_run(api, run, checkpoint)
                print("PASS: tracked test events are gone; calendar settings and unrelated versions are preserved.")
        return 0
    except InterruptedProof as error:
        print(f"EXPECTED INTERRUPTION: {error}")
        return 3
    except ProofError as error:
        print(f"STOP: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError):
        print("STOP: A local file or API response could not be processed. Keep the saved plan for recovery; no automatic cleanup was attempted.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Stopped. Resume the saved run to reconcile any uncertain operation.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
