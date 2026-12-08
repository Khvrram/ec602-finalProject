# Sprint 3 review and acceptance

Scope: [#6](https://github.com/Khvrram/ec602-finalProject/issues/6) and
[#14](https://github.com/Khvrram/ec602-finalProject/issues/14). All executable
project code is Python. Google Calendar is the sole calendar integration.

## Design review

The existing SQLite coordinator owns write-ahead operations, canonical target
identity, revisions, retries and conflicts. A focused Google adapter owns HTTP,
pagination, event projection and ETag writes. The terminal owns prompts and
explicit approvals. OAuth moved into the installable package without changing
the existing native-keyring credential namespace; the proof CLI reuses it.
No credentials or remote source content are committed.

Provider response comparison normalizes equivalent timestamp/zone spellings and
empty reminder overrides. Conditional patches only touch controlled event fields;
all-day/timed transitions explicitly clear the old shape. Existing attendees,
recurrence, locked events or special types prevent mutation. Creation uses
private visibility, free availability, no attendees and event-level colors.
Known deletions get a fresh remote ID on explicit recreation; uncertain writes
retain their durable ID through retries.

Reminders are Google popup alarms, not terminal timers. All-day conversion
accounts for both course and calendar time zones. Weekly review accepts any
week, includes current overdue work and separate undated work, optionally hides
done items, and exposes pending/failed sync across targets. ICS is an explicit
snapshot fallback with stable UIDs, UTC instants and escaped/folded UTF-8 text.

## Automated and package checks

The shared command is `uv run --locked --no-sync python scripts/check.py`.
Final local result: **156 tests passed**, type checking passed, and both Git
whitespace checks passed after the second-review fixes.
It runs all pytest cases, project-wide `ty check` and Git whitespace checks.
The lockfile remains unchanged; `uv sync --locked` succeeds.

New coverage includes production-adapter pagination, account switching,
read-only targets, normalized lost-response reconciliation after restart,
conditional updates, all-day/timed transitions, color/reminder persistence,
protected events, deleted-ID reservation, response/error redaction, bounded
HTTP calls, native-token removal, Google link hosts, time-zone changes between
preview/retry, and one invalid target reminder without blocking other work.
Reminder/weekly/export examples cover date boundaries, UTC membership, overdue
at the due instant, done/off/restoration, separate undated work, failed removals,
stable ICS UIDs/sequences, absolute alarms, escaping, Unicode folding and CRLF.
Terminal tests exercise saved login, reconnect, disconnect, confirmation,
weekly editing and file-overwrite cancellation.

`uv build --wheel --out-dir tmp/sprint3-dist` passed. An isolated `uv run
--no-project --with <wheel> syllabus-calendar --help` from outside the repository
loaded the installed CLI and packaged Google/OAuth modules. This is a packaging
smoke test, not evidence of native macOS notification delivery.

## Live production trial, December 8, 2026

Used the already-authorized Windows Desktop client and the user's writable
primary Google calendar. The production app/provider, not the Sprint 1 proof
writer, sent two synthetic items from an isolated SQLite workspace. Local
transcripts, the source database and a receipt remain outside Git under the
chat's artifact folder (`tmp/sprint3-live`). Each write used the real terminal
preview and confirmation. No real coursework was imported into this trial.

Observed before the notification test:

- Create an all-day item and a timed point deadline in two courses; repeat Sync
  proposes no additional writes. Restart and read-back match the saved payloads.
- Change a reminder from five to three minutes, mark done and verify no override,
  then restore not-done with a one-minute reminder. Saved preference and event
  identity remain correct.
- Change all-day to timed and back; verify exclusive next-day end and no mixed
  date/dateTime fields. Change the first course to Blueberry; the other stays Basil.
- Google Calendar's visible event controls show Blueberry/Basil, importance and
  the timed event at 05:56–06:11 Eastern. Its details show tags, Not done,
  private/free settings and a one-minute notification.
- Both per-event Sync results display usable Google links. A repeated Sync is
  empty. Selected-week review and ICS export were used through the actual menus.
- Calendar-wide settings and unrelated event ID/version snapshots in the
  experiment window remain unchanged.

**Reminder delivery observed at 05:55 Eastern.** The active browser JavaScript
alert named `[S3TEST-B] [Important] Syllabus Calendar Sprint 3 reminder test`
and its 05:56 start. After dismissing the alert, Calendar displayed the matching
event-specific reminder banner with snooze/close controls. The scheduled alarm
was 05:55, one minute before the event. Observation was made during that minute;
an exact arrival second was not instrumented. The preparation and read-back
Python processes had exited, with no app timer or background worker running.
Calendar remained open in the signed-in in-app browser using Alerts mode.

The banner was dismissed. Production Sync then deleted only the two recorded
app-owned events. Read-back confirmed both absent, and repeated cleanup produced
no additional writes. Calendar-wide settings and unrelated event ID/version
snapshots remained unchanged. This is a new production trial, separate from the
Sprint 1 proof and its originally missed notification.

## Separate second review

After the first passing suite and live event round-trips, Codex separately read
the complete changed code, new modules, tests and documentation, including
credentials, state transitions, persistence and cleanup boundaries. This is a
second agent review pass, not a claim of independent human review.

Findings resolved before commit:

1. Google's live `htmlLink` used `www.google.com/calendar/event`, while the first
   allowlist accepted only `calendar.google.com`. Accept both exact HTTPS event
   destinations; add tests for both and reject lookalike/userinfo links. Repeat
   production updates verified links in terminal output.
2. Equivalent IANA aliases and UTC spellings could cause a false response
   conflict. Compare explicit single-event instants while retaining the original
   reviewed payload for subsequent change planning.
3. A calendar time-zone change could invalidate an all-day reminder after
   preview or during an unperformed pending write. Invalidate the stale preview;
   require conflict review before sending a pending all-day payload in a changed
   zone. Tests exercise both boundaries.
4. One out-of-range cross-zone reminder could block an entire preview. Report
   the affected item separately and allow other approved operations to proceed.
5. Weekly labels could appear in a different zone than the week membership.
   Show each timed item's course zone and explain the selected display-zone rule.
6. Deleted Google IDs can remain reserved. Recreation uses a fresh persisted ID;
   lost-response retries still reconcile their original identity. A realistic
   server fake rejects reuse of deleted IDs and proves the distinction.

No calendar-wide writes, background sync, unrelated deletion, credential output,
or unreviewed coursework writes were introduced. Documentation examples and links
were checked; prose-only changes do not need artificial tests.

## Remaining project gates

Sprint 4 still owns the complete acceptance/platform matrix, Intel Mac dependency
compatibility, native macOS login/notification use, and outside-student feedback.
Browser Alerts require Calendar to remain open; native/mobile notification behavior
depends on that client's and OS's settings. ICS importer alarm/color/update
support is not guaranteed. Sprint 5 owns final report/demo/delivery. Sprint 3
does not close the final-project tracker.
