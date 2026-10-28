"""A headless GameSim match that talks to the brain server over a WebSocket.

Used by tools/mock_client.py (web/sim roles, Pygame frame) and tools/mock_ue_client.py
(UE5 frame in cm with Z up, protocol v1 or the legacy shim).
"""
from __future__ import annotations

import json
import math
import os
import time
import uuid

from brain.coords import PYGAME, UE5, WorldFrame
from sim.agents import make_agent
from sim.game import DT, GameSim

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY_EVENTS_PER_BATCH = 5


def read_key(name: str) -> str:
    with open(os.path.join(ROOT, "data", name), "r", encoding="utf-8") as fh:
        return fh.read().strip()


def get_consent_token(base_http: str, consent_version: str = "2026-10-v1") -> tuple[str, str]:
    import httpx
    anon = str(uuid.uuid4())
    r = httpx.post(f"{base_http}/v1/consent", json={"anon_id": anon, "consent_version": consent_version}, timeout=10)
    r.raise_for_status()
    return anon, r.json()["token"]


class SimClient:
    def __init__(self, ws, frame: WorldFrame, mode: str = "v1", seed: int = 1, archetype: str = "RUSHER",
                 skill: float = 0.6, level: int = 1, realtime: float = 0.0, verbose: bool = True,
                 round_duration: float = 180.0):
        self.ws = ws
        self.frame = frame
        self.mode = mode           # "v1" or "legacy"
        self.sim = GameSim(seed, level=level, round_duration=round_duration)
        self.agent = make_agent(archetype, skill, seed + 1)
        self.realtime = realtime   # 1.0 = real time, 0 = as fast as possible
        self.verbose = verbose
        self.log: list = []
        self.counts = {"plan": 0, "orders": 0, "order_items": 0, "broadcast": 0, "error": 0, "bot_order": 0,
                       "ai_persona": 0}
        self.targets_client: list = []
        self.summary = None

    # ----------------------------------------------------------- frame helpers
    def to_client(self, x: float, y: float, z: float) -> list[float]:
        return [round(v, 3) for v in self.frame.from_brain(x, y, z)]

    def to_brain_ground(self, p) -> tuple[float, float]:
        return self.frame.ground_to_brain(p)

    def _send(self, msg: dict) -> None:
        self.ws.send(json.dumps(msg))

    # --------------------------------------------------------------- messages
    def match_start(self) -> None:
        sim = self.sim
        if self.mode == "legacy":
            for b in sim.bots:
                self._send({"type": "bot_state", "bot": self._legacy_bot(b)})
            return
        cover = [self.to_client(x, 0.0, z) for x, z in sim.grid.cover_points[:4000]]
        self._send({"type": "match_start", "match_id": f"sim-{sim.seed}", "level": sim.level,
                    "map_seed": sim.seed, "round_duration": sim.round_duration,
                    "player_max_hp": sim.player.max_health,
                    "roster": [{"bot_id": str(b.id), "type": "BOT", "max_hp": b.max_health} for b in sim.bots],
                    "cover_points": cover,
                    "contested": [self.to_client(x, 0.0, z) for x, z in sim.contested[:64]],
                    "world_bounds": [self.to_client(0.0, 0.0, 0.0), self.to_client(800.0, 0.0, 600.0)]})

    def _legacy_bot(self, b) -> dict:
        x, y, z = self.to_client(b.x, b.y, b.z)
        return {"id": str(b.id), "x": x, "y": y, "z": z, "health": 100 if b.alive else 0,
                "state": "MOVING" if b.alive else "DEAD"}

    def _state(self) -> dict:
        sim, p = self.sim, self.sim.player
        if self.mode == "legacy":
            x, y, z = self.to_client(p.x, p.y, p.z)
            w = p.weapons[p.active_weapon_idx] if p.weapons else None
            return {"type": "telemetry", "player": {"x": x, "y": y, "z": z, "health": p.health,
                                                     "ammo": getattr(w, "current_ammo", 0), "is_shooting": False}}
        vel = self.to_client(p.vx, 0.0, p.vz)
        yaw = p.yaw if self.frame.up_axis == "y" else (p.yaw - 90.0) % 360.0
        return {"type": "state", "t": round(sim.t, 3),
                "player": {"pos": self.to_client(p.x, p.y, p.z), "vel": vel, "yaw": round(yaw, 2),
                           "pitch": round(p.pitch, 2), "hp": p.health, "near_cover": sim.player_near_cover},
                "bots": [{"id": str(b.id), "pos": self.to_client(b.x, b.y, b.z), "hp": b.health,
                          "ammo": b.ammo, "alive": b.alive} for b in sim.bots],
                "pickups": [{"ptype": k, "pos": self.to_client(x, 0.0, z)} for k, x, z in sim.pickups()]}

    @staticmethod
    def _event_item(ev: dict) -> dict | None:
        k = ev["kind"]
        item = {"t": round(ev["t"], 3), "kind": k}
        if k == "key":
            item["cat"] = ev["cat"]
        elif k in ("hit", "damage_dealt"):
            item["amount"] = ev["amount"]
        elif k == "damage_taken":
            item["amount"] = ev["amount"]
            item["source"] = str(ev["source"]) if ev.get("source") is not None else None
        elif k == "kill":
            item["target"] = str(ev.get("bot"))
        elif k == "pickup":
            item["ptype"] = ev.get("ptype")
        return item

    # ----------------------------------------------------------- incoming
    def _apply(self, m: dict) -> None:
        t = m.get("type")
        self.counts[t] = self.counts.get(t, 0) + 1
        self.log.append(m)
        sim = self.sim
        if t == "plan":
            sim.plan_params = {"aim_noise": m["aim_noise"], "fire_mult": m["fire_mult"], "lead": m["lead"]}
            if self.verbose:
                a = m.get("archetype") or {}
                print(f"  t={sim.t:6.1f} PLAN {m['plan_id']:<17} label={a.get('label')} p={m['propensity']:.2f} "
                      f"roles={m['roles']}")
        elif t == "orders":
            self.counts["order_items"] += len(m["orders"])
            for o in m["orders"]:
                self.targets_client.append((o["bot_id"], o["action"], o["target_pos"]))
                bx, bz = self.to_brain_ground(o["target_pos"])
                self._set_order(o["bot_id"], {"target": [bx, bz], "hold": o["hold"],
                                              "engage_range": o["engage_range_m"], "action": o["action"]})
        elif t == "bot_order":
            tp = m["target_position"]
            self.targets_client.append((m["bot_id"], m["action"], [tp["x"], tp["y"], tp["z"]]))
            bx, bz = self.to_brain_ground((tp["x"], tp["y"], tp["z"]))
            self._set_order(m["bot_id"], {"target": [bx, bz], "hold": False, "engage_range": 20.0,
                                          "action": m["action"]})
        elif t in ("broadcast", "ai_persona") and self.verbose:
            print(f"  t={sim.t:6.1f} {t.upper()}: {m['text']}")
        elif t == "error" and self.verbose:
            print(f"  ERROR {m}")
        elif t == "match_summary":
            self.summary = m

    def _set_order(self, bot_id: str, order: dict) -> None:
        for b in self.sim.bots:
            if str(b.id) == str(bot_id):
                b.order = order

    def _drain(self, timeout: float = 0.0) -> None:
        while True:
            try:
                raw = self.ws.recv(timeout=timeout)
            except TimeoutError:
                return
            self._apply(json.loads(raw))
            timeout = 0.0

    # ----------------------------------------------------------------- run
    def play(self) -> dict:
        sim = self.sim
        self.match_start()
        pending = []
        seq = 0
        wall0 = time.perf_counter()
        last_state_send = 0
        while not sim.outcome:
            inp = self.agent.act(sim, sim.t, DT)
            events = sim.step(inp)
            self.agent.notice_events(events, sim.t)
            for ev in events:
                it = self._event_item(ev)
                if it:
                    pending.append(it)
            if self.mode == "legacy":
                if sim.step_i % 4 == 0:      # legacy component: bot states every 0.2 s, telemetry with them
                    for b in sim.bots:
                        self._send({"type": "bot_state", "bot": self._legacy_bot(b)})
                    st = self._state()
                    st["player"]["is_shooting"] = any(e["kind"] == "shot" for e in pending)
                    pending = []
                    self._send(st)
            else:
                if sim.step_i % KEY_EVENTS_PER_BATCH == 0 and pending:
                    seq += 1
                    self._send({"type": "events", "seq": seq, "items": pending[:400]})
                    pending = pending[400:]
                if sim.step_i % 2 == 0:
                    self._send(self._state())
                    last_state_send += 1
            self._drain(0.0)
            if self.realtime > 0:
                target = sim.t / self.realtime          # realtime = speed-up factor (1.0 = real time)
                lag = target - (time.perf_counter() - wall0)
                if lag > 0:
                    time.sleep(lag)
            else:
                time.sleep(0.0005)
        if self.mode == "v1":
            if pending:
                self._send({"type": "events", "seq": seq + 1, "items": pending[:400]})
            self._send(self._state())
            self._send({"type": "match_end", "outcome": sim.outcome, "t": round(sim.t, 3)})
            deadline = time.time() + 10
            while self.summary is None and time.time() < deadline:
                self._drain(0.5)
        else:
            self._drain(0.5)
        return {"outcome": sim.outcome, "duration": round(sim.t, 1), "wall_s": round(time.perf_counter() - wall0, 2),
                "counts": self.counts, "summary": self.summary}
