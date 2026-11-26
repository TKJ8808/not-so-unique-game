# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-2b6acf418493b89c4b20
"""Protocol v1 messages for a GameSim-based client (see docs/protocol_v1.md).

Same message shapes as tools/sim_client.py (the mock client that was load-tested), written
as plain functions so the desktop and browser clients can share them.
"""
from __future__ import annotations

from brain.coords import PYGAME, WorldFrame
from settings import WORLD_DEPTH, WORLD_WIDTH

EVENT_KINDS = {"key", "shot", "hit", "damage_dealt", "damage_taken", "pickup", "kill", "death"}
MAX_EVENTS = 400


def _v(frame: WorldFrame, x: float, y: float, z: float) -> list[float]:
    return [round(c, 3) for c in frame.from_brain(x, y, z)]


def hello(role: str, client_version: str, api_key: str | None = None, token: str | None = None,
          frame: WorldFrame = PYGAME, resume_session: str | None = None, llm: dict | None = None) -> dict:
    """api_key: the server's client key (trusted desktop/sim clients). llm: the player's own model,
    {"preset", "model", "api_key"}, used by the server for this session only."""
    m = {"type": "hello", "protocol": 1, "role": role, "client_version": client_version,
         "world": {"units_per_meter": frame.units_per_meter, "up_axis": frame.up_axis}}
    if api_key:
        m["api_key"] = api_key
    if token:
        m["token"] = token
    if llm:
        m["llm"] = {"preset": llm["preset"], "model": llm["model"], "api_key": llm["api_key"]}
    if resume_session:
        m["resume_session"] = resume_session
    return m


def _spread(points: list, limit: int) -> list:
    """At most `limit` points, spread evenly over the list (not just the first ones)."""
    if len(points) <= limit:
        return list(points)
    step = len(points) / float(limit)
    return [points[int(i * step)] for i in range(limit)]


def match_start(sim, match_id: str, frame: WorldFrame = PYGAME, max_cover: int = 4000) -> dict:
    """max_cover limits the cover points sent (the browser build sends fewer: its JavaScript
    bridge is slow with very large strings)."""
    return {"type": "match_start", "match_id": match_id, "level": sim.level, "map_seed": sim.seed,
            "round_duration": sim.round_duration, "player_max_hp": sim.player.max_health,
            "roster": [{"bot_id": str(b.id), "type": "BOT", "max_hp": b.max_health} for b in sim.bots],
            "cover_points": [[round(c, 1) for c in _v(frame, x, 0.0, z)]
                             for x, z in _spread(sim.grid.cover_points, max_cover)],
            "contested": [_v(frame, x, 0.0, z) for x, z in sim.contested[:64]],
            "world_bounds": [_v(frame, 0.0, 0.0, 0.0), _v(frame, WORLD_WIDTH, 0.0, WORLD_DEPTH)]}


def state(sim, frame: WorldFrame = PYGAME) -> dict:
    p = sim.player
    yaw = p.yaw if frame.up_axis == "y" else (p.yaw - 90.0) % 360.0
    w = p.weapons[p.active_weapon_idx] if p.weapons else None
    return {"type": "state", "t": round(sim.t, 3),
            "player": {"pos": _v(frame, p.x, p.y, p.z), "vel": _v(frame, p.vx, 0.0, p.vz), "yaw": round(yaw, 2),
                       "pitch": round(p.pitch, 2), "hp": max(0.0, p.health),
                       "ammo": getattr(w, "current_ammo", None), "near_cover": bool(sim.player_near_cover)},
            "bots": [{"id": str(b.id), "pos": _v(frame, b.x, b.y, b.z), "hp": max(0.0, b.health), "ammo": b.ammo,
                      "alive": b.alive} for b in sim.bots],
            "pickups": [{"ptype": k, "pos": _v(frame, x, 0.0, z)} for k, x, z in sim.pickups()]}


def event_item(ev: dict) -> dict | None:
    k = ev.get("kind")
    if k not in EVENT_KINDS:
        return None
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


def match_end(sim, outcome: str | None = None) -> dict:
    return {"type": "match_end", "outcome": outcome or sim.outcome or "abort", "t": round(sim.t, 3)}


def bot_order(o: dict, frame: WorldFrame = PYGAME) -> dict:
    """Server order (client frame) -> the order dict SimBot executes (brain frame, meters)."""
    bx, bz = frame.ground_to_brain(o["target_pos"])
    return {"target": [bx, bz], "hold": bool(o.get("hold", False)),
            "engage_range": float(o.get("engage_range_m", 20.0)), "action": o.get("action", "ATTACK"),
            "role": o.get("role")}
