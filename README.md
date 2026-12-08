# Syllabus to Calendar

An interactive terminal application written entirely in Python is being built in [five GitHub sprints](https://github.com/Khvrram/ec602-finalProject/milestones).
The current runnable program reads PDF/text, finds date mentions, and saves JSON.
It uses local OCR for PDF pages without a text layer. Interactive review,
persistent work, production Google Calendar delivery and planning features are
specified in [SPEC.md](SPEC.md) and are not yet implemented.

## Run

The supported platform targets are Windows and macOS. With Python 3.14 and `uv` installed, run from this folder:

```powershell
uv sync --locked
uv run --locked python syllabus_calendar.py "path/to/syllabus.pdf" --year 2026
```

Results go into `dates.json`. Use `--output other.json` to change the filename.
Each entry has the matched text, date, page, context, and a review note. Running
again replaces the file. Ambiguous/invalid dates stay unresolved; OCR results
are marked for review. These are date mentions, including class meetings and
holidays. Filtering deadlines and exporting a calendar will come later.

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
```

This checks the registered input versions and text/OCR routes. It does not claim
that deadline filtering, source merging or calendar integration is complete.
Synthetic examples cover missing syllabi, undated work and later updates.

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
