"""Bootstrap boundaries and first-run journeys without real credentials or installs."""

from pathlib import Path
import subprocess
import sys

import pytest

import setup_app
from syllabus_app.domain import Course
from syllabus_app.store import Store
from syllabus_app.terminal import Terminal
from plain import Pick, Script


def make_project(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    for name in ("pyproject.toml", "uv.lock"):
        (path / name).touch()


def fake_environment_builder(monkeypatch: pytest.MonkeyPatch, created: list[Path]) -> None:
    def create(self, path):
        python = setup_app.python_path(path)
        python.parent.mkdir(parents=True)
        python.touch()
        created.append(path)

    monkeypatch.setattr(setup_app.venv.EnvBuilder, "create", create)


def test_install_uses_isolated_tooling_and_locked_dependencies(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path / "project café")
    calls = []
    fake_environment_builder(monkeypatch, [])
    monkeypatch.setattr(setup_app, "working_pip", lambda python, environment: True)
    monkeypatch.setattr(setup_app, "run", lambda command, environment, timeout=1200, step="": calls.append(command))
    first = setup_app.install({})
    second = setup_app.install({})
    assert first == second == setup_app.python_path(setup_app.ROOT / ".venv")
    installs = [command for command in calls if "uv==0.12.10" in command]
    assert len(installs) == 2
    # The student's pip.ini, proxy and mirror settings must be honoured.
    assert not any("--isolated" in command or "--index-url" in command for command in installs)
    syncs = [command for command in calls if "sync" in command]
    assert len(syncs) == 2  # Each invocation refreshes the locked environment.
    # Students do not need pytest, ruff or ty.
    assert all(command[1:] == ["sync", "--locked", "--no-dev", "--quiet", "--python", "3.13"] for command in syncs)
    assert all(Path(command[0]).is_relative_to(setup_app.ROOT) for command in syncs)


def test_setup_environment_symlinks_the_interpreter_off_windows(tmp_path: Path, monkeypatch) -> None:
    """A copied interpreter from a relocatable build (uv or Homebrew Python) aborts on macOS."""
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    options = {}

    class RecordingBuilder:
        def __init__(self, **kwargs):
            options.update(kwargs)

        def create(self, path):
            python = setup_app.python_path(Path(path))
            python.parent.mkdir(parents=True)
            python.touch()

    monkeypatch.setattr(setup_app.venv, "EnvBuilder", RecordingBuilder)
    monkeypatch.setattr(setup_app, "run", lambda *args, **kwargs: None)
    setup_app.install({})
    assert options == {"with_pip": True, "symlinks": setup_app.os.name != "nt"}


def test_half_created_setup_environment_is_rebuilt(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    broken = setup_app.python_path(tmp_path / ".setup-venv")
    broken.parent.mkdir(parents=True)
    broken.touch()
    (tmp_path / ".setup-venv" / "stale.txt").write_text("left over", encoding="utf-8")
    created: list[Path] = []
    fake_environment_builder(monkeypatch, created)
    monkeypatch.setattr(setup_app, "working_pip", lambda python, environment: False)
    monkeypatch.setattr(setup_app, "run", lambda *args, **kwargs: None)
    setup_app.install({})
    assert created == [tmp_path / ".setup-venv"]
    assert not (tmp_path / ".setup-venv" / "stale.txt").exists()
    assert "Rebuilding" in capsys.readouterr().out


def test_working_pip_is_false_for_a_python_that_cannot_run(tmp_path: Path) -> None:
    empty = tmp_path / "python.exe"
    empty.touch()
    assert setup_app.working_pip(empty, {}) is False
    assert setup_app.working_pip(tmp_path / "missing", {}) is False
    real = tmp_path / "real"
    setup_app.venv.EnvBuilder(with_pip=True).create(real)
    assert setup_app.working_pip(setup_app.python_path(real), {}) is True


def test_failed_install_does_not_start_application(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    make_project(tmp_path)
    monkeypatch.setattr(sys, "argv", ["setup_app.py"])
    monkeypatch.setattr(setup_app, "build_environment", lambda **kwargs: {})

    def fail(environment):
        raise subprocess.TimeoutExpired(["uv", "sync"], 1200)

    monkeypatch.setattr(setup_app, "install", fail)
    assert setup_app.main() == 1
    assert "rerun" in capsys.readouterr().err
    assert not (tmp_path / "work.sqlite3").exists()


@pytest.mark.parametrize(
    "error,expected",
    [
        (subprocess.CalledProcessError(1, ["python", "-m", "pip", "install", "uv==0.12.10"]), "exit code 1"),
        (subprocess.TimeoutExpired(["uv", "sync"], 1200), "within 20 minutes"),
    ],
)
def test_failed_step_names_the_step_and_likely_causes_not_the_command(
    tmp_path: Path, monkeypatch, capsys, error, expected
) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    make_project(tmp_path)
    monkeypatch.setattr(sys, "argv", ["setup_app.py", "--install-only"])
    monkeypatch.setattr(setup_app, "build_environment", lambda **kwargs: {})
    monkeypatch.setattr(setup_app, "working_pip", lambda python, environment: True)
    fake_environment_builder(monkeypatch, [])

    def failing(command, **kwargs):
        raise error

    monkeypatch.setattr(subprocess, "run", failing)
    assert setup_app.main() == 1
    message = capsys.readouterr().err
    assert "Installing the installer tool" in message and expected in message
    for cause in ("internet connection", "proxy", "Antivirus", "disk space", "path longer than"):
        assert cause in message
    assert "uv==0.12.10" not in message and "pip --isolated" not in message
    assert "rerun the same command" in message


def test_launch_before_install_says_to_install_first(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    make_project(tmp_path)
    monkeypatch.setattr(sys, "argv", ["setup_app.py", "--launch"])
    monkeypatch.setattr(setup_app, "build_environment", lambda **kwargs: {})
    assert setup_app.main() == 1
    message = capsys.readouterr().err
    assert "not installed yet" in message and "without --launch" in message
    assert "rerun the same command" not in message  # Rerunning the same command would repeat this error.


def test_launch_forwards_calendar_clear_without_installing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)
    make_project(tmp_path)
    python = setup_app.python_path(tmp_path / ".venv")
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "setup_app.py",
            "--launch",
            "--plain",
            "--simulate",
            "--data-dir",
            str(tmp_path / "work space"),
            "--clear-through",
            "2026-12-09",
        ],
    )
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
    assert calls == [
        [
            str(python),
            "-m",
            "syllabus_app.terminal",
            "--simulate",
            "--plain",
            "--data-dir",
            str(tmp_path / "work space"),
            "--clear-through",
            "2026-12-09",
        ]
    ]


def test_clear_through_requires_launch(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["setup_app.py", "--clear-through", "2026-12-09"])
    with pytest.raises(SystemExit) as caught:
        setup_app.main()
    assert caught.value.code == 2
    assert "--launch" in capsys.readouterr().err


def test_unsupported_platform_stops_before_installing(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["setup_app.py"])
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(setup_app, "install", lambda environment: pytest.fail("must not install"))
    assert setup_app.main() == 1
    message = capsys.readouterr().err
    assert "Windows and macOS only" in message and "rerun the same command" not in message


def test_old_python_stops_with_instructions(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["setup_app.py"])
    monkeypatch.setattr(sys, "version_info", (3, 8, 10, "final", 0))
    monkeypatch.setattr(setup_app, "install", lambda environment: pytest.fail("must not install"))
    assert setup_app.main() == 1
    assert "Python 3.9 or newer" in capsys.readouterr().err


def test_incomplete_download_stops_before_installing(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(setup_app, "ROOT", tmp_path)  # No pyproject.toml or uv.lock.
    monkeypatch.setattr(sys, "argv", ["setup_app.py"])
    monkeypatch.setattr(setup_app, "install", lambda environment: pytest.fail("must not install"))
    assert setup_app.main() == 1
    assert "Extract the whole project ZIP" in capsys.readouterr().err


def test_long_windows_paths_get_a_warning_before_installing() -> None:
    long_path = Path("C:/" + "x" * setup_app.MAX_WINDOWS_PATH)
    assert "characters long" in (setup_app.path_warning(long_path, windows=True) or "")
    assert setup_app.path_warning(long_path, windows=False) is None
    assert setup_app.path_warning(Path("C:/short"), windows=True) is None


def test_build_environment_does_not_follow_an_unrelated_venv(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONPATH", "PYTHONHOME"):
        monkeypatch.setenv(key, "unrelated folder")
    result = setup_app.build_environment()
    assert not any(
        key in result for key in ("VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "UV_PYTHON", "PYTHONPATH", "PYTHONHOME")
    )
    assert result["PYTHONUTF8"] == "1"


@pytest.fixture
def intel_mac(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(setup_app.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(setup_app, "cargo_bin", lambda: tmp_path / "home" / ".cargo" / "bin")
    return tmp_path


def test_intel_mac_missing_prerequisites_explains_recovery(intel_mac, monkeypatch) -> None:
    monkeypatch.setattr(setup_app.shutil, "which", lambda name, path=None: None)
    with pytest.raises(setup_app.SetupError) as caught:
        setup_app.build_environment()
    message = str(caught.value)
    assert "https://brew.sh" in message and "HOMEBREW_NO_INSTALL_UPGRADE=1 brew install" in message
    assert "rustup" in message and "sh.rustup.rs" in message
    assert "brew install rust" in message and "Do not use" in message  # Compiles for 20+ minutes on Intel.
    assert "brew install openssl@3 rust pkgconf" not in message


def fake_homebrew(monkeypatch, tmp_path: Path, tools: set[str], *, headers: bool = True) -> Path:
    prefix = tmp_path / "openssl"
    if headers:
        (prefix / "include/openssl").mkdir(parents=True)
        (prefix / "include/openssl/ssl.h").touch()
    monkeypatch.setattr(setup_app.shutil, "which", lambda name, path=None: name if name in tools else None)
    monkeypatch.setattr(
        setup_app.subprocess,
        "run",
        lambda command, **kwargs: subprocess.CompletedProcess(command, 0, stdout=str(prefix) + "\n"),
    )
    return prefix


def test_intel_mac_accepts_a_rustup_installed_rustc_that_is_not_on_path(intel_mac, monkeypatch) -> None:
    prefix = fake_homebrew(monkeypatch, intel_mac, {"brew", "pkg-config"})
    rustc = setup_app.cargo_bin() / "rustc"
    rustc.parent.mkdir(parents=True)
    rustc.touch()
    environment = setup_app.build_environment()
    assert environment["OPENSSL_DIR"] == str(prefix)
    assert environment["PATH"].split(setup_app.os.pathsep)[0] == str(setup_app.cargo_bin())


def test_intel_mac_accepts_rustc_found_on_path(intel_mac, monkeypatch) -> None:
    fake_homebrew(monkeypatch, intel_mac, {"brew", "pkg-config", "rustc"})
    environment = setup_app.build_environment()
    assert "OPENSSL_DIR" in environment and str(setup_app.cargo_bin()) not in environment.get("PATH", "")


def test_intel_mac_reports_only_what_is_missing(intel_mac, monkeypatch) -> None:
    fake_homebrew(monkeypatch, intel_mac, {"brew", "rustc"}, headers=False)
    with pytest.raises(setup_app.SetupError) as caught:
        setup_app.build_environment()
    message = str(caught.value)
    assert "pkg-config" in message and "OpenSSL headers" in message and "Rust:" not in message


def test_guided_setup_without_google_and_rerun_preserves_course(tmp_path: Path) -> None:
    store = Store(tmp_path / "work.sqlite3")
    try:
        script = Script(["no", Pick("Create course"), "DEMO", "Fall", "2026", "America/New_York", "yes", Pick("Quit")])
        Terminal(store, read=script.read, write=script.write).run(setup=True)
        script.assert_consumed()
        original = store.courses()[0]
        assert store.setting("course") == original.id and store.setting("target") is None
        assert "no syllabus" in script.text
        script = Script(["no", "no", Pick("Quit")])
        Terminal(store, read=script.read, write=script.write).run(setup=True)
        script.assert_consumed()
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
        script = Script(["yes", "no", Pick("Quit")])
        Terminal(store, read=script.read, write=script.write).run(setup=True)
        script.assert_consumed()
        assert store.courses() == [course] and "Google setup paused" in script.text
    finally:
        store.close()
