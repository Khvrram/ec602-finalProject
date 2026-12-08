"""Compatibility CLI for the shared application OAuth implementation."""

from syllabus_app.google_auth import (
    AUTH_URI, SCOPES, SERVICE, TOKEN_URI, DesktopClient, InstalledAppFlow,
    OAuth2Error, ProofError, WSGITimeoutError, authorize, data_directory,
    default_client_path, load_client, main, native_keyring, stored_credentials, sys,
)

if __name__ == "__main__":
    raise SystemExit(main())
