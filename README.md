# Syllabus to Calendar

An interactive terminal application written entirely in Python, tracked in
[five GitHub sprints](https://github.com/Khvrram/ec602-finalProject/milestones).
Create courses with or without a syllabus; import PDF/text or paste announcements;
review deadlines, keep undated work, and save importance, tags, course colors and
completion in SQLite. PDF pages without a text layer use local OCR.

Connect the app to a writable Google calendar, including your primary calendar,
then approve a Sync preview to send deadlines, course colors and reminders.
Google delivers reminders after the terminal exits; configure a Calendar client
as described in [Google setup](docs/google-calendar.md). A local simulation is
also available. The full target behavior is in [SPEC.md](SPEC.md).

**New user?** Follow the [user manual](docs/user-manual.md) from installation to
daily use. **Testing for the project?** Use the [Mac student guide](docs/trial-macos.md)
or [Windows student guide](docs/trial-windows.md), then return the linked results form.

**Status:** Sprints 1–3 are complete. Windows/live Google checks and Windows/Mac
CI passed; native Mac login/reminder and outside-student trials remain open.
Sprint 5 documentation and demo preparation are underway. See the
[board](https://github.com/Khvrram/ec602-finalProject/issues/11),
[working report](REPORT.md), [video demo guide](docs/demo.md), and
[delivery checklist](docs/delivery.md). No final video or submission is claimed.

**Course delivery:** the [current project instructions](https://curl.bu.edu/ec602/fall2026/assignments/project)
were checked on December 9. Repository/report/video are due **December 10, 2026,
11:59 p.m. Boston time**. The video limit is **six minutes**, with its link in
`REPORT.md`; email the repository link to the instructor. See the delivery
checklist for the exact route and remaining course confirmations.

## Run

The platform targets are Windows 11 x64 and macOS 15+ (Apple Silicon and Intel).
Use Python 3.13 and `uv`; see [installation](docs/installation.md), including
Intel Mac build prerequisites and the `uv pip install` option. From this folder:

```powershell
uv sync --locked
uv run --locked syllabus-calendar
```

The menu has Courses, Import/Add work, Review/Organize/Needs dates, Weekly review,
Connections, Sync, Export ICS and Quit. Type `/back` to cancel a step. Dates use `YYYY-MM-DD`,
times use 24-hour `HH:MM`, and `-` leaves a date unknown or chooses all-day work.
Import proposals are saved separately until you keep, merge or discard them;
you can correct a proposal in the inbox before merging it.
Merges require a decision; matching titles are only suggestions. Edits return
work to review. Confirm the date, time zone, representation and reminders before
Sync can include it. Removal retains a record for a separately previewed deletion.

For a first course:

1. **Courses > Create course:** enter its name, term/year and IANA time zone.
2. **Import / Add work:** choose a file, paste an announcement, or add manually.
   Use `-` for an unknown date. **Review > Import proposals** lets you correct,
   keep or match imported work; **Saved work** holds the items you retained.
3. Open a saved item to set importance, tags, done state and reminders, then
   **Confirm date and representation**. Undated work stays in **Needs dates** until resolved.
4. Follow [Google setup](docs/google-calendar.md), select a writable calendar,
   then **Sync** and approve its exact preview. Repeat Sync should have no new
   changes. For errors, review each result and retry; remote conflicts need an
   explicit decision. Quit/reopen to continue from saved state.

Course colors are assigned automatically and persist; override them under
**Courses > Edit selected course / color / defaults**. The 11-color Google
palette can repeat across courses. Importance is a separate label, not a color.
Timed reminders default to 24 hours before; all-day reminders default to 09:00
the previous day in the course's zone. Change/off overrides are shown before
confirmation. Marking done removes a sent reminder after confirmation and Sync.

Data is saved outside the repository: `%LOCALAPPDATA%\SyllabusCalendar` on Windows
and `~/Library/Application Support/SyllabusCalendar` on macOS. Quit/restart
preserves work. `--data-dir "path/to/folder"` selects a separate local workspace;
back up that folder with the application closed. Source evidence is local data,
not a secret store. Credentials remain in the OS credential store.

To exercise the calendar workflow without an account:

```text
uv run --locked syllabus-calendar --simulate --data-dir "path/to/local-trial"
```

Select a simulated calendar in Connections, then review and accept a Sync preview.
The simulated primary calendar is supported. Changing targets retains previous
mappings; it does not move or delete earlier events. Read-only targets are refused.
Only explicitly approved changes are written, and every result is shown. Remote
conflicts can be inspected from an item's Review menu; accepting a remote version
still requires another Sync preview before any overwrite. Simulation mappings
are isolated from Google mappings. No real account credentials are needed.

Weekly review accepts a date in any week and a display time zone. It groups work
by course, optionally hides done work, and shows overdue work as of now, Needs
dates, and sync failures across targets. Edit/complete actions return changed
work to review. Confirm and Sync to change or cancel a previously sent reminder.
Export ICS creates a snapshot of confirmed dated work with stable UIDs and alarms;
importer support varies, and repeated imports can duplicate events. Use direct
Google Sync for managed updates and verified reminder delivery.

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
Git diff checks. GitHub Actions uses the same command on Windows and both Mac
architectures, then checks a clean wheel install and actual OCR with
`scripts/verify_install.py`. Native Mac OAuth/reminder acceptance still needs a
person with a Mac; CI cannot establish that result.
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

| Supplied input | Observed route and result |
| --- | --- |
| `ec602_syl.pdf` | EC602 website printout, 3 OCR pages; midterm October 20, 2026 with no stated time; final December 15, 15:00–17:00 Eastern |
| `course2.pdf` | Later EC602 website printout, 3 OCR pages; same two exams, merged into existing items after review |
| `course-information-f26(1).pdf` | EC719 standard PDF, 4 text pages; homework group, project presentation and final report remain undated |

These cover **two courses**, not three. Keep incomplete imports, use **Add
manually** when no syllabus exists, and paste/import later announcements. Match
a new proposal to existing work explicitly to preserve its identity and saved
organization. Missing items in a later source do not delete earlier work.

Extraction uses conservative English rules, not an LLM: review the source and
results. Relative dates, ambiguous slash dates, invalid dates and ranges remain
unresolved. A saved website PDF does not contain linked pages. Use manual entry
or later announcements for missing work. See [the Sprint 2 review](docs/sprint2-review.md)
for observed acceptance results and remaining integration gates.

Work detection recognizes terms such as assignment, exam, quiz, homework,
worksheet, report, presentation, project and problem set. Other wording, such
as “Reading response,” may need manual entry. Zero proposals does not mean zero
coursework. A quick account-free walkthrough with retained transcript/workspace
is available in [the demo rehearsal](docs/demo.md#rehearse-locally).

## Calendar setup

Follow [Google setup and use](docs/google-calendar.md) for the production app.
It uses its own Desktop OAuth login and native Windows Credential Manager/macOS
Keychain, independently of this chat. A separate calendar is optional. Existing
Sprint 1 authorization is reused; the historical [proof instructions](docs/calendar-proof.md)
remain available. Google Calendar is the only service in scope.

[Sprint 3 review](docs/sprint3-review.md) records production integration checks.
[Sprint 4 validation](docs/sprint4-review.md) tracks the acceptance matrix and
remaining native Mac trial. The [student trial kit](docs/student-trial.md) supports
one combined Mac and outside-student session or a separate Windows usability trial. No
outside-student feedback has been collected yet.

AI use is recorded in [docs/AI_LOG.md](docs/AI_LOG.md). The application itself
does not use an LLM.
