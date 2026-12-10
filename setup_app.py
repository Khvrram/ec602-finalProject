"""One-command, Python-only installation. Compatible with bootstrap Python 3.9+."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
UV_VERSION = "0.12.10"


def python_path(environment: Path) -> Path:
    return environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def run(command: list[str], environment: dict[str, str], timeout: int = 1200) -> None:
    """Use argument arrays, checked return codes, and a finite install timeout."""
    subprocess.run(command, cwd=ROOT, env=environment, check=True, timeout=timeout)


def build_environment(check_build: bool = True) -> dict[str, str]:
    environment = dict(os.environ)
    # A shell's active environment must not redirect this project's installation.
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONPATH", "PYTHONHOME"):
        environment.pop(key, None)
    environment["PYTHONUTF8"] = "1"
    if check_build and sys.platform == "darwin" and platform.machine() == "x86_64":
        brew = shutil.which("brew")
        if not brew or not shutil.which("rustc") or not shutil.which("pkg-config"):
            raise ValueError("Intel Mac needs Apple's Command Line Tools and Homebrew packages: brew install openssl@3 rust pkgconf. See docs/installation.md, then rerun this command.")
        result = subprocess.run([brew, "--prefix", "openssl@3"], check=True, capture_output=True,
                                text=True, timeout=30, env=environment)
        prefix = Path(result.stdout.strip())
        if not (prefix / "include/openssl/ssl.h").is_file():
            raise ValueError("Intel Mac OpenSSL headers are missing; run brew install openssl@3, then retry.")
        environment["OPENSSL_DIR"] = str(prefix)
    return environment


def install(environment: dict[str, str]) -> Path:
    """Keep the bootstrap tool separate from the app and all global packages."""
    bootstrap = ROOT / ".setup-venv"
    python = python_path(bootstrap)
    if not python.is_file():
        venv.EnvBuilder(with_pip=True).create(bootstrap)
    run([str(python), "-m", "ensurepip", "--upgrade"], environment)
    run([str(python), "-m", "pip", "--isolated", "install", "--disable-pip-version-check",
         "--index-url", "https://pypi.org/simple", "uv==" + UV_VERSION], environment)
    uv = bootstrap / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv")
    run([str(uv), "sync", "--locked", "--python", "3.13"], environment)
    return python_path(ROOT / ".venv")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install-only", action="store_true", help="Install without opening guided setup")
    mode.add_argument("--launch", action="store_true", help="Open the installed app without reinstalling or forcing setup")
    parser.add_argument("--simulate", action="store_true", help="Practice with a local fake calendar")
    parser.add_argument("--plain", action="store_true", help="Use numbered prompts instead of the interactive interface")
    parser.add_argument("--data-dir", type=Path, help="Use a separate workspace (for example a student trial)")
    parser.add_argument("--clear-through", metavar="YYYY-MM-DD", help="With --launch, preview and confirm clearing app-created calendar events")
    args = parser.parse_args()
    if args.clear_through and not args.launch:
        parser.error("Use --launch with --clear-through; connect the app before clearing a calendar")
    try:
        if sys.platform not in ("win32", "darwin"):
            raise ValueError("This app supports Windows and macOS only.")
        if sys.version_info < (3, 9):
            raise ValueError("Install Python 3.9 or newer to start setup. The app's Python 3.13 is installed automatically.")
        if not all((ROOT / name).is_file() for name in ("pyproject.toml", "uv.lock")):
            raise ValueError("Extract the whole project ZIP or clone the repository before running setup.")
        environment = build_environment(check_build=not args.launch)
        python = python_path(ROOT / ".venv") if args.launch else install(environment)
        if args.install_only:
            print("Installation complete. Run this setup command again for guided setup, or add --launch to open the app.")
            return 0
        if not python.is_file():
            raise ValueError("Run setup without --launch to install the application first.")
        command = [str(python), "-m", "syllabus_app.terminal"]
        if not args.launch:
            command.append("--setup")
        if args.simulate:
            command.append("--simulate")
        if args.plain:
            command.append("--plain")
        if args.data_dir:
            command.extend(["--data-dir", str(args.data_dir.expanduser().resolve())])
        if args.clear_through:
            command.extend(["--clear-through", args.clear_through])
        # The interactive application has no install timeout and may remain open.
        return subprocess.run(command, cwd=ROOT, env=environment, check=False).returncode
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"Setup stopped: {error}\nFix the reported step and rerun the same command. Saved coursework is retained.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Setup interrupted. Rerun the same command to continue; saved coursework is retained.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
