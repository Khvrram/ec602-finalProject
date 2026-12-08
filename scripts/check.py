"""Run the same review gates locally and in CI; stop at the first failure."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    commands = [
        [sys.executable, "-m", "pytest", "-q"],
        ["ty", "check"],
        ["git", "diff", "--check", "HEAD"],
        ["git", "show", "--format=", "--check", "HEAD"],
    ]
    for command in commands:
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
