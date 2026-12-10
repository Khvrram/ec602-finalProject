"""The module entry point and documented commands must start in a clean process."""

import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run_module(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "syllabus_app", *args], cwd=ROOT, text=True, encoding="utf-8",
                          capture_output=True, timeout=120, env={**os.environ, "PYTHONUTF8": "1"})


def test_python_dash_m_prints_help() -> None:
    result = run_module("--help")
    assert result.returncode == 0 and "--data-dir" in result.stdout and "--simulate" in result.stdout


def test_python_dash_m_starts_a_simulated_session_and_exits_when_input_ends(tmp_path: Path) -> None:
    result = subprocess.run([sys.executable, "-m", "syllabus_app", "--simulate", "--plain", "--data-dir", str(tmp_path / "ws")],
                            cwd=ROOT, input="", text=True, encoding="utf-8", capture_output=True, timeout=120,
                            env={**os.environ, "PYTHONUTF8": "1"})
    assert result.returncode == 0, result.stderr
    assert "Main menu" in result.stdout and "Could not" not in result.stdout


def test_setup_script_help_runs_without_installing() -> None:
    result = subprocess.run([sys.executable, str(ROOT / "setup_app.py"), "--help"], text=True, encoding="utf-8",
                            capture_output=True, timeout=60)
    assert result.returncode == 0 and "--install-only" in result.stdout and "--launch" in result.stdout
