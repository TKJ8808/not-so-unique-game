"""Legacy shim for the current UE5 NeuralAIComponent (old message format, localhost only).

Accepts:
  {"type": "telemetry", "player": {"x","y","z","health","ammo","is_shooting"}}
  {"type": "bot_state", "bot": {"id","x","y","z","health","state"}}
Sends:
  {"type": "bot_order", "bot_id", "action", "order_id", "target_position": {"x","y","z"}}   (UE cm, Z up)
  {"type": "ai_persona", "text", "color": [r, g, b]}

The legacy component sends no input telemetry, so behavior features are mostly
missing (they fall back to the population mean) and only damage taken (from health
drops) and shots (is_shooting edges) are observed. Bot health is hardcoded to 100 in
the current C++, so damage dealt is unobservable. See docs/ue5_integration_guide.md.
"""
from __future__ import annotations

import math
import time

from brain.coords import UE5
from brain.protocol import Events, MatchStart, State

LEGACY_MATCH_ID = "legacy"


def _num(v, default=0.0) -> float:
    try:
        f = float(v)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError):
        return default


class LegacyAdapter:
    def __init__(self, session):
        self.session = session
        self.t0 = time.monotonic()
        self.bots: dict = {}
        self.started = False
        self.last_hp = None
        self.was_shooting = False
        self.seq = 0

    def _t(self) -> float:
        return time.monotonic() - self.t0

    def handle(self, data: dict) -> list[dict]:
        kind = data.get("type")
        if kind == "bot_state":
            b = data.get("bot") or {}
            bid = str(b.get("id", ""))[:40]
            if not bid:
                return []
            hp = _num(b.get("health"), 100.0)
            state = str(b.get("state", ""))[:20]
            self.bots[bid] = {"id": bid, "pos": (_num(b.get("x")), _num(b.get("y")), _num(b.get("z"))),
                              "hp": max(0.0, hp), "state": state, "alive": hp > 0 and state != "DEAD"}
            return []
        if kind != "telemetry":
            return []
        p = data.get("player") or {}
        pos = (_num(p.get("x")), _num(p.get("y")), _num(p.get("z")))
        hp = max(0.0, _num(p.get("health"), 100.0))
        out = []
        if not self.started:
            if not self.bots:
                return []
            roster = [{"bot_id": bid, "type": "BOT", "max_hp": 100.0} for bid in self.bots]
            ms = MatchStart.model_validate({"type": "match_start", "match_id": LEGACY_MATCH_ID, "level": 1,
                                            "round_duration": 300.0, "player_max_hp": max(100.0, hp),
                                            "roster": roster})
            out += [m for m in self.session.handle(ms) if m.get("type") in ("bot_order", "ai_persona")]
            self.started = True
            self.t0 = time.monotonic()
        t = self._t()
        items = []
        if self.last_hp is not None and hp < self.last_hp:
            alive = [b for b in self.bots.values() if b["alive"]]
            src = min(alive, key=lambda b: math.dist(b["pos"], pos))["id"] if alive else None
            items.append({"t": t, "kind": "damage_taken", "amount": self.last_hp - hp, "source": src})
        if hp <= 0 and (self.last_hp or 0) > 0:
            items.append({"t": t, "kind": "death"})
        shooting = bool(p.get("is_shooting", False))
        if shooting and not self.was_shooting:
            items.append({"t": t, "kind": "shot"})
        self.was_shooting = shooting
        self.last_hp = hp
        if items:
            self.seq += 1
            out += self.session.handle(Events.model_validate({"type": "events", "seq": self.seq, "items": items}))
        st = State.model_validate({"type": "state", "t": t,
                                   "player": {"pos": pos, "hp": min(hp, 10_000.0)},
                                   "bots": [{"id": b["id"], "pos": b["pos"], "hp": min(b["hp"], 10_000.0),
                                             "alive": b["alive"], "state": b["state"]}
                                            for b in list(self.bots.values())[:16]]})
        out += self.session.handle(st)
        return [m for m in out if m.get("type") in ("bot_order", "ai_persona")]


def make_legacy_session(hub):
    from server.session import MatchSession
    return MatchSession(hub, "ue5", UE5, None, "legacy-neuralai", legacy=True)
