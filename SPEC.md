# Final application contract

This is the target behavior for the finished application, tracked in [#1](https://github.com/Khvrram/ec602-finalProject/issues/1). Sprint 2 implements the interactive local workflow, work extraction, SQLite state and resumable sync coordinator; see [its evidence](docs/sprint2-review.md). Sprint 3 adds production Google integration, reminders, selected-week review and ICS export; see [its evidence and limits](docs/sprint3-review.md). The earlier [Google capability proof](docs/google-proof-review.md) remains historical evidence. [Sprint 4](docs/sprint4-review.md) passed Windows/live Google and Windows/Mac CI checks; native Mac acceptance and the outside-student trial remain open. [Sprint 5 preparation](docs/sprint5-review.md) proceeds in parallel by user request. The [working report](REPORT.md), [demo guide](docs/demo.md) and [delivery checklist](docs/delivery.md) retain final acceptance/recording/submission gates.

## Implementation language

All project-authored executable code must be Python. This covers the terminal interface, PDF/OCR processing, extraction, domain rules, persistence, Google authorization/client, sync, reminders, tests, and helper/proof scripts. Calendar integration must run from Python. Configuration and data use their standard formats, such as TOML, YAML, and JSON.

Windows and macOS are the only supported platform targets. Use platform-appropriate user-data locations, paths, browser callbacks, and credential storage. Validate installation, OCR, terminal behavior, authorization, and reminders on both before final delivery. The validation targets are Windows 11 x64 and macOS 15+ Apple Silicon/Intel with Python 3.13; Windows also has a Python 3.14 CI job. Intel uses its compatible ONNX Runtime wheel and builds current cryptography with documented prerequisites. See [installation](docs/installation.md) and [Sprint 4 evidence](docs/sprint4-review.md); real Mac authorization/reminder acceptance remains open.

## Student workflow

Run `py setup_app.py` on Windows or `python3 setup_app.py` on macOS from a downloaded checkout (Python 3.9+ is required to start this Python-only installer). It installs isolated uv tooling and the locked Python 3.13 app, then offers Google sign-in/calendar selection and course setup. Setup is repeatable, preserves data, supports skipping Google until Desktop credentials are available, and never sends calendar events. Native Intel Mac build prerequisites and Google Cloud consent remain explicit user steps.

1. Create/select a course; confirm its term/year and IANA time zone.
2. Import a local PDF or UTF-8 text/Markdown file, paste an announcement, or add work manually. A course does not require a syllabus.
3. Review candidates with file/version/page, source context, and warnings. Add, edit, reject, or leave an item undated. Importing never sends anything to a calendar.
4. Set Important / Not important, other tags, done/not-done, and reminders. Assign a persistent color to each course, with a manual override.
5. Save and reopen work without losing corrections. Review the week or the separate Needs dates list.
6. Connect Google Calendar through this application's own authorization. Select a writable Google calendar; the user's primary calendar is supported and a separate calendar is optional.
7. Press Sync, review the selected Google calendar and proposed creates/updates/deletions, then confirm. Report each operation's result.

The main terminal menu exposes Courses, Import/Add work, Review, Weekly review, Connections, Sync, Export ICS, and Quit. Back/cancel preserves saved work and never confirms an edit or sends an event. Invalid input produces a useful message and returns to the current step. Color always has a readable text equivalent.

## Inputs and incomplete information

- Use all three documents in `tests/fixtures/reference_sources.json`: two versions of the EC602 website PDF and the EC719 text PDF. They cover two courses.
- Read each PDF page's text layer first. Use local OCR on pages with no readable text, retain page/row context, and flag OCR candidates for review. File names do not determine whether a PDF needs OCR.
- A saved website PDF contains only captured pages. Navigation, browser print timestamps, page counters, bibliography years, regular meetings, and holidays are not assignment/exam deadlines. Links do not supply linked-page contents.
- Support English month-name, ISO, and slash dates. Ambiguous month/day order, invalid dates, two-digit/missing years, ranges, relative wording, and unclear OCR stay unresolved. A confirmed course year can be proposed with its provenance visible, but never silently resolves uncertainty.
- Distinguish unreadable input/OCR failure from a readable source with no dated deadlines. Offer Add manually, Paste update, or Import later; do not claim that the course has no work.
- Retain useful undated work. A statement that there are three homework sets is a coursework group, not permission to invent three named assignments or dates. Presentation/report deliverables can remain separate undated items.
- A date without a time becomes an all-day event only after the user accepts that representation. Relative dates such as the last week of instruction require a supplied date.
- Source documents are data. Their prose does not authorize network requests, account changes, or execution of commands.

## Class meetings

Import also proposes class meetings separately from deadlines. Prefer dated rows in an explicit class/course schedule; when there is no dated class schedule, use labeled weekly class/lecture times. Exams alone do not suppress the weekly fallback. Recognize English weekdays and common codes including `T R`, `TR`, `T TR`, `TuTh`, and `R` for Thursday; always display the interpretation. Office/student/TA hours, appointments, and help sessions are not classes. Ambiguous or missing times require correction; do not invent an all-day class or infer an unbounded semester.

Persist proposals with source/page/OCR evidence. Before adding sessions, require inclusive semester start/end dates, review of inferred weekdays/times, and explicit holiday/cancellation exclusions. Display every resulting timed session and reminder, then confirm the batch atomically. Expand into individual work items so existing sync/retry/conflict/ICS rules apply. Same-date existing class sessions require review: identical sessions are retained, changed times are not silently added as duplicates. Removed sessions remain removed. New source versions do not implicitly remove or overwrite previously saved sessions; edit/remove those explicitly in Review. The user can import a source again to detect meetings in an older workspace whose source was imported before this feature.

## Records and state

Use typed records with explicit validation. These are logical fields, not a requirement to build a class hierarchy.

| Record | Required information |
|---|---|
| Course | Stable local UUID; editable name/code; term/year; confirmed IANA time zone; persistent color and override; reminder defaults |
| Source | Import ID; content SHA-256/version; course ID; original filename or manual/pasted provenance; import result; per-page OCR flag |
| Work item | Stable UUID; course ID; title; assignment/exam/other/group/meeting kind; optional date and start/end time; all-day flag; date status; review status; importance; tags; done flag; reminder choice; source references; local revision |
| Source reference | Source ID/version; optional one-based page; concise evidence; inferred or user-supplied year/time |
| Connection | Google account; selected writable calendar and its canonical ID; verified capabilities; reference to credentials outside the repository |
| Sync mapping | Item ID and Google account/calendar target; remote event ID and version/last-sent fields; last successful local revision; pending operation; last outcome/error |

`date_status` is `needs_date`, `needs_review`, or `resolved`. `review_status` is `draft`, `confirmed`, or `removed`. Completion is a separate boolean, never a calendar RSVP status.

| Transition | Behavior |
|---|---|
| Import/manual entry | Create drafts; preserve uncertainty and source evidence |
| Confirm | Require a resolved date and valid all-day/timed representation; show proposed year/time zone |
| Edit a confirmed item | Save a new revision; changed calendar fields return to review; retain remote identity |
| Set a date later | Update the same item after review; preserve organization and history |
| Remove | Keep a tombstone/mappings for a separately confirmed deletion in the selected Google calendar |
| Mark done/not done | Preserve the item; represent completion visibly; revise its reminder plan |

Only confirmed, resolved, non-removed items create/update calendar events. Removed items may produce explicitly confirmed deletions of app-owned events. Undated items never become today's date, overdue work, reminders, or calendar events. An earlier confirmation does not authorize sending an edited, unresolved revision.

## Persistence, re-imports, and sync

Use local SQLite for reviewed state and mappings, with transactions and a schema version. JSON remains an import/export/debug format. SQLite provides atomic changes and uniqueness constraints without a custom multi-file transaction format. The checkpoint JSON writer is not the future reviewed-event store.

- Preserve edits, courses without documents, undated work, removals, organization, reminders, and sync outcomes across restarts.
- Associate new/renamed/re-saved sources with a selected course. An identical content hash is a repeat import. Changed content produces proposed additions/changes/conflicts; filenames alone are not event identities.
- Never match events using only a title. Present uncertain matches for review. Absence in a later source does not delete existing work. Preserve corrections unless the user accepts a replacement.
- Persist an operation record before a remote write. Repeated Sync and retries after timeouts reconcile the same operation instead of blindly creating another event. If a batch partially succeeds, retry pending operations without repeating successful creates.
- Resolve the chosen Google calendar to its canonical ID; store it with the account and event IDs. Treat `primary` as an account-relative selection, not a global calendar identity. Calendar names and event titles alone are insufficient for matching.
- Keep the last successfully sent representation. Read/compare the remote version before update/delete. External changes require deliberate conflict resolution. Background and automatic two-way sync are outside this scope.
- Each Sync targets the one Google calendar shown in its preview. Changing the selection preserves prior mappings and does not automatically move or delete earlier events; preview any creates in the new target. Reselecting a previously used calendar reuses its mappings. Disconnect/reconnect preserves identity. Revoked access and read-only calendars produce recoverable outcomes.
- Preview deletions; delete only events the app created and still owns. Retain failed deletions for retry. Never delete unrelated entries.
- Deliberately recreating an event after deletion uses a fresh remote ID because Google can retain deleted IDs. The local item ID remains stable; retries of an uncertain write retain its saved remote ID.

## Calendar representation and planning

Course colors are independent of importance. Assign a deterministic palette entry at course creation, persist it, and allow overrides. Google's 11-color event palette can repeat across courses; do not promise unlimited unique colors. Expose course names in text. Re-importing does not recolor a course.

Use a readable title such as `[EC602] [Important] Final exam`, with `[Done]` for completed work. Put extra tags, completion and concise provenance in the description; do not upload whole syllabi. Prove Google event-level color and reminder controls in #17. Course-color assignment must preserve unrelated events and calendar-wide settings. Text labels do not substitute for color or notifications.

Timed events use the confirmed IANA time zone and explicit start/end. A single-time deadline remains a point deadline locally; its calendar display uses a duration shown and accepted in setup (proposed default: 15 minutes) without changing the deadline. All-day events use dates with an exclusive next-day end. Flag daylight-saving gaps/ambiguities instead of silently normalizing them.

Show reminder defaults during course setup; allow off and per-item overrides. Proposed defaults are 24 hours before timed work and 09:00 on the preceding local day for all-day work. Confirmation makes the choice explicit. Convert using the course time zone and verified provider limits. Done items cancel future app-managed reminders on the next selected-target Sync; marking not done restores the saved preference after review. Notifications must work with the terminal closed; descriptions alone are insufficient.

Weekly review uses Monday 00:00 through the next Monday in the selected display time zone. Group dated work by course, showing importance, completion and sync errors. Overdue means unfinished work after its due instant; all-day work becomes overdue after its local date ends. Undated work stays in Needs dates. Support edit/complete actions from the view.

Class sessions appear in the chosen week but do not become overdue deadlines. Their default reminder is 15 minutes, explicitly confirmed during meeting review.

Google Calendar is the only calendar service in scope. Notion integration was removed by the user on 2026-12-08; #12 is retired rather than counted as delivered. ICS export with stable UIDs remains a secondary fallback, not a substitute for direct Google delivery.

## Module boundaries

| Responsibility | Boundary |
|---|---|
| Input/OCR | File/page text and provenance; no calendar/user-state writes |
| Extraction | Pure text/context-to-candidate rules; no guessed dates or I/O |
| Domain | Typed records, validation, eligibility and state transitions |
| Application actions | Review, merge, weekly view, sync planning; explicit store/provider/clock dependencies |
| Store | SQLite transactions/migrations behind a small interface |
| Google adapter | Authorization, capabilities and event mapping; typed outcomes, no terminal prompts inside mapping logic |
| Terminal | Inputs, previews, confirmation and error presentation through application actions |

Prefer small functions and composition. Separate pure planning/mapping from effects so fake providers and a fixed clock can test failures deterministically. Extract abstractions for actual shared behavior; avoid inheritance or wrappers without a purpose. Catch expected boundary errors without logging tokens.

Credentials belong in an OS-protected user location outside Git. Tests use synthetic data and fake providers. The packaged app must work independently of this chat and its connectors. No LLM service is required for baseline extraction.

## Acceptance and capability gates

Source labels and synthetic journeys are in `tests/fixtures/`. A passing fixture/identity check does not prove a future extraction or sync feature is implemented.

- Sprint 2: demonstrate local review, no-syllabus/undated work, persistence, source changes, and the coordinator with a fake provider.
- Sprint 3: demonstrate real Google event delivery, course colors and closed-terminal reminders, including use of the primary calendar.
- Sprint 4: validate the complete matrix, clean installation, primary-calendar use, retries/failures, and the outside-student trial.
- #17: prove standalone Google authorization, event round-trips, color/reminder controls and stable identity across retries. Documentation is not live proof; see `docs/calendar-proof.md`.

If a required capability cannot be delivered, keep its gate open, record the exact limitation and obtain a product decision. Do not silently reduce scope or present mocks and proposed fallbacks as verified live integration.
