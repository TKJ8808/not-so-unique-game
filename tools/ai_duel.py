# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c2ef0fc27794747a4a5c
"""Headless AI vs AI matches: any two (or more) AIs fight in the fighter arena, no window.

    python -m tools.ai_duel --list                                   # AIs found on this PC
    python -m tools.ai_duel                                          # playbook vs playbook
    python -m tools.ai_duel --ai gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf --ai none --matches 3
    python -m tools.ai_duel --ai <id> --ai <id> --pace pause         # wait for every model answer
    python -m tools.ai_duel --ai <id> --ai <id> --ai none --ai none  # free-for-all of four
    python -m tools.ai_duel --ai <id> --ai none --control keys --pace realtime   # the model presses keys

Pace: "realtime" plays at game speed (what a human would face), "pause" stops the clock while
a model thinks (pure decision quality, no speed pressure), "fast" never waits (models that
answer slowly fall back to the rules). Results go to data/ai_duels/<time>.json.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "ai_duels")


def run_match(profiles, seed: int, pace: str, kills: int, round_s: float, skill: float, teams=None,
              controls=None) -> dict:
    """controls: per fighter "tactics" or "keys" (keys: the model presses every key)."""
    from client.ai_profiles import engine_for
    from client.key_pilot import KeyPilot
    from client.pilot import DecisionWorker, Pilot
    from sim.fighters import FighterMatch
    from sim.game import DT
    specs = []
    names = Counter()
    for i, prof in enumerate(profiles):
        base = prof.short
        names[base] += 1
        specs.append({"name": base if names[base] == 1 else f"{base} #{names[base]}", "team": teams[i] if teams else i,
                      "info": prof.label})
    m = FighterMatch(seed, specs, kills_to_win=kills, round_s=round_s)
    for i, f in enumerate(m.fighters):
        eng = engine_for(profiles[i])
        if eng is not None and controls and controls[i] == "keys":
            f.controller = KeyPilot(eng, name=f.name, seed=seed * 13 + i, zone=m.zone, zone_radius=m.zone_radius)
            continue
        f.controller = Pilot(engine=eng, skill=skill, seed=seed * 13 + i, name=f.name, zone=m.zone,
                             zone_radius=m.zone_radius, worker=DecisionWorker(eng) if eng is not None else None)
    t0 = time.perf_counter()
    shots, hits = Counter(), Counter()             # per fighter, over all lives (a respawn makes a new body)
    while not m.outcome:
        inputs = {}
        for f in m.fighters:
            if f.alive:
                inputs[f.id] = f.controller.act(m.view(f), m.t, DT)
        m.step(inputs)
        for f in m.fighters:
            for ev in f.events:
                if ev["kind"] == "shot":
                    shots[f.id] += 1
                elif ev["kind"] == "hit":
                    hits[f.id] += 1
        if pace == "pause":
            for f in m.fighters:
                w = f.controller.worker
                while w is not None and w.busy:
                    time.sleep(0.01)
        elif pace == "realtime":
            lag = m.t - (time.perf_counter() - t0)
            if lag > 0:
                time.sleep(lag)
    for f in m.fighters:
        w = getattr(f.controller, "worker", None)
        if w is not None:
            w.close()
    return {"seed": seed, "outcome": m.outcome, "winner": m.winner, "duration_s": round(m.t, 1),
            "wall_s": round(time.perf_counter() - t0, 1),
            "fighters": [{"name": f.name, "ai": f.info, "kills": f.kills, "deaths": f.deaths,
                          "damage": round(f.damage), "shots": shots[f.id], "hits": hits[f.id],
                          "accuracy": round(hits[f.id] / shots[f.id], 3) if shots[f.id] else None,
                          "tactics": dict(Counter(x[1] for x in f.controller.history)),
                          **f.controller.stats()} for f in m.fighters],
            "feed": [line for _t, line in m.feed][-10:]}


def main() -> None:
    from client.ai_profiles import NONE_PROFILE, discover
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--ai", action="append", default=[], help="AI id from --list (repeat for each fighter)")
    ap.add_argument("--teams", default="", help="comma list of team numbers, e.g. 0,0,1,1 for 2 vs 2")
    ap.add_argument("--matches", type=int, default=1)
    ap.add_argument("--pace", choices=["realtime", "pause", "fast"], default="fast")
    ap.add_argument("--kills", type=int, default=5)
    ap.add_argument("--round-s", type=float, default=180.0)
    ap.add_argument("--skill", type=float, default=0.6)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--control", default="tactics",
                    help="tactics | keys, or a comma list per fighter (keys,tactics): keys = the model presses every key")
    a = ap.parse_args()
    found = discover()
    if a.list:
        for p in found:
            print(f"{p.id:<60} {p.label}  ({p.note})")
        return
    by_id = {p.id: p for p in found}
    ids = a.ai or ["none", "none"]
    if len(ids) == 1:
        ids.append("none")
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise SystemExit(f"unknown AI id(s): {missing}; see --list")
    profiles = [by_id[i] if i != "none" else NONE_PROFILE for i in ids]
    teams = [int(x) for x in a.teams.split(",")] if a.teams else None
    controls = a.control.split(",")
    controls = (controls * len(profiles))[:len(profiles)] if len(controls) == 1 else controls
    if len(controls) != len(profiles) or any(c not in ("tactics", "keys") for c in controls):
        raise SystemExit("--control: tactics or keys, once or once per fighter")
    seed0 = a.seed if a.seed is not None else random.randrange(1, 10 ** 6)
    results = []
    for k in range(a.matches):
        r = run_match(profiles, seed0 + k, a.pace, a.kills, a.round_s, a.skill, teams, controls)
        results.append(r)
        print(json.dumps(r, indent=2))
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, time.strftime("%Y%m%d_%H%M%S") + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"ais": ids, "pace": a.pace, "results": results}, fh, indent=2)
    print("saved", path)


if __name__ == "__main__":
    main()
