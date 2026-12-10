"""The shared gate must work from a plain virtual environment and from a ZIP download."""

from pathlib import Path
import sys

import pytest

from scripts import check


def test_tools_run_through_the_current_interpreter(tmp_path: Path) -> None:
    commands = check.build_commands(tmp_path)
    assert [sys.executable, "-m", "ty", "check", "--python", sys.prefix] in commands
    assert [sys.executable, "-m", "ruff", "check"] in commands
    assert [sys.executable, "-m", "ruff", "format", "--check"] in commands
    assert [sys.executable, "-m", "pytest", "-q", "--cov"] in commands
    assert not any(command[0] == "ty" for command in commands)


def test_repository_steps_are_skipped_without_a_checkout(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    commands = check.build_commands(tmp_path)
    assert not any(command[0] == "git" for command in commands)
    assert "not a Git checkout" in capsys.readouterr().out


def test_repository_steps_run_in_a_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(check.shutil, "which", lambda name: name)
    commands = check.build_commands(tmp_path)
    assert ["git", "diff", "--check", "HEAD"] in commands


def test_lock_check_runs_when_uv_is_available(tmp_path: Path) -> None:
    assert ["uv-path", "lock", "--check"] in check.build_commands(tmp_path, uv="uv-path")
    assert not any("lock" in command for command in check.build_commands(tmp_path, uv=None))


def test_find_uv_uses_the_copy_that_setup_installs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(check.shutil, "which", lambda name: None)
    assert check.find_uv(tmp_path) is None
    local = tmp_path / ".setup-venv" / ("Scripts/uv.exe" if check.os.name == "nt" else "bin/uv")
    local.parent.mkdir(parents=True)
    local.touch()
    assert check.find_uv(tmp_path) == str(local)


def test_main_stops_at_the_first_failing_step(monkeypatch: pytest.MonkeyPatch) -> None:
    ran = []

    class Result:
        returncode = 3

    monkeypatch.setattr(check, "build_commands", lambda root, uv: [["one"], ["two"]])
    monkeypatch.setattr(check.subprocess, "run", lambda command, **kwargs: ran.append(command) or Result())
    assert check.main() == 3 and ran == [["one"]]
