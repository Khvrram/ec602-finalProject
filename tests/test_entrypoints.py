"""The module entry point and documented commands must start in a clean process."""

import os
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run_module(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "syllabus_app", *args],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=120,
        env={**os.environ, "PYTHONUTF8": "1"},
    )


def test_python_dash_m_prints_help() -> None:
    result = run_module("--help")
    assert result.returncode == 0 and "--data-dir" in result.stdout and "--simulate" in result.stdout


def test_python_dash_m_starts_a_simulated_session_and_exits_when_input_ends(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-m", "syllabus_app", "--simulate", "--plain", "--data-dir", str(tmp_path / "ws")],
        cwd=ROOT,
        input="",
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=120,
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert "Main menu" in result.stdout and "Could not" not in result.stdout


def test_setup_script_help_runs_without_installing() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "setup_app.py"), "--help"],
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=60,
    )
    assert result.returncode == 0 and "--install-only" in result.stdout and "--launch" in result.stdout


def test_acceptance_scripts_start_from_their_own_directory() -> None:
    """`verify_local_workflow` imports its sibling module by name, so it must work as a plain script."""
    for name in ("verify_local_workflow.py", "verify_samples.py"):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / name), "--help"],
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=60,
            cwd=ROOT / "scripts",
        )
        assert result.returncode == 0 and "files" in result.stdout, (name, result.stderr)


def test_dash_m_entry_point_runs_in_process_so_coverage_measures_it(monkeypatch, capsys) -> None:
    """`python -m syllabus_app` calls `main()`; run it here (not in a child process) to measure it."""
    monkeypatch.setattr(sys, "argv", ["syllabus_app", "--help"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_module("syllabus_app", run_name="__main__")
    assert stopped.value.code == 0 and "--data-dir" in capsys.readouterr().out
