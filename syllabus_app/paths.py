"""The one place that decides where this app keeps its files."""

from pathlib import Path
import os
import sys

_override: Path | None = None


class DataDirectoryError(ValueError):
    """The per-user data folder cannot be determined; the message says how to choose one."""


def use_data_directory(path: Path | None) -> None:
    """Make `--data-dir` (or None to reset) apply to every default path, including credentials."""
    global _override
    _override = path


def data_directory() -> Path:
    if _override is not None:
        return _override
    if sys.platform == "win32":
        location = os.environ.get("LOCALAPPDATA")
        if not location:
            raise DataDirectoryError("LOCALAPPDATA is not set. Pass --data-dir with a folder for saved work.")
        return Path(location) / "SyllabusCalendar"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "SyllabusCalendar"
    raise DataDirectoryError("This application supports Windows and macOS only.")
