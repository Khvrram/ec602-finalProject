# Windows student trial

For a student who did not implement the app, using **Windows 11 x64**. Allow about
an hour including setup and a reminder wait. This supplies outside-student
feedback for #8 and additional Windows observations; it does not replace #7's
real Mac trial.

## Before starting

Ask Khurram for the reviewed revision, `google-desktop-windows.json`, and
confirmation that your Google account is invited. Send your account email
privately for that invitation. Use your own Google calendar; primary is fine.
You do not need to create a Google Cloud project or send passwords/tokens.

## 1. Install

Use **Windows 11 x64** and a fresh repository folder. Install Python 3.9+ if
`py --version` is unavailable. Download and extract the project ZIP or
clone the repository at the reviewed revision Khurram provides. If using Git,
record `git rev-parse HEAD`; for a ZIP, record the exact revision supplied.

From the project folder, run:

```text
py setup_app.py --data-dir "output/student trial windows"
```

This installs the app and opens guided Google/course setup. Choose **no** for
Google if the client file is not ready; use Connections later. If creating a
course in the wizard, call it `TRIAL 101`. Record each confusing prompt or error.
Rerun the same command if installation was interrupted; it preserves saved work.

Record platform details with:

```text
.setup-venv/Scripts/uv.exe run --locked --no-sync python -c "import platform; print(platform.platform(), platform.machine(), platform.python_version())"
```

The `uv` commands below use the installer's isolated tool; no global uv installation
or environment activation is needed. If using a ZIP, the Git checks in
`scripts/check.py` need a Git checkout; report that limitation instead of claiming
that check passed.

## 2. Put the Google client file in place

In File Explorer's address bar, enter `%LOCALAPPDATA%`. Create the
`SyllabusCalendar` folder and its `credentials` subfolder if needed, then put
`google-desktop-windows.json` there. The complete location is:

```text
%LOCALAPPDATA%\SyllabusCalendar\credentials\google-desktop-windows.json
```

Keep its filename/contents intact. The JSON identifies the app; your own account
authorization happens in Google's browser window. Do not attach this file to
feedback or GitHub.

## 3. Do the student workflow

Launch from the repository:

```powershell
py setup_app.py --launch --data-dir "output/student trial windows"
```

Follow the shared [student task checklist](student-trial.md#student-tasks), using
this same command every time it asks you to restart. Try the tasks yourself first;
consult the [user manual](../USER_MANUAL.md) as needed and note any confusing steps.

Connect through **Connections > Sign in or reconnect**, accept the default client
path, sign into your invited Google account and grant both Calendar permissions.
Select the intended writable calendar. After this first successful login, at the
restart in checklist step 8, check **Use saved login / choose calendar** and record
whether Windows Credential Manager authorization works without another consent flow.

For the reminder, quit the app before its alarm time, keep Google Calendar open
in your browser with **Alerts** selected, and keep the computer awake. Record
whether the actual event-specific alert arrived and when. If using desktop
notifications, record browser/site and Windows notification/Do Not Disturb
settings. Keep failed attempts as well as successful retries.

## 4. Return the results

Copy the [results form](student-trial-results.md) into an email or document,
selecting **Outside-student trial on Windows**, and send it privately to Khurram.
Include your OS/Python/commit,
what worked, assistance needed, reminder expected/observed times, cleanup, and
what you would change. A positive review is not required. Remove unrelated
events/account details from any screenshots and never send tokens or client JSON.

If asked to gather additional technical evidence, these account-free checks can
run from the repository:

```powershell
.setup-venv/Scripts/uv.exe run --locked --no-sync python scripts/check.py
.setup-venv/Scripts/uv.exe run --locked --no-sync python scripts/verify_install.py
```

Record their results separately from your usability observations. Follow the
shared cleanup steps before disconnecting or discarding the trial workspace.
