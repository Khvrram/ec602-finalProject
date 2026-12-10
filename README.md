# Syllabus to Calendar

A Python terminal app for reviewing coursework and syncing approved deadlines
to Google Calendar. Import PDFs or text, paste announcements, or add work
manually. Organize it with importance, tags, course colors, done status,
reminders, and a weekly review.

**[Read the user manual](USER_MANUAL.md)** · [Installation](docs/installation.md) · [Google setup](docs/google-calendar.md)

## Quick start

Targets: Windows 11 x64 and macOS 15+ (Apple Silicon or Intel), using Python 3.13.
Follow [installation](docs/installation.md) for Git, uv, and Intel Mac prerequisites.

```text
git clone https://github.com/Khvrram/ec602-finalProject.git
cd ec602-finalProject
uv sync --locked --python 3.13
uv run --locked syllabus-calendar
```

## First use

1. **Courses:** create a course, such as EC602, with its semester year and time zone.
2. **Import / Add work:** import a syllabus, paste an announcement, or add a task manually.
3. **Review:** correct and keep imported proposals, organize saved work, then confirm its date and representation.
4. **Connections:** follow [Google setup](docs/google-calendar.md) and choose a writable calendar. **Sync:** review and approve the changes.

Your primary Google calendar is supported. Undated work stays in **Needs dates**
until you supply and confirm a date. Saved work survives restarting the app.

## Run checks

```text
uv run --locked --no-sync python scripts/check.py
```

This runs the tests, type checks, and Git checks. See [CONTRIBUTING.md](CONTRIBUTING.md)
for the review workflow.

## Project links

[Mac trial](docs/trial-macos.md) · [Windows trial](docs/trial-windows.md) ·
[Report](REPORT.md) · [Delivery checklist](docs/delivery.md) ·
[GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11)

Native Mac login/reminder and outside-student trials are still pending.
