"""Google Desktop OAuth with tokens stored in the native credential store."""

import hashlib
import json
import logging
import os
import re
import sys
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
from requests import RequestException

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


def data_directory() -> Path:
    if sys.platform == "win32":
        location = os.environ.get("LOCALAPPDATA")
        if not location:
            raise AuthError("LOCALAPPDATA is unavailable.")
        return Path(location) / "SyllabusCalendar"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "SyllabusCalendar"
    raise AuthError("This application supports Windows and macOS only.")


def default_client_path() -> Path:
    platform_name = "windows" if sys.platform == "win32" else "macos"
    return data_directory() / "credentials" / f"google-desktop-{platform_name}.json"


@dataclass(frozen=True)
class DesktopClient:
    client_id: str
    project_id: str
    client_secret: str = field(repr=False)

    @property
    def keyring_name(self) -> str:
        return hashlib.sha256(self.client_id.encode()).hexdigest()

    def oauth_config(self) -> dict[str, Any]:
        return {"installed": {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "auth_uri": AUTH_URI,
            "token_uri": TOKEN_URI,
            "redirect_uris": ["http://localhost"],
        }}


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
            if (parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"}
                    or parsed.username or parsed.password or parsed.query or parsed.fragment):
                raise ValueError
        return DesktopClient(installed["client_id"], installed["project_id"], installed["client_secret"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise AuthError("This file is not a valid Google Desktop app JSON. Download a Desktop app client from Google Cloud.") from None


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
        None, refresh_token=refresh_token, token_uri=TOKEN_URI,
        client_id=client.client_id, client_secret=client.client_secret, scopes=SCOPES,
    )


def authorize(client: DesktopClient, backend: KeyringBackend, timeout: int = 600, *, write: Callable[[str], None] = print) -> None:
    # OAuth library debug logs can contain callback codes or token responses.
    for name in ("google_auth_oauthlib", "oauthlib", "requests_oauthlib", "urllib3"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    flow = InstalledAppFlow.from_client_config(
        client.oauth_config(), scopes=SCOPES, autogenerate_code_verifier=True,
    )
    try:
        write("Opening Google sign-in in your browser. Approve both Calendar permissions there, then return here. Sign-in waits up to ten minutes.")
        credentials = flow.run_local_server(
            host="127.0.0.1", port=0, timeout_seconds=timeout,
            authorization_prompt_message="",
            success_message="Google returned a response. Return to the terminal to check whether sign-in succeeded.",
            prompt="consent", access_type="offline",
        )
        granted = credentials.granted_scopes
        if granted is not None and not set(SCOPES).issubset(granted):
            raise AuthError("Both Calendar permissions are required. Run login again and approve both.")
        if not credentials.refresh_token:
            raise AuthError("Google did not return an offline token. Run login again and approve access.")
        backend.set_password(SERVICE, client.keyring_name, credentials.refresh_token)
    except WSGITimeoutError:
        raise AuthError("Google sign-in timed out. Run login again when ready.") from None
    except (OAuth2Error, GoogleAuthError, RequestException, Warning):
        raise AuthError("Google sign-in was denied or failed. Check the test-user account, both requested permissions, and the Desktop app configuration, then retry.") from None
    except (KeyringError, OSError, webbrowser.Error):
        raise AuthError("Could not open sign-in or save its token in the native credential store.") from None


def forget(client: DesktopClient, backend: KeyringBackend) -> None:
    """Disconnect locally; preserve calendar events and durable mappings."""
    try:
        if backend.get_password(SERVICE, client.keyring_name):
            backend.delete_password(SERVICE, client.keyring_name)
    except (KeyringError, OSError):
        raise AuthError("Could not remove authorization from the native credential store.") from None
