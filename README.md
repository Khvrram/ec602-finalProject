# Syllabus to Calendar

A Python terminal app with keyboard and mouse controls that turns syllabi and announcements into reviewed Google
Calendar deadlines and classes. Includes tags, importance, course colors, done
status, reminders and weekly review. No syllabus is required.

## Start

Download and extract the [repository](https://github.com/Khvrram/ec602-finalProject/archive/refs/heads/main.zip).
From its folder, run:

```text
# Windows
py setup_app.py
# macOS
python3 setup_app.py
```

Check the [prerequisites](docs/installation.md#prerequisites) first (Python, internet, and
extra build tools on Intel Macs). Setup takes a few minutes;
[installation problems](docs/installation.md#installation-problems) and
[uninstalling](docs/installation.md#uninstall) are covered there.
To reopen saved work, follow [Run after installation](USER_MANUAL.md#run-after-installation).

To use real Google Calendar, **each user needs a Google Cloud Desktop client** (a
JSON file): create your own, or get one from the owner if you are an invited tester.
[Google setup](docs/google-calendar.md) lists the steps and the unverified-app
warning you will see. You can skip Google during setup and
[practice with a simulated calendar](USER_MANUAL.md#practice-without-google) first.

1. Follow Google/course setup; Google can be connected later.
2. **Add exam or special date** opens one form. **Import a syllabus** accepts PDF/text.
3. Review imported work under **Review suggested work** or **Class meetings**.
4. **Sync changes:** check the destination and approve. Your primary calendar works.

Use arrows and Enter to choose, Tab to move fields, and Esc to go back.
**New here?** The [first ten minutes](docs/first-session.md) walkthrough shows what you should
see at each step, with no Google account needed, and defines terms such as draft, Needs
review, target calendar and Sync preview in a [glossary](docs/first-session.md#glossary).

**[User manual](USER_MANUAL.md)** · [First ten minutes](docs/first-session.md) · [Installation](docs/installation.md) ·
[Google setup](docs/google-calendar.md) · [Troubleshooting](USER_MANUAL.md#troubleshooting)

## Project details

[Tests and contributing](CONTRIBUTING.md) · [Report](REPORT.md) ·
[Delivery checklist](docs/delivery.md) · [GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11)

Native Mac and outside-student acceptance remain open, and some
[parsing limits](https://github.com/Khvrram/ec602-finalProject/issues/168) were deliberately left. Review
extracted work against the source.
