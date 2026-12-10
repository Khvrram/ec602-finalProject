# Mac student trial

Use macOS 15+ on native Apple Silicon or Intel. Complete the shared workflow and
native checks below to supply Mac acceptance and outside-student feedback.

## Start

Ask Khurram for the reviewed revision, Google test-user invitation and
`google-desktop-macos.json`. Record the revision and OS/chip. Install Python if
needed ([installation](installation.md)); Intel also requires
[build tools](installation.md#additional-intel-mac-prerequisites).
Use native Apple Silicon, not Rosetta.

From the project folder:

```sh
python3 setup_app.py --data-dir "output/student trial mac"
```

Follow setup and [Google connection](google-calendar.md#connect) with your own
account. Reopen using the same workspace:

```sh
python3 setup_app.py --launch --data-dir "output/student trial mac"
```

Complete the [student tasks and class checks](student-trial.md#student-tasks).
Record Keychain/saved-login behavior and actual closed-terminal reminder receipt.
Send the [results form](student-trial-results.md) privately; keep the workspace until
reviewed Sync has removed all trial events.

## Native checks

Run and retain results/errors. The gate skips its Git steps in a ZIP download.
`uv sync --locked` first adds the test tools that automatic setup leaves out.

```sh
./.setup-venv/bin/uv sync --locked
./.setup-venv/bin/uv run --locked --no-sync python -c "import platform; print(platform.platform(), platform.machine(), platform.python_version())"
./.setup-venv/bin/uv run --locked --no-sync python scripts/check.py
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_install.py
```

The installation check exercises real OCR without Google. For original-source
acceptance, obtain the PDFs privately and run the commands below. Missing evidence
is **not run**, not a pass.

<details>
<summary>Reference: original-source commands</summary>

Adjust paths; keep the registered filenames. Expected: two merged EC602 exams, the
undated EC602 final project, and three undated EC719 items.

```sh
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_samples.py "$HOME/Downloads/ec602_syl.pdf" "$HOME/Downloads/course2.pdf" "$HOME/Downloads/course-information-f26(1).pdf"
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_local_workflow.py "$HOME/Downloads/ec602_syl.pdf" "$HOME/Downloads/course2.pdf" "$HOME/Downloads/course-information-f26(1).pdf"
```

</details>
