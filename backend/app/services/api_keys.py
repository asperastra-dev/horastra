"""
API keys typed in the app. The system keeps them encrypted for the current user:
the Credential Manager on Windows, the keyring of the desktop on Linux.
"""
import logging
import os
import sys
from typing import Optional

import keyring

logger = logging.getLogger(__name__)

# Below this are stand-ins that keep passwords as plain text or do not keep them at all
MIN_PRIORITY = 1


class KeyStorageError(Exception):
    """The system refused to save or delete a key, worded for the user."""


def get_storage_name() -> Optional[str]:
    """None where keys can be only in .env.

    Only the desktop app may save them. On a server any visitor could replace the key.
    """
    if not os.getenv("SCHEDULER_DESKTOP") or keyring.get_keyring().priority < MIN_PRIORITY:
        return None
    return "Windows Credential Manager" if sys.platform == "win32" else "the system keyring"


def _service(name: str) -> str:
    return f"Horastra/{name}"


def load(name: str) -> Optional[str]:
    if not get_storage_name():
        return None
    try:
        return keyring.get_password(_service(name), name)
    except Exception:  # Every storage has its own errors
        logger.exception("Cannot read %s", name)
        return None


def save(name: str, key: str) -> None:
    storage = get_storage_name()
    if not storage:
        raise KeyStorageError("This computer has no storage for keys")
    try:
        keyring.set_password(_service(name), name, key)
    except Exception as exc:
        logger.exception("Cannot save %s", name)
        raise KeyStorageError(f"Cannot save the key in {storage}") from exc


def delete(name: str) -> None:
    storage = get_storage_name()
    if not storage or load(name) is None:
        return
    try:
        keyring.delete_password(_service(name), name)
    except Exception as exc:
        logger.exception("Cannot delete %s", name)
        raise KeyStorageError(f"Cannot delete the key from {storage}") from exc
