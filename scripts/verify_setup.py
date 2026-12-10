"""Exercise the actual bootstrap in a fresh ZIP-like checkout, without accounts.

Set SETUP_BOOTSTRAP_PYTHON to an interpreter path (for example Python 3.9) to start
setup from that interpreter instead of the one running this script.
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with TemporaryDirectory(prefix="syllabus-setup-") as temporary:
        checkout = Path(temporary) / "downloaded app café"
        checkout.mkdir()
        for name in ("setup_app.py", "pyproject.toml", "uv.lock", "README.md"):
            shutil.copy2(ROOT / name, checkout / name)
        shutil.copytree(ROOT / "syllabus_app", checkout / "syllabus_app", ignore=shutil.ignore_patterns("__pycache__"))
        bootstrap = os.environ.get("SETUP_BOOTSTRAP_PYTHON") or sys.executable
        version = subprocess.run(
            [bootstrap, "-c", "import platform; print(platform.python_version())"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        print(f"Starting setup from Python {version}", flush=True)
        command = [bootstrap, str(checkout / "setup_app.py")]
        environment = {**os.environ, "PYTHONUTF8": "1"}
        # Fresh install with no global uv on PATH required; no Google credentials.
        subprocess.run([*command, "--install-only"], check=True, env=environment, timeout=1200)
        result = subprocess.run(
            [*command, "--simulate", "--data-dir", str(checkout / "trial workspace")],
            input="no\n1\nSETUP DEMO\nFall\n2026\nAmerica/New_York\nyes\n8\n",
            text=True,
            encoding="utf-8",
            capture_output=True,
            env=environment,
            timeout=1200,
        )
        if result.returncode or "Setup finished" not in result.stdout or "Could not" in result.stdout:
            raise RuntimeError("Guided setup failed: " + result.stdout + result.stderr)
        result = subprocess.run(
            [*command, "--launch", "--simulate", "--data-dir", str(checkout / "trial workspace")],
            input="8\n",
            text=True,
            encoding="utf-8",
            capture_output=True,
            env=environment,
            check=True,
            timeout=60,
        )
        assert "SETUP DEMO" in result.stdout and "Saved work is ready" in result.stdout
    print(
        f"PASS fresh one-command install from Python {version}, repeated setup, guided course creation and saved launch (simulation)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
