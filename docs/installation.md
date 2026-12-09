# Install on Windows or macOS

Use Windows 11 x64 or macOS 15+ (Apple Silicon or Intel). These are the validation
targets; native Mac login and notification acceptance is still pending in
[#7](https://github.com/Khvrram/ec602-finalProject/issues/7).
Use **Python 3.13** on all three targets. The repository selects it automatically;
`uv` can download it. Windows is also checked with Python 3.14.

## Get Git and uv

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
