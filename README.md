# Syllabus to Calendar

A Python terminal app for reviewing coursework and syncing approved deadlines and classes
to Google Calendar. Import PDFs or text, paste announcements, or add work
manually. Organize it with importance, tags, course colors, done status,
reminders, and a weekly review.

**[Read the user manual](USER_MANUAL.md)** · [Installation](docs/installation.md) · [Google setup](docs/google-calendar.md)

## Quick start

Targets: Windows 11 x64 and macOS 15+ (Apple Silicon or Intel), using Python 3.13.
Download and extract this repository (or clone it). Python 3.9+ is needed to start
setup; it installs the app's Python 3.13 and dependencies automatically.
See [installation](docs/installation.md) for prerequisites, including Intel Macs.

```text
# Windows, from the project folder
py setup_app.py
# macOS
python3 setup_app.py
```

## First use

1. Follow guided Google/course setup. You can skip Google until credentials are ready.
2. **Import / Add work:** import a syllabus, paste an announcement, or add a task manually.
3. **Review:** confirm deadlines and **Class meetings**, including semester dates and holidays. Dated sessions take priority; weekly times are the fallback.
4. **Connections:** follow [Google setup](docs/google-calendar.md) and choose a writable calendar. **Sync:** review and approve the changes.

Your primary Google calendar is supported. Undated work stays in **Needs dates**
until you supply and confirm a date. Reopen with the same setup command plus `--launch`.

## Run checks

```text
uv run --locked --no-sync python scripts/check.py
```

This runs the tests, type checks, and Git checks. See [CONTRIBUTING.md](CONTRIBUTING.md)
for the review workflow and [installation](docs/installation.md) for the isolated `uv` path after auto setup.

## Project links

[Mac trial](docs/trial-macos.md) · [Windows trial](docs/trial-windows.md) ·
[Report](REPORT.md) · [Delivery checklist](docs/delivery.md) ·
[GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11)

Native Mac login/reminder and outside-student trials are still pending.
