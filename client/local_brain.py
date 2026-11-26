# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c9f0e95ef64d97c1523c
"""The brain server's logic inside the game process: no network, no separate server.

LocalBrain builds the same Hub the server uses (server/app.py::build_hub) with the engine you
picked in the menu, and InProcessTransport hands protocol messages straight to a MatchSession.
ServerLink works unchanged on top of it, so local play gets everything the server does: the
learning policy, LLM orders merged with the playbook, stale-answer dropping, and storage.
Local games keep their own data in data/local_play/ (separate from the brain server's data).
"""
from __future__ import annotations

import os
import queue

from brain.coords import PYGAME
from brain.protocol import parse_client_message

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCAL_DATA = os.path.join(ROOT, "data", "local_play")


class LocalBrain:
    def __init__(self, engine=None, data_dir: str = LOCAL_DATA):
        from server.app import build_hub
        from server.config import load_settings
        os.makedirs(data_dir, exist_ok=True)
        # the engine (with the player's key, if any) is passed in explicitly
        self.settings = load_settings(data_dir, llm_enabled=False, llm_player_keys=False)
        self.hub = build_hub(self.settings, engine)

    def transport_factory(self, url: str, hello: dict) -> "InProcessTransport":
        return InProcessTransport(self.hub, hello.get("role", "desktop"))

    def close(self) -> None:
        if self.hub.scheduler:
            self.hub.scheduler.close()
        self.hub.storage.close()


class InProcessTransport:
    """Same interface as client.transport.WsTransport, but calls MatchSession directly."""

    def __init__(self, hub, role: str = "desktop"):
        self.hub, self.role = hub, role
        self.inbox: "queue.Queue[dict]" = queue.Queue()
        self.connected = False
        self.connects = 0
        self.session_id: str | None = None
        self.error = ""
        self.fatal = False
        self.session = None

    def start(self) -> None:
        from server.session import MatchSession
        self.session = MatchSession(self.hub, self.role, PYGAME, None, "desktop-local")
        self.session.push = lambda msgs: [self.inbox.put(m) for m in msgs]   # LLM answers arrive from a worker
        self.connected, self.connects, self.session_id = True, 1, self.session.session_id
        self.inbox.put({"type": "welcome", "session_id": self.session_id, "protocol": 1,
                        "policy_version": self.hub.policy_store.policy.version, "resumed": False,
                        "llm": self.hub.scheduler is not None})

    def send(self, msg: dict) -> bool:
        if not self.connected:
            return False
        try:
            out = self.session.handle(parse_client_message(msg))
        except Exception as exc:  # noqa: BLE001 - same as the server: report, do not crash the game
            self.inbox.put({"type": "error", "code": "invalid", "message": str(exc)[:200]})
            return True
        for m in out or []:
            self.inbox.put(m)
        return True

    def poll(self) -> list[dict]:
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self, wait: float = 0.0) -> None:
        if self.session is not None:
            try:
                self.session.close("abort")
            except Exception:  # noqa: BLE001
                pass
        self.connected = False
