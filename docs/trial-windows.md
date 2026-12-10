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

1. Install [Git for Windows](https://git-scm.com/downloads/win) if `git --version`
   is not recognized. Use the x64 installer. Open **PowerShell** or a PowerShell
   tab in Windows Terminal, not the Python interactive prompt.
2. Install uv with this method from [uv's installation guide](https://docs.astral.sh/uv/getting-started/installation/):

   ```powershell
   winget install --id=astral-sh.uv -e
   ```

   If WinGet is unavailable, use the Windows installer alternative on that page.
   Reopen PowerShell, then check `git --version` and `uv --version`.
3. From a folder where you want a fresh checkout, run each command after the
   preceding one succeeds:

   ```powershell
   git clone https://github.com/Khvrram/ec602-finalProject.git
   cd ec602-finalProject
   git rev-parse HEAD
   uv sync --locked --python 3.13
   uv run --locked --no-sync python -c "import platform; print(platform.platform(), platform.machine(), platform.python_version())"
   ```

   Save the printed commit/platform details. If Khurram provided another reviewed
   commit, check it out before `uv sync`. uv obtains the required Python; you
   do not need to activate a virtual environment manually.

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
uv run --locked syllabus-calendar --data-dir "output/student trial windows"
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
uv run --locked --no-sync python scripts/check.py
uv run --locked --no-sync python scripts/verify_install.py
```

Record their results separately from your usability observations. Follow the
shared cleanup steps before disconnecting or discarding the trial workspace.
