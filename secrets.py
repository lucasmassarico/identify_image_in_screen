"""
Stub for secure token storage (future). Uses Windows Credential Manager via `keyring`.
"""
from __future__ import annotations
import keyring

SERVICE = "win_cv_trigger"


def save_token(key: str, value: str) -> None:
    keyring.set_password(SERVICE, key, value)


def load_token(key: str) -> str | None:
    return keyring.get_password(SERVICE, key)
