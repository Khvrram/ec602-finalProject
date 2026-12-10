# Syllabus to Calendar

**Khurram Valiyev · EC602 · December 10, 2026**

**Working report. Video: pending recording and access check.** Native Mac and
outside-student acceptance remain open; see the [delivery checklist](docs/delivery.md).

## Problem and delivered behavior

Coursework arrives through syllabi, saved websites and later announcements; some
courses provide no advance schedule. This Python terminal app turns those sources
into reviewed deadlines and Google Calendar events. It targets Windows 11 x64 and
macOS 15+ on Apple Silicon/Intel, using Python 3.13. Google is the only integration.

One setup command installs an isolated environment and guides course/Google setup.
Students confirm a course year and time zone, then import PDF or UTF-8 text, paste
announcements, or add work manually. Pages without readable text use local OCR.
Proposals retain source/version/page evidence. Students correct, keep, discard or
merge them. Undated work stays in Needs dates and can receive a date later without
losing its identity. Importing alone never sends an event.

Class sessions have a separate review flow. Dated class schedules take priority;
labeled weekly times provide a fallback. Students confirm semester bounds, weekday
codes, times and cancellations, inspect every generated session, then save the batch.
Office hours are excluded by context. New sources do not overwrite saved sessions.

Work supports importance, tags, completion and reminders. Courses receive persistent
colors with manual overrides; Google's palette can repeat. SQLite preserves work
and sync history. Weekly review separates deadlines, undated work and sync failures;
past classes are not overdue tasks. A typed date-cutoff command clears app-created
events, verifies deletion and keeps local work. ICS provides a secondary snapshot export.

Desktop OAuth stores refresh tokens in Windows Credential Manager or macOS Keychain.
Students select a writable calendar, confirm dated work and approve a Sync preview.
Edits require renewed confirmation. Default reminders are 24 hours before timed work,
09:00 on the day before all-day work, and 15 minutes before class. Done removes alarms
on the next approved Sync. Google handles delivery after Python exits, subject to
Calendar client settings.

## Two design decisions

**1. Local extraction with explicit review.** A general date finder can mistake
holidays, office hours and print timestamps for coursework. An LLM might recognize
more wording, but adds a service dependency and uncertain inferences. English rules
instead create typed proposals with visible evidence. Recognized ambiguous or
missing dates stay unresolved; class generation requires reviewed bounds. The cost
is lower recall and incomplete language support. The stress test found omissions
and misleading proposals, so review gates are necessary but do not establish
extraction accuracy. Manual correction and later input remain part of the workflow.

**2. SQLite transactions and durable sync identities.** JSON files are simple but
make atomic changes across sources, tasks and pending writes harder. Blind creates
or title matching risk duplicates after a timeout or rename. SQLite transactions
preserve IDs, revisions and account/calendar mappings. Before a remote write, the
app saves the operation and event ID; retries read that identity to reconcile lost
replies. ETags detect remote edits before overwrite. The cost is explicit recovery
state and conflict handling. Target changes preserve earlier events, and background
two-way sync is outside scope. Injected providers and clocks make these failures
reproducible without touching real calendars.

## Validation and limits

Independently reviewed [source labels](tests/fixtures/README.md) cover two courses
across three local PDFs. OCR website snapshots retain two exams through reviewed
merging; the text syllabus retains undated homework, presentation and report work.
Original files stay outside Git. Synthetic tests cover dates, source changes,
restarts, DST, review cancellation, lost replies, partial batches and remote conflicts.

The [PDF stress test](https://github.com/Khvrram/ec602-finalProject/issues/39) used
222 specimens and six invalid-file companions. One class-weekday omission was
reproduced and fixed. The unchanged corpus then passed 183 predefined behavior
checks, six invalid-file checks and 22 terminal journeys in simulation. Its 39
exploratory cases were evaluated separately. Wrapped/relative deadlines, explicit
time-zone wording, alternate-week schedules and misleading prose still need work
in [#40](https://github.com/Khvrram/ec602-finalProject/issues/40); passing the selected
checks does not imply every syllabus is supported.

[CI](https://github.com/Khvrram/ec602-finalProject/actions/workflows/checks.yml)
checks Windows Python 3.13/3.14 and macOS 15 ARM/Intel Python 3.13. The reviewed
parser fix passed 214 tests, type checks, non-editable installation/OCR and automatic
setup. Mac CI does not establish native OAuth, Keychain or notification acceptance.

A Windows production trial sent three controlled events to the primary calendar.
A lost create reply was recovered after restart with the same event ID; repeated
Sync proposed no writes. Colors and times were visible. With Python closed and
Calendar open, an alert was observed around 15:12 Eastern on December 8 for a
planned 15:11 reminder. This establishes delivery, not precise timing. Cleanup
removed owned events while unrelated event/version snapshots and calendar settings
remained unchanged. [Trial evidence](https://github.com/Khvrram/ec602-finalProject/blob/df77f32ad49eb5e353c753394f9a55b08af52bf2/docs/sprint4-review.md)
retains the observations and limits.

## Contributions and AI use

Khurram Valiyev is the sole member, with instructor approval. He supplied documents
and edge cases, chose the Python/terminal/Google/platform scope, specified features,
completed consent and reported notification observations. Code, documentation, tests,
debugging and GitHub tracking were Codex-assisted. Codex's second review passes are
not independent human reviews; the application itself does not call an LLM.

A concrete AI mistake was configuring the type checker with `include = ["."]`.
It reported success while warning that it found no Python files. Inspection caught
this; `**/*.py` and a deliberate nested type error verified discovery. Generated
changes were checked with tests, type checks, source comparisons, installation probes
and manual journeys. A dependency downgrade was rejected in favor of the documented
Intel build. The [AI-use log](docs/AI_LOG.md) links further corrections.

The outside student is not yet identified; no feedback is claimed. Native Mac
login/reminder observations, blocking parser fixes, final recording and submission
remain pending. Replace this report's pending outcomes with actual results, add the
accessible video link, and verify the required 2–3 page layout before submission.
