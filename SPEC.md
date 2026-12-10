# Application contract

Required behavior for the Python terminal app. Current progress is on the
[GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11);
[extraction limits that were deliberately left](https://github.com/Khvrram/ec602-finalProject/issues/168)
are disclosed acceptance work.

## Scope and workflow

Support Windows 11 x64 and macOS 15+ on Apple Silicon/Intel. All project-authored
executable code is Python. Google Calendar is the only service; ICS is a secondary export.

The student creates a course, imports PDF/text or adds work manually, reviews
proposals, organizes and confirms items, then explicitly approves Sync. A course
requires no syllabus. Setup installs an isolated environment and guides Google/course
configuration; skipping Google keeps local work available. Back/cancel preserves
saved work without approving edits or writes. Errors must be actionable.

Real terminals open a keyboard/mouse interface with searchable choices, file browsing,
multiline paste and visible course/calendar status. Direct exam/special-date entry and
editing share one form. Suggested review is highlighted first; Custom / fix is second.
After the student chooses an action, its confirmation highlights that action (Enter performs it),
and every decline, Esc or success prints what did or did not change; only questions whose safe
answer is no (deleting a course, duplicates, Sync previews that delete, a second class on the same day or overlapping one, sending cleared items again, unrecorded events in Clear, an empty export file, replacing an existing export file, Clear itself) default to no. Sync approval uses a
scrollable full-height preview with the target and totals pinned.
Use numbered prompts with `--plain` or when input/output is piped; there, input that ends at the main menu exits 0,
input that ends mid-action exits 1 and Ctrl+C exits 130, each after saying what happened. Slow operations
keep the interface responsive; quitting waits for an active operation to finish. Practice mode (`--simulate`)
without `--data-dir` uses a `practice` folder inside the data folder and says where; it never opens the real workspace.
Start and End times are validated where they are entered (end after start, no daylight-saving gap or fold).

## Sources and uncertainty

- Read PDF text first; use local OCR on pages without readable text or whose text
  layer is a scan with little real text. The OCR engine loads only when a page needs
  it. Preserve source hash/version/page, OCR status, low-confidence OCR text, context
  and inference warnings. Damaged, encrypted, empty, non-UTF-8 and binary files give
  one actionable error; an unreadable page is skipped with a named note while other
  pages import.
  Reading reports each scanned page as it starts and can be cancelled between pages (Esc in the
  interface, Ctrl+C in plain mode); a cancelled import saves nothing. The import summary gives pages
  read (and by OCR), suggestions with and without a date, skipped lines and a note for text that does not
  look like English. Review shows one sentence of evidence per proposal; hashes and the full source text
  are details.
- Support UTF-8 text/Markdown and pasted announcements. A website PDF contains
  captured pages only; its links do not supply content or authorize network access.
- Never drop a stated deadline silently: a due cue with a date but no recognised work word becomes a proposal
  titled from the text before the cue with a warning; an offset from a stated date ("one week after Oct 5")
  is computed with a "Computed from ..." warning; a timed and an untimed mention of the same work and day are
  one proposal (the timed one, both pieces of evidence).
- Recognize English coursework and month-name, ISO and slash dates and
  two-digit years within one year of the course year. Keep ambiguous,
  invalid, ranged, relative or uncertain OCR dates unresolved. A slash date such as
  `10/7` is ambiguous unless a weekday, a date row above or the document settles it:
  when the source holds an unambiguous slash date (`9/25`) and none of the other order,
  ambiguous ones are read in that order, stay `needs_review` and warn "Month/day order
  inferred from 9/25 on page N"; evidence of both orders, or none, changes nothing. A course year may be
  proposed with visible provenance, never silently accepted. A number before a month
  name is the item number ("Quiz 1 Oct 5" is Quiz 1 on Oct 5). One line may yield
  several items; each takes its own clause's date and time. A zone after a time (`PT`,
  `CET`, `JST`, `Z`, `UTC+02:00`, an IANA name) converts to the course zone with a note;
  an ambiguous abbreviation (`IST`, `BST`) or unknown name keeps the time as written and
  warns, and a zone on a class meeting line warns unless it is the course zone. Invalid
  times keep the date. Illustration prose (`Example:`, `e.g.`, `for instance`, `such as`)
  makes no draft, and the import summary counts it as skipped. A date-first table row
  keeps its date across a Topic column; several dates in one row stay Needs date.
- Preserve useful undated work. A homework count is a group, not invented tasks;
  presentations and reports may remain separate undated items.
- Exclude print metadata, navigation, references, holidays and office hours from
  deadlines. Distinguish unreadable input from a readable source with no recognized
  work; offer manual entry, pasted updates or later import.
- Source prose is data, never instructions to execute commands or change accounts.

## Class meetings

