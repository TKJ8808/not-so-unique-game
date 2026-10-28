"""Capture real protocol v1 messages from a short simulated match (no network).

    python -m tools.protocol_examples ue5      # UE5 frame (cm, Z up)
    python -m tools.protocol_examples pygame   # Pygame frame (m, Y up)

Prints one example of every message type that occurred, as JSON, so the docs show
exactly what the server sends and accepts.
"""
from __future__ import annotations

import json
import sys
from collections import deque

from brain.coords import PYGAME, UE5
from brain.protocol import parse_client_message
from server.config import load_settings
from server.policy_store import PolicyStore
from server.security import Secrets
from server.session import Hub, MatchSession
from server.storage import Storage
from tools.sim_client import SimClient


class CaptureWS:
    def __init__(self, session):
        self.session = session
        self.inbox = deque()
        self.client_msgs = {}
        self.server_msgs = {}

    def send(self, text):
        data = json.loads(text)
        self.client_msgs.setdefault(data["type"], data)
        for m in self.session.handle(parse_client_message(data)):
            self.server_msgs.setdefault(m["type"], m)
            self.inbox.append(json.dumps(m))

    def recv(self, timeout=None):
        if not self.inbox:
            raise TimeoutError
        return self.inbox.popleft()


def _trim(m: dict) -> dict:
    m = json.loads(json.dumps(m))
    for k in ("cover_points", "contested"):
        if k in m and len(m[k]) > 2:
            m[k] = m[k][:2] + [f"... {len(m[k]) - 2} more"]
    if m.get("type") == "events":
        m["items"] = m["items"][:4]
    if m.get("type") == "orders":
        m["orders"] = m["orders"][:2]
    if m.get("type") == "state":
        m["bots"] = m["bots"][:2]
    return m


def main():
    import tempfile
    frame = UE5 if (len(sys.argv) < 2 or sys.argv[1] == "ue5") else PYGAME
    tmp = tempfile.mkdtemp(prefix="proto_")
    s = load_settings(tmp, bootstrap_policy=None)
    hub = Hub(s, Storage(s.db_path), Secrets(s.data_dir), PolicyStore(s.policy_dir, None), None, [])
    sess = MatchSession(hub, "ue5" if frame is UE5 else "sim", frame, None, "examples")
    ws = CaptureWS(sess)
    c = SimClient(ws, frame, "v1", seed=4, archetype="RUSHER", verbose=False, round_duration=45.0)
    c.play()
    # one order_result round trip
    first = next(m for m in c.log if m["type"] == "orders")["orders"][0]
    ws.send(json.dumps({"type": "order_result", "order_id": first["order_id"], "bot_id": first["bot_id"],
                        "status": "FAILED"}))
    out = {"client_to_server": {k: _trim(v) for k, v in ws.client_msgs.items()},
           "server_to_client": {k: _trim(v) for k, v in ws.server_msgs.items()}}
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
