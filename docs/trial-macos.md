# Mac student trial

Use macOS 15+ on native Apple Silicon or Intel. This session can supply the Mac and outside-student trials. Allow about an hour plus installation.

## Before starting

Ask Khurram for the reviewed revision, confirmation your Google account is invited, and `google-desktop-macos.json`. For source checks, obtain `ec602_syl.pdf`, `course2.pdf` and `course-information-f26(1).pdf` privately. Missing checks stay not run.

Download/extract the supplied revision or use Git; record its full SHA. Install Python 3.9+ if needed. On Intel, first follow the [build prerequisites](installation.md#additional-intel-mac-prerequisites); Apple Silicon should not use Rosetta.

## Install and reopen

From the project folder:

```sh
python3 setup_app.py --data-dir "output/student trial mac"
```

Follow the wizard; create `TRIAL 101` or skip Google until ready. Reopen the same workspace with:

```sh
python3 setup_app.py --launch --data-dir "output/student trial mac"
```

Follow [Google setup](google-calendar.md#connect) for the client file and sign-in. Use your own account/calendar. After restart, test **Use saved login / choose calendar** and record Keychain prompts or repeat consent.

## Native checks

Record About This Mac's OS/chip, then run:

```sh
./.setup-venv/bin/uv run --locked --no-sync python -c "import platform; print(platform.platform(), platform.machine(), platform.python_version())"
./.setup-venv/bin/uv run --locked --no-sync python scripts/check.py
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_install.py
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_samples.py "$HOME/Downloads/ec602_syl.pdf" "$HOME/Downloads/course2.pdf" "$HOME/Downloads/course-information-f26(1).pdf"
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_local_workflow.py "$HOME/Downloads/ec602_syl.pdf" "$HOME/Downloads/course2.pdf" "$HOME/Downloads/course-information-f26(1).pdf"
```

Adjust source paths if needed; keep filenames unchanged. Record results/errors. Git whitespace checks require a Git checkout; a ZIP limitation must be reported. Installation checks use actual OCR without a Google account. Original-source checks should retain two EC602 exams and three undated EC719 items.

## Student workflow and results

Complete the [shared tasks and class checks](student-trial.md#student-tasks). For the reminder, quit Python, keep Calendar open in Alerts mode and keep the Mac awake. Record actual receipt/time, client and relevant permissions; alarm settings alone do not demonstrate delivery.

Send the [results form](student-trial-results.md) privately to Khurram with **Mac acceptance + outside-student trial** selected. Include login/Keychain behavior, checks, feedback, assistance and cleanup. Keep the workspace until trial events have been removed through reviewed Sync.
