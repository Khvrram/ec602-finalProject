# Install on Windows or macOS

## Prerequisites

This is the one place that states what you need before setup; other pages link here.

- **Computer:** Windows 11 x64, or macOS 15+ on native Apple Silicon or Intel.
- **Python 3.9 or newer** to start setup. The installer then supplies the app's own
  Python 3.13, so you do not install that yourself. Check with `py --version`
  (Windows) or `python3 --version` (Mac); if it is missing, install
  [Python](https://www.python.org/downloads/).
- **Internet access, a few minutes and about 2 GB of free disk space** while setup runs.
- **Intel Macs only:** the [extra build tools](#additional-intel-mac-prerequisites) below.

## Automatic setup (recommended)

1. Download/extract the [repository ZIP](https://github.com/Khvrram/ec602-finalProject/archive/refs/heads/main.zip) or clone it.
2. Meet the [prerequisites](#prerequisites) above.
3. From the project folder, run:

   ```text
   # Windows
   py setup_app.py
   # macOS
   python3 setup_app.py
   ```

Setup needs internet access, installs isolated tools/dependencies and opens the
Google/course wizard. It leaves global packages and PATH alone. Skip Google until
credentials are ready; rerun a failed installation without losing coursework.
After updating the project, rerun setup once to install new dependencies; saved
work stays in its existing workspace.

| Option | Use |
| --- | --- |
| `--launch` | Reopen without reinstalling |
| `--install-only` | Install without the wizard |
| `--plain` | Use numbered prompts instead of the interactive interface |
| `--simulate` | Practice without Google, in its own `practice` folder (never your real workspace) |
| `--data-dir "folder"` | Keep saved work in a folder you choose (for example a trial) |

Add the same `--simulate` and `--data-dir` options when reopening with `--launch`. See
[Run after installation](../USER_MANUAL.md#run-after-installation).

## Additional Intel Mac prerequisites

Intel Macs build the `cryptography` package from source (Apple Silicon and Windows
download a ready-made file). Install these once, in a native terminal (Apple
Silicon should not use Rosetta):

```sh
xcode-select --install
HOMEBREW_NO_INSTALL_UPGRADE=1 brew install openssl@3 pkgconf
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
```

[Homebrew](https://brew.sh/) must already be installed. Install Rust with rustup,
not `brew install rust`: Homebrew no longer ships Intel binaries, so that command
compiles Rust itself and can take over 20 minutes.
`HOMEBREW_NO_INSTALL_UPGRADE=1` stops Homebrew from rebuilding tools you already have.
Setup finds a rustup-installed Rust even if the terminal has not loaded it yet, and
names anything still missing. The package build then takes a few minutes.

## Installation problems

Setup stops with a message naming the failed step and likely causes. Common fixes:

| Symptom | Fix |
| --- | --- |
| Windows: "Python was not found; run without arguments to install from the Microsoft Store" | That is a Store shortcut, not Python. Install Python from [python.org](https://www.python.org/downloads/), then use `py setup_app.py`. Optionally turn off **python.exe** under Settings > Apps > Advanced app settings > App execution aliases. |
| `py` is not recognized | `py` is the Python launcher that python.org's installer adds. Reinstall Python with "py launcher" ticked, or use `python setup_app.py` if `python --version` works. |
| macOS: `python3` asks to install developer tools | Accept the prompt (Apple's Command Line Tools), wait for it to finish, then rerun. |
| Download fails or times out, or a proxy/campus network blocks `pypi.org`, `files.pythonhosted.org` or `github.com` | Setup downloads packages and, if Python 3.13 is missing, Python itself (from GitHub). The failure is printed as "Setup stopped: ... failed (exit code N)" followed by a list of common causes. Try another network or VPN setting, set `HTTPS_PROXY` for your proxy, or install [Python 3.13](https://www.python.org/downloads/) first so nothing large is fetched from GitHub. |
| Windows SmartScreen or antivirus blocks `python.exe` or `uv.exe` | Choose **More info > Run anyway** or allow the project folder in your antivirus, then rerun. |
| Failure at "preparing the setup environment", or a very long folder path | Windows installs fail past roughly 130 characters of folder path. Move the project to a short folder such as `C:\syllabus` and rerun. |
| Disk full | Free about 2 GB (OCR models and libraries are large). |
| Half-finished setup | Rerun the same command; an incomplete `.setup-venv` folder is rebuilt automatically. |

Rerunning setup is safe and keeps saved coursework. Report anything else with the
exact message, your OS and `py --version` / `python3 --version`.

## Uninstall

The app is self-contained, so removal is deleting what it created. Do these in order:

1. **Optional: remove calendar events.** Deleting the app does not delete Google
   events. Use [Clear app events through date](../USER_MANUAL.md#clear-older-calendar-events)
   (or Sync deletions) first.
2. **Disconnect Google** in the app (**Google Calendar / connections**), then
   optionally revoke access at
   [myaccount.google.com/connections](https://myaccount.google.com/connections).
3. **Delete the saved login** if Disconnect was not possible. The credential service
   name is `SyllabusCalendar.GoogleProof` (the name dates from an early prototype):
   - Windows: open **Credential Manager > Windows Credentials** and remove each
     generic credential whose name ends in `@SyllabusCalendar.GoogleProof`. From
     PowerShell, `cmdkey /list | Select-String SyllabusCalendar` shows them and
     `cmdkey /delete:"<name>"` removes one.
   - macOS: open **Keychain Access**, search `SyllabusCalendar.GoogleProof` and delete
     each "application password" item, or run
     `security delete-generic-password -s SyllabusCalendar.GoogleProof` until it
     reports that nothing was found.
4. **Optional: free shared tool storage.** Setup's `uv` may have downloaded Python
   3.13 and cached packages outside the project. While the project folder still
   exists, run `.setup-venv/Scripts/uv.exe python dir` and `... cache dir`
   (Mac: `./.setup-venv/bin/uv python dir` and `... cache dir`) to see the locations;
   `uv cache clean` empties the cache. Delete the Python folder only if no other
   project uses it. Typical locations are `%APPDATA%\uv` and `%LOCALAPPDATA%\uv` on
   Windows and `~/.local/share/uv` and `~/Library/Caches/uv` on macOS.
5. **Delete saved coursework** if you no longer need it (it holds private
   coursework): `%LOCALAPPDATA%\SyllabusCalendar` on Windows,
   `~/Library/Application Support/SyllabusCalendar` on macOS (practice mode's `practice` folder is inside it), and
   any folder you passed as `--data-dir`.
6. **Delete the project folder.** It contains `.venv` (about 350 MB),
   `.setup-venv` (about 55 MB) and `syllabus_calendar.egg-info`.

## Reference: other installation routes

### Development install

After auto setup, use `.setup-venv/Scripts/uv.exe` (Windows) or
`./.setup-venv/bin/uv` (Mac) wherever a command below says `uv`.
Alternatively, install [uv](https://docs.astral.sh/uv/getting-started/installation/).
Automatic setup leaves out the development tools (pytest, ruff, ty), and running `setup_app.py` again (without
`--launch`) removes them again; this adds them:

```text
uv sync --locked --python 3.13
uv run --locked syllabus-calendar
```

For manual Intel builds, first run `export OPENSSL_DIR="$(brew --prefix openssl@3)"`
and make sure `rustc` is on your PATH. See [cryptography's build guide](https://cryptography.io/en/latest/installation/#building-cryptography-on-macos).
[CONTRIBUTING.md](../CONTRIBUTING.md) covers tests and review.

<details>
<summary>Install a non-editable package</summary>

From the checkout, using the `uv` command above:

```text
uv export --locked --no-dev --no-emit-project --no-hashes --output-file locked-requirements.txt
uv venv --python 3.13 .trial-venv
```

Windows:

```powershell
uv pip install --python .trial-venv/Scripts/python.exe --constraint locked-requirements.txt .
.trial-venv/Scripts/syllabus-calendar.exe --data-dir "student trial"
```

macOS:

```sh
uv pip install --python .trial-venv/bin/python --constraint locked-requirements.txt .
.trial-venv/bin/syllabus-calendar --data-dir "student trial"
```

</details>
