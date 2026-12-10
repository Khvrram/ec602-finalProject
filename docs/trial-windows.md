# Windows student trial

Use Windows 11 x64. This supplies outside-student feedback; native Mac acceptance
remains separate.

Ask Khurram for a reviewed revision, Google test-user invitation and
`google-desktop-windows.json`. Record the revision; install Python if needed ([installation](installation.md)).

From PowerShell in the project folder:

```powershell
py setup_app.py --data-dir "output/student trial windows"
```

Follow setup and [Google connection](google-calendar.md#connect) with your own account.
Reopen with:

```powershell
py setup_app.py --launch --data-dir "output/student trial windows"
```

Complete the [shared tasks and class checks](student-trial.md#student-tasks), including
saved-login reuse and the closed-terminal reminder. Return the
[results form](student-trial-results.md) privately, including assistance and missed
attempts. Remove trial events through reviewed Sync before discarding the workspace.

## Reference: technical checks

If requested, run these account-free checks. The gate skips its Git steps in a ZIP
download. `uv sync --locked` first adds the test tools that automatic setup leaves out.

```powershell
.setup-venv/Scripts/uv.exe sync --locked
.setup-venv/Scripts/uv.exe run --locked --no-sync python scripts/check.py
.setup-venv/Scripts/uv.exe run --locked --no-sync python scripts/verify_install.py
```