Prefer dated rows in an explicit class schedule. Weekly-pattern days that have no row between two rows at most
21 days apart (and are not listed as no-class) are added as `Class (Day)` with a visible check, one session per
day; a year-less row date follows the course term (January-May in a Fall term is next year). Otherwise propose labeled weekly
class/lecture times; exam-only schedules do not suppress that fallback. Recognize
English weekdays and common codes such as `T R`, `TR`, `T TR`, `TuTh` and `MWF`;
`R` means Thursday. Exclude office/student/TA hours and appointments by context.
Missing or unclear times require correction, never all-day classes. Weekday ranges
(`Mon-Fri`, `weekdays`), Lecture/Lab/Discussion/Recitation/Seminar sections and
several day/time blocks each become their own proposed pattern; alternating-week
wording is flagged. Dated schedule rows may use slash dates (month/day order settled
by the schedule, a weekday or the class days), wrapped titles and notes columns;
date ranges, week-of rows and ambiguous dates stay unresolved with a warning. On OCR
pages, session titles drop low-confidence boxes, URL fragments, torn brackets and numbered
work phrases ("Essay 3"); a title that is mostly noise becomes `Class (Tue)` and the raw
row stays in the evidence. Deadline or registrar lists, holidays and exams are not class sessions. Dates from
uncertain OCR are not accepted unless the weekday agrees.

