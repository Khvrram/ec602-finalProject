# Automatic setup and class meetings

Follow-up scope: [#30](https://github.com/Khvrram/ec602-finalProject/issues/30)
and [#31](https://github.com/Khvrram/ec602-finalProject/issues/31), requested
December 9, 2026. The user confirmed a single installation command, guided
Google/course setup, dated class sessions before weekly fallback, and explicit
semester/exclusion review. The implementation and documentation are Codex-assisted.

## Design and review

The standard-library Python bootstrap keeps uv in `.setup-venv` and the locked
app in `.venv`; it does not change global packages or PATH. It uses checked
argument-array subprocess calls, finite installation timeouts and repeatable
steps. Python 3.9+ is the initial prerequisite, while uv installs application
Python 3.13. Google Desktop credentials/consent and Intel Mac build tools remain
explicit prerequisites; the wizard can proceed locally without Google.

Meeting detection is pure and separate from deadline extraction. It requires
class context, excludes office-hour sections, records page/OCR evidence, and
prefers dated class rows over weekly expansion. Typed proposals persist in
SQLite schema 2; old sources can be reimported once to backfill meeting detection.
An empty scan is also remembered so repeated deadline-only imports avoid OCR.

Semester bounds/exclusions are explicit and finite. Individual sessions use
existing reviewed work, Google sync, course colors, reminders and ICS rather
than introducing a separate recurring-event mutation path. The entire accepted
batch saves in one transaction after checking that the proposal/course/work has
not changed. Canceled review, stale preview or invalid session saves nothing.
Existing same-date meetings, edits and removed items are retained on later
imports; correction/removal is deliberate through Saved work. A second legitimate
session on an existing date can be added manually. Past classes are not overdue
deadlines. Class reminders default to 15 minutes and are shown before acceptance.

Separate review caught and corrected partial weekday parsing (`Tue + Thu`),
mixed weekly/exam headers, no-class labels on preceding lines, generic schedules
inside office-hour sections, repeat imports without meeting findings, and an
installation-check command that assumed globally installed uv. These are covered
by tests or the actual installation probe. The user retains additional private
documents for independent testing; no claim is made that all syllabus layouts
are recognized.

## Local evidence

- `uv run --locked --no-sync python scripts/check.py`: 200 tests, type checks and
  Git checks passed. Cases include all requested weekday forms, office-hour
  negatives, dated priority, cancellation rows, DST, explicit dates/exclusions,
  schema migration, stale/partial batch rollback, discarded proposals, repeated
  imports, changed sources, removed sessions, simulated repeat sync and ICS.
- `scripts/verify_setup.py`: real fresh ZIP-like installation in a path containing
  spaces and accented characters; repeat setup, guided course creation and launch
  preserved saved work. No global uv install is needed.
- `scripts/verify_install.py`: clean non-editable wheel, actual image-only PDF OCR,
  installed terminal, class detection/review and repeat-safe simulated sync passed.
- Existing reference page extraction: earlier EC602 proposes 25 non-exam class
  sessions; newer EC602 proposes 23, excluding the two December cancellations.
  Both use 13:30–15:15 Tuesday/Thursday. EC719 uses weekly Tuesday/Thursday
  17:30–19:15, with professor office hours excluded. These supplement the existing
  independent deadline labels; input PDFs and extracted private text stay outside Git.

The PR records final exact-head Windows 3.13/3.14 and Mac ARM/Intel 3.13 CI results
before merge. Those jobs now run the fresh bootstrap as well as the installed OCR
probe. CI is not native Mac consent/Keychain/reminder evidence or outside-student
feedback. #7/#8 remain open, and their trial guides now include these new features.
Final report/video/submission work remains #9/#10.
