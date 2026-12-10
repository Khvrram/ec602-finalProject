# Install on Windows or macOS

Targets: Windows 11 x64 and macOS 15+ (native Apple Silicon or Intel). The app uses Python 3.13; Windows also has a Python 3.14 CI check. Native Mac login/reminder acceptance remains open in [#7](https://github.com/Khvrram/ec602-finalProject/issues/7).

## Automatic setup (recommended)

Download and extract the [repository ZIP](https://github.com/Khvrram/ec602-finalProject/archive/refs/heads/main.zip), or clone the repository. Install [Python 3.9+](https://www.python.org/downloads/) if `py --version` (Windows) or `python3 --version` (Mac) is unavailable. Intel Macs need the prerequisites below first.

From the extracted project folder:

```text
# Windows PowerShell
py setup_app.py
# macOS Terminal
python3 setup_app.py
```

Setup installs isolated uv tooling, Python 3.13 and locked dependencies, then guides Google/calendar and course setup. First installation needs internet access. It leaves global packages and PATH alone; rerun after a failed download to resume without losing coursework. Google credentials and consent still require you; choose **no** to connect later.

| Option | Purpose |
| --- | --- |
| `--launch` | Reopen saved work without reinstalling |
| `--launch --clear-through YYYY-MM-DD` | Preview and confirm clearing older app-created events; see the [manual](../USER_MANUAL.md#clear-older-calendar-events) |
| `--install-only` | Install without opening the wizard |
| `--simulate --data-dir "practice workspace"` | Practice in a separate local workspace, without Google |

Reopen from the same folder with the same `--data-dir`, if used. The wizard is also available through `syllabus-calendar --setup`.

Advanced commands below use `uv`. After auto setup, replace that command with `.setup-venv/Scripts/uv.exe` on Windows or `./.setup-venv/bin/uv` on Mac; no global uv installation is needed.

## Additional Intel Mac prerequisites

Use a native terminal. Install Apple's Command Line Tools (`xcode-select --install`) and [Homebrew](https://brew.sh/) if missing, then:

```sh
brew install openssl@3 rust pkgconf
export OPENSSL_DIR="$(brew --prefix openssl@3)"
```

Keep that terminal open for installation. Intel uses Python 3.13, ONNX Runtime 1.23.2 and a source build of cryptography, which may take several minutes. Auto setup finds OpenSSL itself; the export is needed for manual uv builds. Apple Silicon should use native ARM Python, not Rosetta. See [cryptography's build instructions](https://cryptography.io/en/latest/installation/#building-cryptography-on-macos).

## Development install

With Git and [uv](https://docs.astral.sh/uv/getting-started/installation/) installed:

```text
git clone https://github.com/Khvrram/ec602-finalProject.git
cd ec602-finalProject
uv sync --locked --python 3.13
uv run --locked syllabus-calendar
```

[CONTRIBUTING.md](../CONTRIBUTING.md) covers tests and review.

## Install a non-editable package

From the checkout, export locked constraints and create an environment:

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

Next, follow the [user manual](../USER_MANUAL.md) and [Google setup](google-calendar.md). Quit before backing up a workspace. Clean up its Google events through reviewed Sync before discarding local data.
