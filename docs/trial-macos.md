# Mac student trial

For a student who did not implement the app, on a real Mac running **macOS 15+
with Apple Silicon or Intel**. Allow about an hour for the guided test and
reminder wait, plus installation time (Intel builds can take longer). A combined
session can supply native Mac evidence for #7 and outside-student feedback for
#8; neither ticket closes until the observations and any necessary retests exist.

## Before starting

Ask Khurram for the reviewed revision, your Mac Desktop client JSON
(`google-desktop-macos.json`), and confirmation that your Google account is
invited. Send your account email privately for that invitation. Use your own
Google calendar; your primary calendar is fine. You do not need to create a
Google Cloud project or share your password/tokens.

For the native source-file check, also obtain the three supplied course PDFs
privately: `ec602_syl.pdf`, `course2.pdf`, `course-information-f26(1).pdf`.
Keep their names unchanged. If these files or account access are missing, report
that before the session; a text-only/simulated run cannot fill the missing evidence.

## 1. Install

Use **macOS 15+ with native Apple Silicon or Intel** and a fresh repository folder. Install Python 3.9+ if
`python3 --version` is unavailable. Download and extract the project ZIP or
clone the repository at the reviewed revision Khurram provides. If using Git,
record `git rev-parse HEAD`; for a ZIP, record the exact revision supplied.

Mac users: check About This Mac for the OS/chip. Use a native terminal, not
Rosetta on Apple Silicon. Intel users must first complete the
[Intel build prerequisites](installation.md#additional-intel-mac-prerequisites).

From the project folder, run:

```text
python3 setup_app.py --data-dir "output/student trial mac"
```

This installs the app and opens guided Google/course setup. Choose **no** for
Google if the client file is not ready; use Connections later. If creating a
course in the wizard, call it `TRIAL 101`. Record each confusing prompt or error.
Rerun the same command if installation was interrupted; it preserves saved work.

Record platform details with:

```text
./.setup-venv/bin/uv run --locked --no-sync python -c "import platform; print(platform.platform(), platform.machine(), platform.python_version())"
```

The `uv` commands below use the installer's isolated tool; no global uv installation
or environment activation is needed. If using a ZIP, the Git checks in
`scripts/check.py` need a Git checkout; report that limitation instead of claiming
that check passed.

## 2. Native installation and source checks

From the repository, run:

```sh
./.setup-venv/bin/uv run --locked --no-sync python scripts/check.py
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_install.py
```

Save the exit/result and final PASS lines or the exact error. The second command
builds a fresh package, runs real OCR on a synthetic scan and checks the installed
terminal. It uses no Google account and may need several minutes.

If the original PDFs are in Downloads, run the following; otherwise replace each
path with its actual location:

```sh
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_samples.py "$HOME/Downloads/ec602_syl.pdf" "$HOME/Downloads/course2.pdf" "$HOME/Downloads/course-information-f26(1).pdf"
./.setup-venv/bin/uv run --locked --no-sync python scripts/verify_local_workflow.py "$HOME/Downloads/ec602_syl.pdf" "$HOME/Downloads/course2.pdf" "$HOME/Downloads/course-information-f26(1).pdf"
```

These read the real sources and use temporary local databases, not Google. Check
the reported results against the documents: the two EC602 versions retain two
exams; EC719 retains three undated work items. Record missing files, changed
fingerprints or failures as such. Do not send raw PDFs to a public issue.

## 3. Put the Google client file in place

In Finder, choose **Go > Go to Folder**, enter
`~/Library/Application Support`, then create `SyllabusCalendar` and its
`credentials` subfolder if needed. Put `google-desktop-macos.json` inside it.
The complete location is:

```text
~/Library/Application Support/SyllabusCalendar/credentials/google-desktop-macos.json
```

This JSON identifies the app; you will authorize your own account in Google's
browser window. Do not edit its contents or upload it with your results.

## 4. Do the student workflow

Launch from the repository:

```sh
python3 setup_app.py --launch --data-dir "output/student trial mac"
```

Follow the shared [student task checklist](student-trial.md#student-tasks), using
this same command whenever it asks you to restart. Try the tasks yourself first;
use the [user manual](../USER_MANUAL.md) when needed and record where you needed help.

When connecting, use **Connections > Sign in or reconnect**, accept the default
client path, sign into your invited Google account and grant both Calendar
permissions. Choose your primary or another writable calendar. After this first
successful login, use **Connections > Use saved login / choose calendar** at
the restart in checklist step 8:
record whether saved authorization works through macOS Keychain, any Keychain
prompt and any repeat-consent/error. Never copy a token out of Keychain.

For the reminder, quit the app before the alarm time, keep Google Calendar open
in your Mac's browser with **Alerts** selected, and keep the Mac awake. Record the
actual notification and its time; screenshots of reminder settings alone do not
count. If using desktop notifications, also record browser/OS permission and
Focus settings. Name the client you actually used; browser evidence does not
claim a native calendar app was tested.

## 5. Return the results

Copy the [results form](student-trial-results.md) into an email or document and
select **Mac acceptance + outside-student trial**. Include the installation/OCR/source
results, login and saved-login behavior, expected/observed reminder times, cleanup outcome, and your
honest feedback. Send it privately to Khurram; he will redact and attach evidence
to the tickets. You do not need to give a positive review.

If anything fails, record the first failure and ask for help; do not keep guessing
or delete the workspace while trial events remain in Google. Follow the checklist's
cleanup before disconnecting. A Windows student can provide additional usability
feedback, but their session cannot replace this Mac evidence.
