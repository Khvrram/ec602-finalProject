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
# Deep files inside onnxruntime make Windows installs fail beyond roughly this length.
MAX_WINDOWS_PATH = 130
INTEL_BREW = "HOMEBREW_NO_INSTALL_UPGRADE=1 brew install"
RUSTUP = "curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh"


class SetupError(ValueError):
    """A failure whose message already says what to do next."""

    def __init__(self, message: str, retry: bool = True) -> None:
        super().__init__(message)
        self.retry = retry


def python_path(environment: Path) -> Path:
    return environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def cargo_bin() -> Path:
    return Path.home() / ".cargo" / "bin"


def explain_failure(step: str, error: Exception) -> str:
    """Name the failed step and the usual causes instead of echoing a command line."""
    if isinstance(error, subprocess.TimeoutExpired):
        what = f"{step} did not finish within {int(error.timeout // 60)} minutes."
    else:
        code = getattr(error, "returncode", "unknown")
        what = f"{step} failed (exit code {code}). The tool's own message is printed above."
    return (
        f"{what}\nCommon causes:\n"
        "  - No internet connection, or a proxy, VPN or firewall blocking pypi.org and files.pythonhosted.org.\n"
        "    Check the connection; if your network needs a proxy or mirror, set HTTPS_PROXY or your pip/uv settings.\n"
        "  - Antivirus or SmartScreen blocking the download or install. Allow this folder, then retry.\n"
        "  - Less than about 2 GB of free disk space.\n"
        f"  - On Windows, a project folder path longer than about {MAX_WINDOWS_PATH} characters "
        "(yours is " + str(len(str(ROOT))) + "). Move the folder somewhere short, such as C:\\syllabus."
    )


def run(command: list[str], environment: dict[str, str], timeout: int = 1200, step: str = "A setup step") -> None:
    """Use argument arrays, checked return codes, and a finite install timeout."""
    try:
        subprocess.run(command, cwd=ROOT, env=environment, check=True, timeout=timeout)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
        raise SetupError(explain_failure(step, error)) from None


