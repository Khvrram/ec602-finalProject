"""A small rotating diagnostic log that can never hold tokens, bodies or event text.

Only the event name, the exception class, an HTTP status, a whitelisted Google
reason and identifier-shaped fields are recorded. Message text is never copied
from an exception because it can echo remote or user content.
"""

from contextlib import contextmanager
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
from typing import Any, Generator

LOG_NAME = "app.log"
LOGGER = logging.getLogger("syllabus_app")
LOGGER.addHandler(logging.NullHandler())  # unconfigured use (tests, imports) must stay silent
_HANDLER_TAG = "_syllabus_app_log"
# Field names that may be logged; values must be integers or identifier-shaped.
FIELDS = frozenset({"item", "event", "kind", "status", "http", "reason", "count", "phase", "method"})
_SAFE = re.compile(r"[A-Za-z0-9_-]{1,64}")
THIRD_PARTY = ("google_auth_oauthlib", "oauthlib", "requests_oauthlib", "urllib3")


def safe_value(value: Any) -> str:
    text = str(value)
    return text if isinstance(value, int) or _SAFE.fullmatch(text) else "?"


def failure_fields(error: BaseException) -> dict[str, Any]:
    """Class name plus optional integer `status` and identifier-shaped `reason` attributes."""
    fields: dict[str, Any] = {"error": type(error).__name__}
    status = getattr(error, "status", None)
    if isinstance(status, int) and not isinstance(status, bool):
        fields["http"] = status
    reason = getattr(error, "reason", None)
    if isinstance(reason, str):
        fields["reason"] = reason
    return fields


def record(event: str, error: BaseException | None = None, *, level: int = logging.INFO, **fields: Any) -> None:
    """Write one sanitized line. Unknown field names and unsafe values are dropped."""
    merged = {**(failure_fields(error) if error else {}), **fields}
    parts = [safe_value(event)]
    for name, value in merged.items():
        if name == "error" or name in FIELDS:
            parts.append(f"{name}={safe_value(value)}")
    LOGGER.log(level, " ".join(parts))


def configure_logging(directory: Path, *, debug: bool = False) -> Path | None:
    """Attach the rotating file under the data folder; logging must never stop the app."""
    for handler in list(LOGGER.handlers):
        if getattr(handler, _HANDLER_TAG, False):
            LOGGER.removeHandler(handler)
            handler.close()
    path = directory / LOG_NAME
    try:
        directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=256_000, backupCount=2, encoding="utf-8", delay=True)
    except OSError:
        return None
    setattr(handler, _HANDLER_TAG, True)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.DEBUG if debug else logging.INFO)
    # Only this app's loggers feed the file; library records never reach it.
    LOGGER.propagate = False
    return path


@contextmanager
def quiet_libraries() -> Generator[None, None, None]:
    """Keep OAuth libraries from logging callback codes or token responses during sign-in only."""
    loggers = [logging.getLogger(name) for name in THIRD_PARTY]
    saved = [logger.level for logger in loggers]
    for logger in loggers:
        logger.setLevel(logging.CRITICAL)
    try:
        yield
    finally:
        for logger, level in zip(loggers, saved):
            logger.setLevel(level)
