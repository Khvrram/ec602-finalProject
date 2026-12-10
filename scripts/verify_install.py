"""Build and exercise a non-editable install outside the checkout, without accounts."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    local_uv = ROOT / ".setup-venv" / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv")
    uv = str(local_uv) if local_uv.is_file() else shutil.which("uv")
    if not uv:
        raise ValueError("Run setup_app.py or install uv before verifying installation")
    with TemporaryDirectory(prefix="syllabus-install-") as temporary:
        directory = Path(temporary)
        environment = directory / "venv"
        python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        constraints = directory / "locked.txt"
        commands = [
            [
                uv,
                "export",
                "--locked",
                "--no-dev",
                "--no-emit-project",
                "--no-hashes",
                "--output-file",
                str(constraints),
            ],
            [uv, "build", "--wheel", "--out-dir", str(directory / "dist")],
            [uv, "venv", "--python", sys.executable, str(environment)],
        ]
        for command in commands:
            subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        wheels = list((directory / "dist").glob("*.whl"))
        if len(wheels) != 1:
            raise ValueError("Expected one built application wheel")
        subprocess.run(
            [
                uv,
                "pip",
                "install",
                "--python",
                str(python),
                "--constraint",
                str(constraints),
                str(wheels[0]),
            ],
            cwd=directory,
            check=True,
        )
        # -I ignores the checkout and PYTHONPATH: imports must come from the wheel.
        subprocess.run(
            [
                str(python),
                "-I",
                str(ROOT / "scripts/installation_probe.py"),
                str(directory / "student workspace caf\u00e9"),
            ],
            cwd=directory,
            check=True,
            env={**os.environ, "PYTHONUTF8": "1"},
        )
    print("PASS clean locked wheel install, installed CLI, real OCR and saved workflow")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
