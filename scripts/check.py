"""Run the same review gates locally and in CI; stop at the first failure.

Tools run through this interpreter (``python -m ...``), so a plain virtual
environment, ``uv run`` and CI all find them without PATH changes. Git steps are
skipped when the folder is not a checkout (for example a downloaded ZIP).
"""

import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def find_uv(root: Path = ROOT) -> str | None:
    """Prefer uv on PATH, then the copy automatic setup installs in the project."""
    found = shutil.which("uv")
    if found:
        return found
    local = root / ".setup-venv" / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv")
    return str(local) if local.is_file() else None


def build_commands(root: Path = ROOT, uv: str | None = None) -> list[list[str]]:
    commands = [
        # Coverage (line + branch, with the floor from pyproject.toml) is measured on this same run.
        [sys.executable, "-m", "pytest", "-q", "--cov"],
        [sys.executable, "-m", "ruff", "check"],
        [sys.executable, "-m", "ruff", "format", "--check"],
        [sys.executable, "-m", "ty", "check", "--python", sys.prefix],
    ]
    if uv:
        commands.append([uv, "lock", "--check"])
    if (root / ".git").exists() and shutil.which("git"):
        commands += [
            ["git", "diff", "--check", "HEAD"],
            ["git", "show", "--format=", "--check", "HEAD"],
        ]
    else:
        print("Skipping Git whitespace checks: this folder is not a Git checkout.", flush=True)
    return commands


def main() -> int:
    for command in build_commands(ROOT, find_uv()):
        print("Checking: " + " ".join(command), flush=True)
        try:
            result = subprocess.run(command, cwd=ROOT, check=False)
        except OSError as error:
            print(f"Could not run {command[0]}: {error}", file=sys.stderr)
            return 1
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
