# Install on Windows or macOS

Targets: Windows 11 x64 and macOS 15+ on native Apple Silicon/Intel.
Python 3.9+ starts setup; the installer supplies the app's Python 3.13.

## Automatic setup (recommended)

1. Download/extract the [repository ZIP](https://github.com/Khvrram/ec602-finalProject/archive/refs/heads/main.zip) or clone it.
2. Install [Python](https://www.python.org/downloads/) if `py --version` (Windows)
   or `python3 --version` (Mac) is unavailable. Intel Macs also need the tools below.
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
| `--simulate --data-dir "practice workspace"` | Practice without Google |

Keep the same `--data-dir` when reopening. See [Run after installation](../USER_MANUAL.md#run-after-installation).

## Additional Intel Mac prerequisites

Install Apple's Command Line Tools (`xcode-select --install`) and
[Homebrew](https://brew.sh/), then run:

```sh
brew install openssl@3 rust pkgconf
```

Use a native terminal; Apple Silicon should not use Rosetta. Intel's cryptography
source build can take several minutes. Auto setup locates OpenSSL.

## Reference: other installation routes

### Development install

After auto setup, use `.setup-venv/Scripts/uv.exe` (Windows) or
`./.setup-venv/bin/uv` (Mac) wherever a command below says `uv`.
Alternatively, install [uv](https://docs.astral.sh/uv/getting-started/installation/):

```text
uv sync --locked --python 3.13
uv run --locked syllabus-calendar
```

For manual Intel builds, first run `export OPENSSL_DIR="$(brew --prefix openssl@3)"`.
See [cryptography's build guide](https://cryptography.io/en/latest/installation/#building-cryptography-on-macos).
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
