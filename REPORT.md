# Syllabus to Calendar

**Khurram Valiyev · EC602 · December 9, 2026**

**Working report, not final submission.** Sprint 5 preparation builds on the
validated Sprint 4 merge `e40ea2b`. Native Mac acceptance and an outside-student
trial remain open. The [current course instructions](https://curl.bu.edu/ec602/fall2026/assignments/project)
require a 2–3 page report and a video of at most six minutes, due December 10 at
11:59 p.m. [Delivery status](docs/delivery.md) records the email route, remaining
course confirmations and, eventually, the exact demonstrated version.

**Video link: pending recording and viewer-access check.** Replace this line
with the actual link before submission.

## Problem and delivered behavior

Students receive deadlines through full syllabi, printed course websites and
later announcements. Some courses describe assignments without providing dates.
The application turns these sources into reviewed work and Google Calendar
events without treating every date on a page as a deadline. It is an interactive
terminal application; all project-authored executable code is Python. The
platform targets are Windows 11 x64 and macOS 15+ on Apple Silicon and Intel,
using Python 3.13. Google Calendar is the only integration; Notion was removed
from scope by the project owner.

A student creates a course, confirms its year and time zone, then imports PDF or
UTF-8 text/Markdown, pastes an announcement, or adds work manually. Import
proposals retain source/version/page context and OCR warnings. The student can
correct, keep, discard or explicitly merge proposals into existing items.
Undated work remains in Needs dates and can receive a date later without losing
its identity. A course needs no syllabus. A readable source with no exact
deadlines does not establish that the course has no work.

Work supports Important/Not important, additional tags, done/not-done and a
reminder preference. Courses receive persistent automatic colors with manual
overrides; Google's finite 11-color palette can repeat across courses. Saved
SQLite state survives restarts. Weekly review groups work by course, includes
optional completed work, and separates overdue work, Needs dates and sync
failures. An ICS snapshot is a secondary export; importer behavior varies.

The app has its own Desktop OAuth login and stores refresh tokens in Windows
Credential Manager or macOS Keychain. A student selects their primary or another
writable calendar, confirms dated items, then explicitly approves a Sync preview.
Successful events show course colors, importance/completion labels and tags.
Edits need confirmation again. Timed reminders default to 24 hours before the
deadline; all-day reminders default to 09:00 the previous course-local day.
Overrides and disabling are supported. Marking done removes managed reminders
only after confirmation and Sync. Google delivers alarms after the terminal
exits; the Calendar client's notification settings still matter.

## Two design decisions

**1. Conservative extraction with explicit review.** A broad date finder is
simple but would export holidays, meeting schedules and browser print dates.
An LLM could recognize more language, but would introduce a service dependency
and uncertain inferred deadlines. Instead, local text extraction falls back to
OCR on pages lacking readable text, then English work/date rules propose typed
records. Provenance and uncertainty remain visible, and confirmation is required
before delivery. Relative or ambiguous dates stay unresolved. The cost is lower
recall: wording outside recognized work terms, such as “Reading response,” may
require manual entry. Saved website PDFs do not fetch linked pages. This choice
prioritizes inspectable decisions over automatically filling every calendar slot.

**2. SQLite state and durable, target-specific sync.** Rewriting JSON files
would be easy initially but complicates atomic changes across items, mappings
and pending writes. Blind creates or title matching would risk duplicates after
a timeout or a renamed assignment. SQLite transactions preserve stable local IDs,
revisions, source hashes and mappings keyed by account and canonical calendar.
Before a remote write, the app saves its intended operation and event ID. A
retry reads back that identity to reconcile an uncertain result. Last-sent
representations and conditional ETags detect remote edits before overwriting.
The tradeoff is more explicit recovery state and conflict handling. Target
switching preserves prior mappings; it does not move old events. Automatic
two-way sync is outside scope. Pure planning/domain functions, a small provider
interface and injected clocks make these cases testable without live accounts.

## Validation and evidence

The three supplied PDFs cover two courses. `ec602_syl.pdf` and `course2.pdf` are
two versions of the EC602 website printout, each requiring OCR on three pages.
Both yield the October 20 midterm with no stated time and the December 15 final
at 15:00–17:00 Eastern. Reviewed merging retains two exams instead of creating
four. `course-information-f26(1).pdf` has four text pages; its homework group,
project presentation and final report remain undated. Fingerprints, page routes
and independently reviewed expected results are in the
[reference fixtures](tests/fixtures/README.md).

Sprint 4's [reviewed PR and CI](https://github.com/Khvrram/ec602-finalProject/pull/25)
passed 156 tests, type checks and Git checks on Windows Python 3.13/3.14 and
macOS 15 ARM/Intel Python 3.13. Each platform also installed a non-editable wheel
and exercised actual OCR plus the installed terminal workflow. Tests cover
source changes, restarts, unknown dates, DST, partial batches, response loss,
conflicts and protected events. Real PDFs remain local; CI uses synthetic data.

The Windows production trial sent three controlled events to the primary
calendar. An injected lost reply after a successful create was recovered after
restart using the same remote ID; another Sync proposed no writes. The visible
calendar showed the expected course colors and times. With Python exited and
Google Calendar open, the matching alert/banner was observed around 15:12
Eastern on December 8 for a planned 15:11 reminder. Exact arrival was not
instrumented, so this establishes delivery, not punctuality. Cleanup removed
the three owned events and left unrelated event/version snapshots and calendar
settings unchanged. [Sprint 4 evidence](docs/sprint4-review.md) records limits;
[Sprint 5 evidence](docs/sprint5-review.md) records the new simulated rehearsal.

## Contributions, AI use and remaining work

Khurram Valiyev is the sole project member. He supplied the course documents and
no-syllabus cases, chose the terminal/Python/Windows/macOS/Google-only scope,
specified organization and reminder features, completed Google consent, reported
the initially missed notification and required review/testing before commits.
Code implementation and documentation creation were Codex-assisted. Codex also
assisted tests, debugging, tool-based verification and GitHub coordination. Its
separate review passes are not independent human reviews.

One concrete AI mistake was configuring the type checker with `include = ["."]`.
It initially printed success while warning that no Python files were found.
Output inspection caught this; the pattern changed to `**/*.py`, and a deliberate
nested type error was then rejected. Generated output was therefore checked
against behavior, not accepted from a success label alone. The
[AI-use log](docs/AI_LOG.md) records tools, uses, corrections and rejected choices.
Codex-assisted code was checked with pytest, `ty`, installation/OCR probes and
manual workflows. Generated fixes were rejected or corrected when behavior or
checks disagreed; for example, a vulnerable dependency downgrade was rejected
in favor of a documented Intel build. The application itself does not call an LLM.

No outside-student feedback exists yet. A [trial kit](docs/student-trial.md) is
ready; observed findings and any blocking fixes must be added before finalizing
this report. Native Mac login, Keychain and reminder acceptance also remain
unverified despite passing Mac CI. The demo is scripted and locally
rehearsable, but no final video, release tag or submission is claimed. Finish
those trials, retest fixes, finalize the report, record the verified version,
and retain submission evidence before closing the
project's remaining tickets.
