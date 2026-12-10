# Syllabus to Calendar

**Khurram Valiyev · EC602 · December 9, 2026**

**Working report.** Native Mac acceptance and outside-student feedback remain pending. The [delivery checklist](docs/delivery.md) tracks final results and submission. **Video link: pending recording and access check.**

## Problem and delivered behavior

Coursework arrives through syllabi, saved course websites and later announcements. Some courses describe assignments without giving dates. This Python terminal application turns those sources into reviewed work and Google Calendar events while preserving uncertainty. Targets are Windows 11 x64 and macOS 15+ on Apple Silicon and Intel, using Python 3.13. Google Calendar is the only integration.

A setup command installs an isolated environment and opens guided Google/course setup. The student confirms the course year and time zone, then imports PDF or UTF-8 text/Markdown, pastes an announcement, or adds work manually. PDF pages without readable text use local OCR. Proposals retain source/version/page context and warnings. Students correct, keep, discard or explicitly merge them. Undated work stays in Needs dates and can receive a date later without losing its identity; no syllabus is required.

Class sessions are reviewed separately. Dated class schedules take priority; otherwise labeled weekly class times provide a fallback. Weekday codes include TR (Tuesday/Thursday) and R (Thursday). Office hours are excluded by context. The student confirms semester bounds, weekdays, times and cancellations, checks the compact session preview or full source details, then saves the batch. New sources do not silently overwrite existing sessions.

Work supports importance, tags, done status and reminders. Courses receive persistent automatic colors with manual overrides; Google's 11-color palette can repeat. SQLite preserves work and sync history across restarts. A confirmed date-cutoff command clears app-created calendar events, verifies deletion and retains local work without automatically resending it. Weekly review separates overdue deadlines, undated work and sync failures. Classes appear in their week without becoming overdue deadlines. ICS is a secondary snapshot export whose importer behavior varies.

Desktop OAuth stores refresh tokens in Windows Credential Manager or macOS Keychain. The student chooses a primary or other writable Google calendar, confirms dated work, then approves a Sync preview. Edits require renewed confirmation. Timed deadlines default to a reminder 24 hours before; all-day work defaults to 09:00 on the preceding course-local day; classes default to 15 minutes before. Overrides and disabling are supported. Done removes managed alarms after confirmation and Sync. Google delivers notifications after Python exits, subject to the Calendar client's settings.

## Two design decisions

**1. Conservative extraction with explicit review.** A general date finder would mistake holidays, office hours and browser print dates for coursework. An LLM could recognize more wording but adds a service dependency and uncertain inferred dates. Local English rules instead propose typed work records with visible evidence. Ambiguous, relative and missing dates remain unresolved. Class extraction requires class context and confirmed bounds. The tradeoff is lower recall: unfamiliar wording or layouts may require manual entry. Website PDFs include captured pages only, not linked content. This favors inspectable proposals over invented calendar entries.

**2. SQLite transactions and durable sync identities.** Rewriting JSON is simple initially but complicates atomic updates across work, sources and pending calendar operations. Blind creates or matching titles risk duplicates after a timeout or rename. SQLite transactions preserve local IDs, revisions and mappings keyed by account and canonical calendar. Before writing remotely, the app saves the intended operation and event ID. A retry reads back that identity to reconcile an uncertain result; conditional ETags detect remote edits before overwrite. The cost is explicit recovery state and conflict handling. Changing targets preserves earlier mappings and events. Two-way background sync is outside scope. Pure rules and injected providers/clocks make failure behavior reproducible in tests.

## Validation and evidence

Three supplied PDFs cover two courses: two OCR-based EC602 website snapshots and a text-based EC719 document. The EC602 versions yield the October 20 midterm with no stated time and the December 15 final at 15:00–17:00 Eastern. Reviewed merging retains two exams. EC719's homework group, presentation and report remain undated. Source hashes and independently reviewed labels are in the [reference fixtures](tests/fixtures/README.md); original files stay local. Class tests cover dated-row priority, cancellations, weekday variants and office-hour exclusion.

[GitHub checks](https://github.com/Khvrram/ec602-finalProject/actions/workflows/checks.yml) exercise Windows Python 3.13/3.14 and macOS 15 ARM/Intel Python 3.13. They run pytest, project-wide type checks, non-editable installation with actual OCR, and fresh automatic setup. Tests cover source changes, restarts, DST, review cancellation, partial batches, lost replies, remote conflicts and protected events. Cleanup retired the checkpoint JSON command and separate proof client while retaining shared readers, production failure coverage and compatibility with existing saved records.

The Windows production trial sent three controlled events to the primary calendar. A lost reply after a successful create was recovered after restart using the same remote ID; repeated Sync proposed no writes. Expected colors and times were visible. With Python exited and Calendar open, the matching alert was observed around 15:12 Eastern on December 8 for a planned 15:11 reminder. Arrival was not instrumented, so this establishes delivery, not punctuality. Cleanup removed the owned events while unrelated event/version snapshots and calendar settings remained unchanged. The [recorded trial evidence](https://github.com/Khvrram/ec602-finalProject/blob/df77f32ad49eb5e353c753394f9a55b08af52bf2/docs/sprint4-review.md) preserves its limits.

## Contributions, AI use and remaining work

Khurram Valiyev is the sole member, with instructor approval. He supplied documents and no-syllabus cases, chose the terminal/Python/platform/Google scope, specified organization and reminders, completed consent and reported the initially missed notification. Implementation and documentation were Codex-assisted, including tests, debugging and GitHub tracking. Codex's second review passes are not independent human reviews. The application itself does not call an LLM.

One concrete AI mistake was setting the type checker's include pattern to `["."]`. It printed success while warning that no Python files were found. Output inspection caught this; changing it to `**/*.py` and injecting a deliberate nested type error verified discovery. Generated work was checked through pytest, type checks, source comparisons, installation/OCR probes and manual journeys. A dependency downgrade was rejected in favor of the documented Intel build. The [AI-use log](docs/AI_LOG.md) records these checks and corrections.

The outside student is not yet identified and no feedback is claimed. A trial kit is ready; add actual findings and fix/retest blockers before finalizing this report. Native Mac login, Keychain and reminder delivery remain unobserved despite Mac CI. The demo has a rehearsal and recording plan, but the final video and submission are pending. Finalize this 2–3 page report with those outcomes and the accessible video link; keep unresolved acceptance work explicit at submission.
