"""Secrets live in the OS keychain (macOS Keychain via ``keyring``).

Fallback: environment variable ``MEDIAFORGE_SECRET_<NAME>`` (for CI and headless Linux).
Secret values are never stored in the database or logs; tables keep only a reference name.
"""

from __future__ import annotations

import os

SERVICE = "mediaforge"


def _env_name(name: str) -> str:
    return "MEDIAFORGE_SECRET_" + name.upper().replace("-", "_").replace(".", "_")


def get_secret(name: str) -> str | None:
    env = os.environ.get(_env_name(name))
    if env:
        return env
    try:
        import keyring

        value: str | None = keyring.get_password(SERVICE, name)
        return value
    except Exception:  # no usable keyring backend (e.g. CI container)
        return None


def set_secret(name: str, value: str) -> bool:
    """Store in keychain. Returns False when no keyring backend is available."""
    try:
        import keyring

        keyring.set_password(SERVICE, name, value)
        return True
    except Exception:
        return False
