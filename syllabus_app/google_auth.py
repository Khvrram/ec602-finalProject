"""Google Desktop OAuth with tokens stored in the native credential store."""

import hashlib
import json
import logging
import re
import sys
import threading
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow, WSGITimeoutError
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError
from oauthlib.oauth2 import OAuth2Error
from requests import RequestException, get as requests_get

from syllabus_app import logs
from syllabus_app.paths import data_directory
from syllabus_app.sync import ProviderError

SCOPES = (
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/calendar.events",
)
AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
# Retain the original namespace so existing users stay signed in.
SERVICE = "SyllabusCalendar.GoogleProof"


class AuthError(ProviderError):
    """An actionable error whose message contains no credentials or responses."""

    def __init__(self, message: str, reason: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason  # whitelisted OAuth error code, logged but never displayed


class SignInTimedOut(AuthError):
    """No browser response arrived in time; the student may simply try again."""


class SignInCancelled(AuthError):
    """The student stopped sign-in (Ctrl+C or quitting); nothing was saved."""


OAUTH_REASONS = frozenset(
    {
        "access_denied",
        "invalid_grant",
        "invalid_client",
        "invalid_request",
        "invalid_scope",
        "unauthorized_client",
        "redirect_uri_mismatch",
        "server_error",
        "temporarily_unavailable",
    }
)
# Long enough to sign in and approve both permissions, short enough to retry or quit.
SIGN_IN_SECONDS = 150


def default_client_path(directory: Path | None = None) -> Path:
    """Default Desktop JSON location; follows `--data-dir` when one is in effect."""
    platform_name = "windows" if sys.platform == "win32" else "macos"
    return (directory or data_directory()) / "credentials" / f"google-desktop-{platform_name}.json"


@dataclass(frozen=True)
class DesktopClient:
    client_id: str
    project_id: str
    client_secret: str = field(repr=False)

    @property
    def keyring_name(self) -> str:
        return hashlib.sha256(self.client_id.encode()).hexdigest()

    def oauth_config(self) -> dict[str, Any]:
        return {
            "installed": {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "auth_uri": AUTH_URI,
                "token_uri": TOKEN_URI,
                "redirect_uris": ["http://localhost"],
            }
        }


def load_client(path: Path) -> DesktopClient:
    """Validate the downloaded file without printing any of its values."""
    try:
        if path.is_dir():
            raise AuthError("The credentials path is a folder. Select the Desktop app JSON file inside it.")
        content = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise AuthError("Credentials file not found. Check the full path, including the JSON filename.") from None
    except (OSError, UnicodeError):
        raise AuthError("Credentials file could not be read. Check file permissions and UTF-8 encoding.") from None
    try:
        document = json.loads(content)
        installed = document["installed"]
        required = ("client_id", "project_id", "client_secret", "auth_uri", "token_uri")
        if not all(isinstance(installed[k], str) and installed[k] for k in required):
            raise ValueError
        if not re.fullmatch(r"[A-Za-z0-9._-]+\.apps\.googleusercontent\.com", installed["client_id"]):
            raise ValueError
        if installed["auth_uri"] != AUTH_URI or installed["token_uri"] != TOKEN_URI:
            raise ValueError
        redirects = installed["redirect_uris"]
        if not isinstance(redirects, list) or not redirects:
            raise ValueError
        for redirect in redirects:
            parsed = urlparse(redirect)
            if (
                parsed.scheme != "http"
                or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError
        return DesktopClient(installed["client_id"], installed["project_id"], installed["client_secret"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise AuthError(
            "This file is not a valid Google Desktop app JSON. Download a Desktop app client from Google Cloud."
        ) from None


def native_keyring() -> KeyringBackend:
    """Select a native backend explicitly; never fall back to a plaintext store."""
    if sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring

        backend = WinVaultKeyring()
    elif sys.platform == "darwin":
        from keyring.backends.macOS import Keyring

        backend = Keyring()
    else:
        raise AuthError("A Windows or macOS native credential store is required.")
    return backend


def stored_credentials(client: DesktopClient, backend: KeyringBackend) -> Credentials:
    try:
        refresh_token = backend.get_password(SERVICE, client.keyring_name)
    except (KeyringError, OSError):
        raise AuthError("The native credential store could not be read.") from None
    if not refresh_token:
        raise AuthError("No saved authorization for this client. Use Connections to sign in.")
    return Credentials(
        None,
        refresh_token=refresh_token,
        token_uri=TOKEN_URI,
        client_id=client.client_id,
        client_secret=client.client_secret,
        scopes=SCOPES,
    )


class _SignIn:
    """Prints the sign-in address through `write` and opens the browser once the flow knows it."""

    _active: "_SignIn | None" = None

    def __init__(self, flow: InstalledAppFlow, write: Callable[[str], None]) -> None:
        self.flow, self.write, self.cancelled, self.listening = flow, write, False, False

    def __bool__(self) -> bool:  # the library only reports when the message is truthy
        return True

    def format(self, *, url: str) -> str:
        # Called once the local server is bound and about to wait (binding can take seconds on macOS).
        self.listening = True
        if self.cancelled:  # a cancel arrived during startup: end the wait as soon as it begins
            threading.Thread(target=self._end_wait, daemon=True).start()
            return ""
        try:
            opened = webbrowser.open(url, new=1, autoraise=True)
        except (webbrowser.Error, OSError):
            opened = False
        self.write(
            "If the browser did not open, copy this address into any browser on this computer:\n" + url
            if not opened
            else "Browser opened. If you do not see it, copy this address into a browser:\n" + url
        )
        return ""

    def cancel(self) -> None:
        self.cancelled = True
        if self.listening:
            self._end_wait()

    def _end_wait(self) -> None:
        try:  # the library's local server returns from its wait when any callback arrives
            requests_get(self.flow.redirect_uri + "?error=access_denied", timeout=3)
        except (RequestException, TypeError):
            pass


def cancel_authorization() -> bool:
    """Stop a sign-in that is waiting for the browser (for example when quitting). True if one was active."""
    active = _SignIn._active
    if active is None:
        return False
    active.cancel()
    return True


def authorize(
    client: DesktopClient,
    backend: KeyringBackend,
    timeout: int = SIGN_IN_SECONDS,
    *,
    write: Callable[[str], None] = print,
) -> None:
    flow = InstalledAppFlow.from_client_config(
        client.oauth_config(),
        scopes=SCOPES,
        autogenerate_code_verifier=True,
    )
    sign_in = _SignIn(flow, write)
    _SignIn._active = sign_in  # cancellable from the start, including while the local server binds
    try:
        write(
            f"Opening Google sign-in in your browser. Approve both Calendar permissions there, then return "
            f"here. Sign-in waits up to {timeout // 60} minutes {timeout % 60} seconds."
        )
        with logs.quiet_libraries():  # library debug logs can contain callback codes or token responses
            credentials = flow.run_local_server(
                host="127.0.0.1",
                port=0,
                timeout_seconds=timeout,
                open_browser=False,
                authorization_prompt_message=sign_in,
                success_message="Google returned a response. Return to the terminal to check whether sign-in succeeded.",
                prompt="consent",
                access_type="offline",
            )
        granted = credentials.granted_scopes
        if granted is not None and not set(SCOPES).issubset(granted):
            raise AuthError(
                "Both Calendar permissions are required. Run login again and approve both.", "insufficient_scope"
            )
        if not credentials.refresh_token:
            raise AuthError(
                "Google did not return an offline token. Run login again and approve access.", "no_refresh_token"
            )
        backend.set_password(SERVICE, client.keyring_name, credentials.refresh_token)
    except WSGITimeoutError:
        raise _logged(SignInTimedOut("Google sign-in timed out. Run login again when ready.", "timeout")) from None
    except KeyboardInterrupt:
        raise _logged(SignInCancelled("Sign-in cancelled. Nothing was saved.", "cancelled")) from None
    except (OAuth2Error, GoogleAuthError, RequestException, Warning) as error:
        if sign_in.cancelled:
            raise _logged(SignInCancelled("Sign-in cancelled. Nothing was saved.", "cancelled")) from None
        raise _logged(
            AuthError(
                "Google sign-in was denied or failed. Check the test-user account, both requested permissions, and "
                "the Desktop app configuration, then retry.",
                oauth_reason(error),
            ),
            error,
        ) from None
    except AuthError as error:
        raise _logged(error) from None
    except (KeyringError, OSError, webbrowser.Error) as error:
        raise _logged(
            AuthError("Could not open sign-in or save its token in the native credential store.", "credential_store"),
            error,
        ) from None
    finally:
        _SignIn._active = None


def oauth_reason(error: BaseException) -> str | None:
    """The whitelisted OAuth error code carried by a library exception, if any."""
    candidates = [getattr(error, "error", None)]
    if len(error.args) > 1 and isinstance(error.args[1], dict):
        candidates.append(error.args[1].get("error"))
    candidates.append(str(error.args[0]).split(":")[0].strip() if error.args else None)
    return next((c for c in candidates if isinstance(c, str) and c in OAUTH_REASONS), None)


def _logged(error: AuthError, cause: BaseException | None = None) -> AuthError:
    logs.record("sign_in_failed", error, level=logging.WARNING, phase=type(cause or error).__name__)
    return error


def forget_account(account: str, backend: KeyringBackend) -> bool:
    """Delete a saved token by its keyring account name. True only if one existed and is now confirmed gone."""
    try:
        had_token = bool(backend.get_password(SERVICE, account))
        if had_token:
            backend.delete_password(SERVICE, account)
            if backend.get_password(SERVICE, account):
                raise AuthError("The native credential store still holds the saved authorization.", "credential_store")
    except (KeyringError, OSError) as error:
        logs.record("forget_failed", error, level=logging.WARNING)
        raise AuthError(
            "Could not remove authorization from the native credential store.", "credential_store"
        ) from None
    return had_token


def forget(client: DesktopClient, backend: KeyringBackend) -> bool:
    """Disconnect locally; preserve calendar events and durable mappings."""
    return forget_account(client.keyring_name, backend)
