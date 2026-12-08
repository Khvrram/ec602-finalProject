# Syllabus to Calendar

An interactive terminal application written entirely in Python, tracked in
[five GitHub sprints](https://github.com/Khvrram/ec602-finalProject/milestones).
Create courses with or without a syllabus; import PDF/text or paste announcements;
review deadlines, keep undated work, and save importance, tags, course colors and
completion in SQLite. PDF pages without a text layer use local OCR.

Sprint 2 provides the local workflow and a persistent calendar simulation for
testing previews, retries and conflicts. Production Google delivery is Sprint 3;
the simulation does not connect to Google or send notifications. The full target
behavior is in [SPEC.md](SPEC.md).

## Run

The supported platform targets are Windows and macOS. With Python 3.14 and `uv` installed, run from this folder:

```powershell
uv sync --locked
uv run --locked syllabus-calendar
```

The menu has Courses, Import/Add work, Review/Organize/Needs dates, This week,
Connections, Sync and Quit. Type `/back` to cancel a step. Dates use `YYYY-MM-DD`,
times use 24-hour `HH:MM`, and `-` leaves a date unknown or chooses all-day work.
Import proposals are saved separately until you keep, merge or discard them;
you can correct a proposal in the inbox before merging it.
Merges require a decision; matching titles are only suggestions. Edits return
work to review. Confirm the date, time zone, representation and reminders before
Sync can include it. Removal retains a record for a separately previewed deletion.

Data is saved outside the repository: `%LOCALAPPDATA%\SyllabusCalendar` on Windows
and `~/Library/Application Support/SyllabusCalendar` on macOS. Quit/restart
preserves work. `--data-dir "path/to/folder"` selects a separate local workspace;
back up that folder with the application closed. Source evidence is local data,
not a secret store. Credentials remain in the OS credential store.

To exercise the Sprint 2 calendar workflow:

```text
uv run --locked syllabus-calendar --simulate --data-dir "path/to/local-trial"
```

Select a simulated calendar in Connections, then review and accept a Sync preview.
The simulated primary calendar is supported. Changing targets retains previous
mappings; it does not move or delete earlier events. Read-only targets are refused.
Only explicitly approved changes are written, and every result is shown. Remote
conflicts can be inspected from an item's Review menu; accepting a remote version
still requires another Sync preview before any overwrite. Simulation mappings
are isolated from future Google mappings. No real account credentials are needed.

The weekly list uses Monday through the next Monday in the selected display time
zone, with a separate Needs dates list and edit/complete actions. Configurable
reminder delivery and the full planning/integration acceptance continue in #14/#7.

The earlier date-mention/debug command remains available:

```text
uv run --locked python syllabus_calendar.py "path/to/syllabus.pdf" --year 2026
```

It replaces `dates.json` and includes general date mentions. It does not modify
the reviewed SQLite store. Use the interactive application for work extraction.

## Basic checks

```powershell
uv run --locked --no-sync python scripts/check.py
```

The shared command runs all tests under `tests/`, project-wide type checks and
Git diff checks. GitHub Actions uses the same command on Windows and macOS
(Apple Silicon). Intel Mac installation/OCR compatibility remains to be verified.
See [CONTRIBUTING.md](CONTRIBUTING.md) for the review, commit and merge gates.

## Local acceptance inputs

Keep the three original course PDFs outside Git. Their fingerprints, page routes,
and independently reviewed answers are in [the reference fixtures](tests/fixtures/README.md).
The originally bundled EC602 PDF is no longer tracked; an existing local copy
can still be used. No raw input or account credential is needed by CI.

```text
uv run --locked --no-sync python scripts/verify_samples.py "path/to/ec602_syl.pdf" "path/to/course2.pdf" "path/to/course-information-f26(1).pdf"
uv run --locked --no-sync python scripts/verify_local_workflow.py "path/to/ec602_syl.pdf" "path/to/course2.pdf" "path/to/course-information-f26(1).pdf"
```

The first command checks input fingerprints/routes. The second runs actual
extraction against the independently labeled answers, reconciles both EC602
versions, and exercises the no-syllabus/restart/organization/simulated-sync journey
in temporary databases. It reports invalid/empty input separately from readable
sources with zero exact deadlines. Neither command writes to Google.

Extraction uses conservative English rules, not an LLM: review the source and
results. Relative dates, ambiguous slash dates, invalid dates and ranges remain
unresolved. A saved website PDF does not contain linked pages. Use manual entry
or later announcements for missing work. See [the Sprint 2 review](docs/sprint2-review.md)
for observed acceptance results and remaining integration gates.

## Calendar setup

[Calendar proof instructions](docs/calendar-proof.md) include runnable Python
login and controlled event experiments for #17, independent of this chat's
connectors. The proof supports the primary calendar; a separate calendar is
optional. It stores refresh tokens in the native OS credential store and uses
saved event IDs, app markers, and version checks for updates and cleanup.
See [the evidence record](docs/google-proof-review.md) for observed results and
remaining platform gates. The Windows live proof includes a Google Calendar
browser alert delivered after the Python process exited; Calendar must remain
open for that browser alert mode. This standalone experiment is separate from the production
terminal-to-calendar workflow. Google Calendar is the only service in scope.

AI use is recorded in [docs/AI_LOG.md](docs/AI_LOG.md). The application itself
does not use an LLM.
