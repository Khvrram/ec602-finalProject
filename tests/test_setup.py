"""Bootstrap boundaries and first-run journeys without real credentials or installs."""

from pathlib import Path
import subprocess
import sys

import pytest

import setup_app
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal


def test_install_uses_isolated_tooling_and_locked_dependencies(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path / "project café")
    calls = []
    def create(self, path):
        python = setup_app.python_path(path)
        python.parent.mkdir(parents=True)
        python.touch()
    monkeypatch.setattr(setup_app.venv.EnvBuilder, "create", create)
    monkeypatch.setattr(setup_app, "run", lambda command, environment, timeout=1200: calls.append(command))
    first = setup_app.install({})
    second = setup_app.install({})
    assert first == second == setup_app.python_path(setup_app.ROOT / ".venv")
    installs = [command for command in calls if "uv==0.12.10" in command]
    assert installs and all("--isolated" in command for command in installs)
    syncs = [command for command in calls if "sync" in command]
    assert len(syncs) == 2  # Each invocation refreshes the locked environment.
    assert all(command[1:] == ["sync", "--locked", "--python", "3.13"] for command in syncs)
    assert all(Path(command[0]).is_relative_to(setup_app.ROOT) for command in syncs)


def test_failed_install_does_not_start_application(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    for name in ("pyproject.toml", "uv.lock"):
        (tmp_path / name).touch()
    monkeypatch.setattr(sys, "argv", ["setup_app.py"])
    monkeypatch.setattr(setup_app, "build_environment", lambda **kwargs: {})
    def fail(environment):
        raise subprocess.TimeoutExpired(["uv", "sync"], 1200)
    monkeypatch.setattr(setup_app, "install", fail)
    assert setup_app.main() == 1
    assert "rerun" in capsys.readouterr().err
    assert not (tmp_path / "work.sqlite3").exists()


def test_launch_forwards_calendar_clear_without_installing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    for name in ("pyproject.toml", "uv.lock"):
        (tmp_path / name).touch()
    python = setup_app.python_path(tmp_path / ".venv")
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setattr(sys, "argv", ["setup_app.py", "--launch", "--plain", "--simulate", "--data-dir", str(tmp_path / "work space"), "--clear-through", "2026-12-09"])
    monkeypatch.setattr(setup_app, "build_environment", lambda **kwargs: {})
    def unexpected_install(environment):
        pytest.fail("A clear launch must not reinstall or run setup")
    monkeypatch.setattr(setup_app, "install", unexpected_install)
    calls = []
    def launch(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 2)
    monkeypatch.setattr(subprocess, "run", launch)
    assert setup_app.main() == 2  # Preserve the application's cancellation status.
    assert calls == [[str(python), "-m", "syllabus_app.terminal", "--simulate", "--plain", "--data-dir", str(tmp_path / "work space"), "--clear-through", "2026-12-09"]]


def test_build_environment_does_not_follow_an_unrelated_venv(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONPATH", "PYTHONHOME"):
        monkeypatch.setenv(key, "unrelated folder")
    result = setup_app.build_environment()
    assert not any(key in result for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONPATH", "PYTHONHOME"))
    assert result["PYTHONUTF8"] == "1"


def test_intel_mac_missing_prerequisites_explains_recovery(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(setup_app.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(setup_app.shutil, "which", lambda name: None)
    with pytest.raises(ValueError, match="brew install openssl@3 rust pkgconf"):
        setup_app.build_environment()


def test_guided_setup_without_google_and_rerun_preserves_course(tmp_path: Path) -> None:
    store = Store(tmp_path / "work.sqlite3")
    try:
        output = []
        entries = iter(["no", "1", "DEMO", "Fall", "2026", "America/New_York", "yes", "8"])
        Terminal(store, read=lambda _: next(entries), write=output.append).run(setup=True)
        original = store.courses()[0]
        assert store.setting("course") == original.id and store.setting("target") is None
        assert "no syllabus" in "\n".join(output)
        entries = iter(["no", "no", "8"])
        Terminal(store, read=lambda _: next(entries), write=output.append).run(setup=True)
        assert store.courses() == [original]
    finally:
        store.close()


def test_failed_google_setup_still_allows_local_course(tmp_path: Path, monkeypatch) -> None:
    from syllabus_app.sync import ProviderError
    def unavailable(self):
        raise ProviderError("No Desktop credentials yet")
    monkeypatch.setattr(Terminal, "connections", unavailable)
    store = Store(tmp_path / "work.sqlite3")
    try:
        course = Course.create("EXISTING", "Fall", 2026, "UTC")
        store.add_course(course)
        output = []
        entries = iter(["yes", "no", "8"])
        Terminal(store, read=lambda _: next(entries), write=output.append).run(setup=True)
        assert store.courses() == [course] and "Google setup paused" in "\n".join(output)
    finally:
        store.close()
