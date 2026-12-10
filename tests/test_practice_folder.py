"""`--simulate` never opens the real workspace: it gets its own folder and says where it is (#158)."""

import io
from pathlib import Path

import pytest

from syllabus_app import paths, terminal


@pytest.fixture
def real_folder(tmp_path: Path, monkeypatch):
    real = tmp_path / "SyllabusCalendar"
    monkeypatch.setattr(terminal, "data_directory", lambda: real)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))  # input() reaches end of input at the first prompt
    return real


def run_main(monkeypatch, *args: str) -> int:
    monkeypatch.setattr("sys.argv", ["syllabus_app", "--plain", *args])
    try:
        return terminal.main()
    finally:
        paths.use_data_directory(None)


def test_simulate_without_data_dir_uses_a_separate_practice_folder(real_folder, monkeypatch, capsys):
    assert run_main(monkeypatch, "--simulate") == 0
    out = capsys.readouterr().out
    assert (real_folder / "practice" / "work.sqlite3").is_file()
    assert not (real_folder / "work.sqlite3").exists(), "the real workspace was opened"
    assert str(real_folder / "practice") in out and "separate from any real saved work" in out


def test_explicit_data_dir_wins_and_real_mode_is_unchanged(real_folder, monkeypatch, tmp_path, capsys):
    chosen = tmp_path / "mine"
    assert run_main(monkeypatch, "--simulate", "--data-dir", str(chosen)) == 0
    assert (chosen / "work.sqlite3").is_file() and not (real_folder / "practice").exists()
    capsys.readouterr()
    assert run_main(monkeypatch) == 0
    assert (real_folder / "work.sqlite3").is_file()
    assert "Practice mode" not in capsys.readouterr().out


def test_setup_script_forwards_simulate_to_the_terminal_without_a_data_dir(monkeypatch):
    import setup_app

    seen: list[list[str]] = []

    class Done:
        returncode = 0

    monkeypatch.setattr(setup_app.subprocess, "run", lambda command, **_: seen.append(command) or Done())
    monkeypatch.setattr(setup_app, "install", lambda environment: Path(setup_app.sys.executable))
    monkeypatch.setattr("sys.argv", ["setup_app.py", "--simulate"])
    monkeypatch.setattr(setup_app.sys, "platform", "win32")
    assert setup_app.main() == 0
    assert "--simulate" in seen[-1] and "--data-dir" not in seen[-1]  # the terminal picks the practice folder
