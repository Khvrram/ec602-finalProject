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

Requires Python 3.9+ to start; setup installs the app's Python 3.13 and dependencies.
Targets: Windows 11 x64 and macOS 15+. Setup needs internet access and a few minutes.
[Intel Macs need extra build tools](docs/installation.md#additional-intel-mac-prerequisites);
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

Use arrows and Enter to choose, Tab to move fields, and Esc to go back. New to it?
Try the [first ten minutes](docs/first-session.md) walkthrough, which also defines the terms.

**[User manual](USER_MANUAL.md)** · [Installation](docs/installation.md) · [Google setup](docs/google-calendar.md)

## Project details

[Tests and contributing](CONTRIBUTING.md) · [Report](REPORT.md) ·
[Delivery checklist](docs/delivery.md) · [GitHub board](https://github.com/Khvrram/ec602-finalProject/issues/11)

[Parsing limits](https://github.com/Khvrram/ec602-finalProject/issues/40) and native
Mac/outside-student acceptance remain open. Review extracted work against the source.
