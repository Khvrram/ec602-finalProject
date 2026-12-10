# Windows student trial

Use Windows 11 x64. This supplies outside-student feedback; a Mac trial remains separately required. Allow about an hour including the reminder wait.

Ask Khurram for the reviewed revision, `google-desktop-windows.json` and confirmation your Google account is invited. Download/extract that revision or clone it; record its full SHA. Install Python 3.9+ if `py --version` is unavailable.

From PowerShell in the project folder:

```powershell
py setup_app.py --data-dir "output/student trial windows"
```

Follow guided setup and create `TRIAL 101`. Google can be connected later. Follow [Google setup](google-calendar.md#connect) for the client path and your own account's consent. Reopen the same workspace with:

```powershell
py setup_app.py --launch --data-dir "output/student trial windows"
```

Complete the [shared tasks and class checks](student-trial.md#student-tasks). Test saved-login reuse after restart. For the reminder, quit Python, keep Calendar open in Alerts mode and keep the computer awake. Record actual receipt/time and any missed attempt.

If requested, collect account-free technical checks:

```powershell
.setup-venv/Scripts/uv.exe run --locked --no-sync python scripts/check.py
.setup-venv/Scripts/uv.exe run --locked --no-sync python scripts/verify_install.py
```

Git checks require a checkout; report that limitation for ZIP installs. Send the [results form](student-trial-results.md) privately to Khurram with OS, revision, assistance, feedback, reminder observations and cleanup. Remove trial events through reviewed Sync before discarding the workspace or disconnecting.