Require inclusive semester dates (within the length limit in the [manual](USER_MANUAL.md#review-class-meetings),
suggested from dated rows), reviewed weekdays
(weekly schedules only) and times, and explicit holiday/cancellation exclusions; the reminder is asked last.
Dated rows outside the range or excluded are counted, and a class time that does not exist on one date
(daylight-saving gap) names that date and offers to skip it without losing the other answers. Show every proposed date/time and shared
course/zone/color/reminder settings; offer full source details. Save the confirmed
batch atomically. Dated rows retain explicit times. Classes use ordinary work-item
sync and export rules but never become overdue deadlines.

Identical imports must not duplicate sessions. Existing classes with overlapping times
on the same date, including removed ones, remain for explicit review; a different,
non-overlapping time is proposed. Restoring a class onto a date that has one needs confirmation. New sources do not overwrite edits or
remove earlier sessions. Reimporting a pre-feature source can backfill meeting proposals.
Previously reviewed/discarded schedules can be reviewed again without duplicate
sessions. Classes belonging only to a removed import do not block a replacement.

## Local state and review

Use validated, typed records and transactional SQLite persistence. Stored text is normalised,
one unreadable record is quarantined and reported, and an older database is copied
to a `work.sqlite3.v<N>.bak` file (N is its schema version) before it is migrated. The upgrade can change how synced
events are described, so the next Sync may list one-time updates for events already in Google. Keep stable
course/item IDs, source provenance, revisions, organization and sync mappings
across restarts. Course colors persist independently of importance; Google's
11-color palette may repeat and must have text labels.

| Action/state | Required behavior |
| --- | --- |
| Import or undated manual entry | Draft; no calendar write |
| Save and confirm in a dated form | Validate and confirm locally in one action; no calendar write |
| Keep/correct/merge proposal | Explicit decision; retain source evidence and identity |
| Confirm | Require a date and valid representation; accept year, zone and reminder |
| Edit item | New revision; the item returns to review |
| Edit course | No-op when unchanged; only work whose time zone, display length or reminder changed returns to review (bulk re-confirm available); names and colors update at the next Sync |
| Needs date | No automatic date, overdue status, reminder or send |
| Remove | Retain local history/mappings for separately approved deletion |
| Remove syllabus | Preview and confirm dismissal of its suggestions and derived work; preserve shared work as drafts and unrelated courses |
| Remove everything from a course | Preview exact counts by kind (syllabi, class sessions, exams, deadlines, other, suggestions, open schedules) and how many are on the selected calendar; one transaction removes every active syllabus (each recorded so Restore a removed syllabus works), every live item including manual and shared ones, dismisses suggestions and closes class schedules; the course stays; stale previews are rejected; default keeps everything; a follow-up offers Sync, whose own approval still defaults to not sending deletions |
| Restore syllabus | Preview and confirm; returns its dismissed suggestions, schedule and removed work as drafts; keeps work removed on purpose |
| Delete course | Preview; defaults to Keep course. Hides the course and removes its work locally, recording exactly what it removed and keeping mappings for separately approved Sync deletion |
| Restore deleted course | Preview and confirm; un-deletes the course and returns only the work, suggestions and schedules that deletion changed (drafts); earlier removals stay removed |
| Done / not done | Preserve the task and its review state (never confirms a draft); update the alarm plan after Sync |

Date states are `needs_date`, `needs_review`, `resolved`; review states are `draft`,
`confirmed`, `removed`. Only confirmed/resolved work creates or updates events.
Completion is separate from calendar RSVP status. Stale edits must fail without
partial saves.

Removed work is hidden from active lists and has an explicit restore path.
Removing an import keeps its source history and suppresses identical reimports;
existing Google events require separately approved Sync deletion.

Content hashes detect repeat imports. Changed files produce reviewable proposals;
filenames and titles are not identities. Suggested matches require approval. Preserve
manual corrections unless a replacement is accepted; absence in a later source is
not deletion. These rules also apply when an undated manual item receives a later date.
An accepted suggested merge stays a draft and retains saved dates unless previously
unknown. Ambiguous matches require a manual choice; they cannot be merged by default.

## Calendar sync and clearing

Use the app's own Desktop OAuth authorization, with refresh tokens in the operating system's
credential store ([details](docs/google-calendar.md#where-your-login-is-stored)). Support the primary or another writable calendar.
Show the account and canonical calendar ID before approving changes across courses.
Changing targets preserves earlier mappings/events; disconnect removes local
credentials without deleting events. Expired access and read-only targets must be recoverable.
Event titles identify course, importance and completion; descriptions contain tags
and limited source evidence, never entire syllabi.

Persist each intended operation before its remote write. Retries reconcile the saved
remote ID and representation after partial failures or lost replies. Do not repeat
successful creates. Read/compare remote versions before updates/deletions; external
changes require explicit conflict review. Deliberate recreation after deletion uses
a fresh remote ID; uncertain retries reuse their saved ID. Background/two-way sync
is outside scope, but every Sync starts with an explicit check: one list request
compares sent events with Google, and missing or edited events become conflicts to
review (recreation uses a fresh ID). HTTP 404 is never treated as deletion; only 410 or
a cancelled event is absence. Results report created/updated/deleted, or
cancelled/reconciled when nothing new was sent. Throttling is retried with backoff and
stops a batch after three consecutive throttled operations. If another window holds the database mid-Sync,
the run stops, reports how many changes were already sent, and a later Sync finishes it. Events carry a workspace
ID; they are Private, class sessions and exams Busy, deadlines Free, and the preview says so.

Clear-through lists app-owned events starting on or before an inclusive date in the
selected calendar's zone. Require the exact typed target/date confirmation. Preserve
unrelated and future events; recheck ownership, protection and ETags before deletion,
then verify absence. Journal progress for restart/resume/cancel; settle an unfinished
clear before Sync on that target. Keep local work and suppress recreation of unchanged
cleared revisions, but Sync names them ("N confirmed items were cleared") and offers
"Send cleared items again", which re-arms them for the normal preview and approval. No whole-calendar
clear API or unattended bypass is allowed: no option skips the typed phrase, which may be
piped. Only events this workspace mapped are selected; copies and unrecorded events are
listed separately and need explicit selection. Network I/O never runs inside a database
write transaction. Disconnect deletes the saved login by its recorded account name and
reports what it found.

A rotating `app.log` in the data folder records error class, HTTP status and Google
error code only; never tokens, bodies or event text.

## Time, reminders and planning

Timed events use the confirmed IANA zone. Reject daylight-saving gaps/folds and
unclear overnight ranges. An all-day event has an exclusive next-day end. A single-time
deadline has a disclosed display duration (default 15 minutes, never past local midnight), not an
invented deadline. Course zones saved by older builds in a non-canonical spelling (`US/Eastern`, `EST`)
are upgraded to the canonical IANA name (with a backup); a fixed-offset one keeps its offset and warns.

Default alarms differ for timed work, all-day work and classes; the [manual's reminder table](USER_MANUAL.md#reminders)
states each default and the allowed override range once. Allow off and per-item overrides within Google's
limits. Preserve
all-day reminder instants across target zones; reject unrepresentable offsets. Done
suppresses managed alarms on the next approved Sync. Google must deliver notifications
with Python closed; saved settings alone do not prove delivery.

Weekly review spans Monday 00:00 to the next Monday in the selected display zone.
Group by course; show importance, completion and sync errors, including events
whose work is no longer approved. Overdue means unfinished confirmed assignments,
group work and exams strictly after their end (after the local date for all-day
items); classes and special dates are never overdue. Keep Needs review (dated
drafts) and Needs dates separate and allow edits from the view. ICS exports confirmed dated work
with stable UIDs, course time zones, opaque timed events and relative alarms, for all
courses or one chosen course; it does not establish Google mappings or guarantee importer behavior.

## Acceptance

Follow [review/CI gates](CONTRIBUTING.md). Tests cover extraction, storage, time zones,
review, provider failures, installation and OCR. CI targets Windows Python 3.13/3.14
and macOS 15 ARM/Intel Python 3.13. Real Mac authorization/Keychain/reminders and
outside-student feedback remain in #7/#8; preparation and simulation cannot close them.
Report, recording and submission remain in #9/#10. Recheck the board for current status.

## Reference: implementation boundaries

| Module | Responsibility |
| --- | --- |
| `sources`, `extraction`, `dates`, `meetings` | Local reading/OCR and pure proposals; no provider writes |
| `domain` | Validated records, eligibility, time and event representation |
| `application`, `meeting_review` | Local workflows and reviewed class expansion |
| `store` | SQLite transactions, schema migration and optimistic revisions |
| `sync`, `calendar_clear` | Previews, durable operations and recovery |
| `google`, `google_auth` | Authorization and provider effects |
| `terminal`, `tui`, `tui_widgets`, `ics` | Shared workflows, terminal presentation and snapshot export |

Prefer small functions/composition and injected providers/clocks. Credentials and
original course PDFs stay outside Git; the app runs independently of this chat and
needs no LLM. [Reference labels](tests/fixtures/README.md), [installation](docs/installation.md)
and [Google API notes](docs/google-calendar.md#api-references) hold supporting details.
