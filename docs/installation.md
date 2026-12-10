# Install on Windows or macOS

Use Windows 11 x64 or macOS 15+ (Apple Silicon or Intel). These are the validation
targets; native Mac login and notification acceptance is still pending in
[#7](https://github.com/Khvrram/ec602-finalProject/issues/7).
Use **Python 3.13** on all three targets. The repository selects it automatically;
`uv` can download it. Windows is also checked with Python 3.14.

## Automatic setup (recommended)

Download **Code > Download ZIP** from the [repository](https://github.com/Khvrram/ec602-finalProject)
and extract the entire folder, or clone it with Git. Open a terminal in that folder.
Install [Python](https://www.python.org/downloads/) if `py --version` (Windows) or
`python3 --version` (macOS) is unavailable. Any Python 3.9+ can start this Python-only
bootstrap; the application runs on its separately installed Python 3.13.
Intel Macs need the [build prerequisites](#additional-intel-mac-prerequisites) first.

Windows PowerShell:

```powershell
py setup_app.py
```

macOS Terminal:

```sh
python3 setup_app.py
```

Setup creates `.setup-venv` for pinned uv tooling and `.venv` for locked application
dependencies. It obtains Python 3.13 if needed, then opens guided Google/calendar
and course setup. It does not change global packages or PATH. Internet access is
required for the first install. If interrupted or a download fails, fix the reported
step and run the same command again; local coursework is retained.

Google Cloud Desktop credentials and browser consent still require you. During
setup, choose **no** to connect later, or enter your existing credentials JSON path
in Connections. Primary Google Calendar works. No events are sent during setup.

Add `--launch` to reopen without reinstalling, `--install-only` to install without
opening the wizard, or `--simulate --data-dir "practice workspace"` for an isolated
practice run. The wizard is also available as `syllabus-calendar --setup` in an
installed environment. Keep the same folder and workspace when reopening.

The automatic installer uses [uv's PyPI distribution](https://docs.astral.sh/uv/getting-started/installation/#pypi)
and [managed Python downloads](https://docs.astral.sh/uv/guides/install-python/).
It cannot install Apple's Command Line Tools/Homebrew for you. On Intel, it checks
Rust/pkg-config/OpenSSL and sets the build's OpenSSL location automatically.

Advanced examples below use `uv`. If you used automatic setup without installing
uv globally, replace `uv` with `.setup-venv/Scripts/uv.exe` on Windows or
`./.setup-venv/bin/uv` on macOS. Both invoke the same pinned tool.

## Manual alternative: get Git and uv

On **Windows**, install [Git for Windows](https://git-scm.com/downloads/win) if
missing. In PowerShell, uv's documented WinGet option is:

```powershell
winget install --id=astral-sh.uv -e
```

On **macOS**, run `git --version`; if missing, run `xcode-select --install` and
finish Apple's Command Line Tools installer. Install uv with its official installer:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

If Homebrew is already installed, `brew install uv` is an alternative. Reopen
your terminal after installation, then check `git --version` and `uv --version`.
See [uv's official installation page](https://docs.astral.sh/uv/getting-started/installation/)
for other methods. You do not need to install/activate Python separately for the
locked development install below; uv can obtain Python 3.13.

## Get the application

From a folder where you want a fresh checkout:

```text
git clone https://github.com/Khvrram/ec602-finalProject.git
cd ec602-finalProject
```

## Additional Intel Mac prerequisites

Intel Macs use ONNX Runtime 1.23.2 with Python 3.13 because the newer runtime has
no Intel Mac wheel. Python 3.14 is not an Intel Mac install option for this lock.
The current `cryptography` dependency must compile on Intel; Windows and Apple
Silicon use its published wheels. Do not substitute an older vulnerable wheel.
These are third-party dependency build tools; the application code is Python.

Install Apple's Command Line Tools with `xcode-select --install` if missing,
and install [Homebrew](https://brew.sh/) if missing. In a native Intel terminal:

```sh
brew install openssl@3 rust pkgconf
export OPENSSL_DIR="$(brew --prefix openssl@3)"
```

Keep that terminal open for installation. This follows
[cryptography's macOS build instructions](https://cryptography.io/en/latest/installation/#building-cryptography-on-macos).
Compilation needs an internet connection and can take several minutes. Apple
Silicon should use native ARM Python, not an Intel interpreter under Rosetta.
macOS 15 is the minimum target for the locked OpenCV wheels.

## Locked development install

From the repository directory, on either OS:

```text
uv sync --locked --python 3.13
uv run --locked syllabus-calendar
```

For an isolated practice workspace, add `--data-dir "student trial"`. Add
`--simulate` to practice without Google; simulation cannot send notifications.
Follow [Google setup](google-calendar.md) for the app's own authorization.

## Non-editable install using uv pip

This alternative installs the package into a separate environment. Run the
Intel prerequisites first when applicable. Keep the exported constraints beside
the checkout; they are generated from the committed lockfile.

```text
uv export --locked --no-dev --no-emit-project --no-hashes --output-file locked-requirements.txt
uv venv --python 3.13 .trial-venv
```

Windows PowerShell:

```powershell
uv pip install --python .trial-venv/Scripts/python.exe --constraint locked-requirements.txt .
.trial-venv/Scripts/syllabus-calendar.exe --data-dir "student trial"
```

macOS Terminal:

```sh
uv pip install --python .trial-venv/bin/python --constraint locked-requirements.txt .
.trial-venv/bin/syllabus-calendar --data-dir "student trial"
```

To verify packaging and real OCR automatically, use the development install and
run `uv run --locked --no-sync python scripts/verify_install.py`. It builds a
wheel, installs locked runtime dependencies in a temporary environment, invokes
the installed CLI outside the checkout, and reads a generated image-only PDF
through the actual OCR models. It uses a simulated calendar and no credentials.
The full ordinary suite is `uv run --locked --no-sync python scripts/check.py`.

Keep credentials outside Git as described in Google setup. Quit before backing
up a workspace. Removing a workspace does not remove its Google events: clean
up the trial's events through reviewed Sync before discarding its local data.
