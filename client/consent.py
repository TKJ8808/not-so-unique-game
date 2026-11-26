# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5d1b1767a0c34b6535f9
"""Consent screen text and the consent / delete-data calls (role "web").

The same text is used by the browser build. Keep it in line with what the server stores
(server/storage.py) and with docs/protocol_v1.md. Changing the text means bumping
CONSENT_VERSION here and `consent_version` in server/config.py.
"""
from __future__ import annotations

import json
import os
import uuid

CONSENT_VERSION = "2026-10-v1"
STORAGE_KEY = "adaptive_arena_identity"      # browser localStorage key (random ID and token only)

CONSENT_LINES = [
    "Adaptive Arena · research prototype",
    "",
    "This game is part of a student capstone project. The enemy bots are led by an AI commander that "
    "learns from matches to keep fights close. If you agree, the game server stores:",
    "  - how you move, aim and fight during matches (positions, shots, hits, damage, health);",
    "  - what kinds of keys you press and when, such as 'move' or 'fire', never which key or any text;",
    "  - match results and play-style numbers worked out from the above;",
    "  - a random ID made on this device, and a scrambled (hashed) form of your IP address.",
    "It never stores your name, email, voice, camera, or anything you type.",
    "",
    "Results are only reported as totals over many players. You can delete your stored data at any time "
    "from the pause menu (press D). Lessons the AI has already learned from your matches cannot be "
    "taken back out of it.",
    "",
    "Taking part is up to you. If you say no, you can still play against bots that run only in this window.",
]
CONSENT_PROMPT = "Y  I agree        N  play without sharing"


def identity_path(root: str) -> str:
    return os.path.join(root, "data", "desktop_identity.json")


def load_identity(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        uuid.UUID(data["anon_id"], version=4)
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def save_identity(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def request_token(base_http: str, anon_id: str, timeout: float = 10.0) -> str:
    import httpx
    r = httpx.post(f"{base_http}/v1/consent", json={"anon_id": anon_id, "consent_version": CONSENT_VERSION},
                   timeout=timeout)
    r.raise_for_status()
    return r.json()["token"]


def delete_data(base_http: str, token: str, timeout: float = 10.0) -> dict:
    import httpx
    r = httpx.post(f"{base_http}/v1/data/delete", json={"token": token}, timeout=timeout)
    r.raise_for_status()
    return r.json()


def http_base(ws_url: str) -> str:
    """ws://host:port/v1/ws -> http://host:port (wss -> https)."""
    scheme, rest = ws_url.split("://", 1)
    host = rest.split("/", 1)[0]
    return ("https" if scheme == "wss" else "http") + "://" + host