def working_pip(python: Path, environment: dict[str, str]) -> bool:
    """A half-created bootstrap environment has python but no usable pip."""
    try:
        result = subprocess.run(
            [str(python), "-m", "pip", "--version"],
            cwd=ROOT,
            env=environment,
            capture_output=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def find_rustc(environment: dict[str, str]) -> str | None:
    """Accept Homebrew's rust or a rustup install, which is usually not on PATH until the next shell."""
    found = shutil.which("rustc", path=environment.get("PATH"))
    if found:
        return found
    candidate = cargo_bin() / "rustc"
    return str(candidate) if candidate.is_file() else None


def check_intel_prerequisites(environment: dict[str, str]) -> None:
    """Intel Macs build cryptography from source; list exactly what is missing."""
    brew = shutil.which("brew", path=environment.get("PATH"))
    missing = []
    if not brew:
        missing.append(f"Homebrew: install it from https://brew.sh, then run {INTEL_BREW} openssl@3 pkgconf")
    elif not shutil.which("pkg-config", path=environment.get("PATH")):
        missing.append(f"pkg-config: {INTEL_BREW} pkgconf")
    rustc = find_rustc(environment)
    if not rustc:
        missing.append(
            f"Rust: install it with rustup ({RUSTUP}). Do not use 'brew install rust': Homebrew has "
            "no Intel binaries, so that compiles Rust for 20+ minutes"
        )
    prefix = None
    if brew:
        try:
            result = subprocess.run(
                [brew, "--prefix", "openssl@3"], check=True, capture_output=True, text=True, timeout=30, env=environment
            )
            prefix = Path(result.stdout.strip())
        except (OSError, subprocess.SubprocessError):
            prefix = None
        if not prefix or not (prefix / "include/openssl/ssl.h").is_file():
            missing.append(f"OpenSSL headers: {INTEL_BREW} openssl@3")
            prefix = None
    if missing:
        raise SetupError(
            "Intel Macs build one dependency from source and need Apple's Command Line Tools "
            "(xcode-select --install) plus:\n  - "
            + "\n  - ".join(missing)
            + "\nSee docs/installation.md, then rerun this command."
        )
    if rustc and Path(rustc).parent == cargo_bin():
        environment["PATH"] = str(cargo_bin()) + os.pathsep + environment.get("PATH", "")
    if prefix:
        environment["OPENSSL_DIR"] = str(prefix)


def build_environment(check_build: bool = True) -> dict[str, str]:
    environment = dict(os.environ)
    # A shell's active environment must not redirect this project's installation.
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONPATH", "PYTHONHOME"):
        environment.pop(key, None)
    environment["PYTHONUTF8"] = "1"
    if check_build and sys.platform == "darwin" and platform.machine() == "x86_64":
        check_intel_prerequisites(environment)
    return environment


def path_warning(root: Path, windows: bool) -> str | None:
    if not windows or len(str(root)) <= MAX_WINDOWS_PATH:
        return None
    return (
        f"Warning: this folder's path is {len(str(root))} characters long. Installation can fail beyond about "
        f"{MAX_WINDOWS_PATH}. If it does, move the folder somewhere short, such as C:\\syllabus."
    )


def install(environment: dict[str, str]) -> Path:
    """Keep the bootstrap tool separate from the app and all global packages."""
    warning = path_warning(ROOT, os.name == "nt")
    if warning:
        print(warning, file=sys.stderr)
    bootstrap = ROOT / ".setup-venv"
    python = python_path(bootstrap)
    if python.exists() and not working_pip(python, environment):
        print("Rebuilding an incomplete setup environment (.setup-venv)...")
        try:
            shutil.rmtree(bootstrap)
        except OSError as error:
            raise SetupError(
                f"Could not remove the incomplete .setup-venv folder ({error}). "
                "Close programs using it, delete the folder, then rerun this command."
            ) from None
    if not python.is_file():
        print("Step 1 of 3: preparing the setup environment...", flush=True)
        try:
            # Symlink on macOS: a copied interpreter from a relocatable build (uv's or Homebrew's
            # Python) cannot find its library and aborts. `python -m venv` makes the same choice.
            venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(bootstrap)
        except subprocess.CalledProcessError as error:
            raise SetupError(explain_failure("Creating the setup environment", error)) from None
    # No --isolated or fixed index: honour the student's pip.ini, proxy or mirror settings.
    print("Step 2 of 3: installing the installer tool (needs internet access)...", flush=True)
    run(
        [str(python), "-m", "pip", "install", "--disable-pip-version-check", "--quiet", "uv==" + UV_VERSION],
        environment,
        step="Installing the installer tool (pip install uv)",
    )
    uv = bootstrap / ("Scripts/uv.exe" if os.name == "nt" else "bin/uv")
    print("Step 3 of 3: installing Python 3.13 and the app's packages. This can take several minutes...", flush=True)
    # Students do not need the development tools (--no-dev); contributors run `uv sync --locked`.
    run(
        [str(uv), "sync", "--locked", "--no-dev", "--quiet", "--python", "3.13"],
        environment,
        step="Installing the app's packages (uv sync)",
    )
    return python_path(ROOT / ".venv")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--install-only", action="store_true", help="Install without opening guided setup")
    mode.add_argument(
        "--launch", action="store_true", help="Open the installed app without reinstalling or forcing setup"
    )
    parser.add_argument(
        "--simulate", action="store_true", help="Practice with a local fake calendar in a separate practice folder"
    )
    parser.add_argument(
        "--plain", action="store_true", help="Use numbered prompts instead of the interactive interface"
    )
    parser.add_argument("--data-dir", type=Path, help="Use a separate workspace (for example a student trial)")
    parser.add_argument(
        "--clear-through",
        metavar="YYYY-MM-DD",
        help="With --launch, preview and confirm clearing app-created calendar events",
    )
    args = parser.parse_args()
    if args.clear_through and not args.launch:
        parser.error("Use --launch with --clear-through; connect the app before clearing a calendar")
    try:
        if sys.platform not in ("win32", "darwin"):
            raise SetupError("This app supports Windows and macOS only.", retry=False)
        if sys.version_info < (3, 9):
            raise SetupError(
                "Install Python 3.9 or newer to start setup. The app's Python 3.13 is installed automatically.",
                retry=False,
            )
        if not all((ROOT / name).is_file() for name in ("pyproject.toml", "uv.lock")):
            raise SetupError("Extract the whole project ZIP or clone the repository before running setup.", retry=False)
        environment = build_environment(check_build=not args.launch)
        python = python_path(ROOT / ".venv") if args.launch else install(environment)
        if args.install_only:
            print(
                "Installation complete. Run this setup command again for guided setup, or add --launch to open the app."
            )
            return 0
        if not python.is_file():
            raise SetupError(
                "The app is not installed yet. Run the same command without --launch to install it "
                "first, for example: py setup_app.py (Windows) or python3 setup_app.py (Mac).",
                retry=False,
            )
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
    except SetupError as error:
        tail = (
            "\nFix the reported step and rerun the same command. Saved coursework is retained." if error.retry else ""
        )
        print(f"Setup stopped: {error}{tail}", file=sys.stderr)
        return 1
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(
            f"Setup stopped: {error}\nFix the reported step and rerun the same command. Saved coursework is retained.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        print("Setup interrupted. Rerun the same command to continue; saved coursework is retained.")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
