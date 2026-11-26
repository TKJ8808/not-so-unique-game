# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ea5c9758e57f957db5aa
"""Compare the AI-fighter architectures on the same seeds, in real time, against the playbook "player".

Arms (client/key_pilot_lab.py ARMS):
  base   the game today: the playbook stands in when the model's keys run out
  panel  the 10-agent panel's plan: no playbook (stand still), fair perception, reaction floor
  mine   Kiro's LLM-only low-latency plan: the panel's fairness + glide, delay lead, staggered requests
  user   the user's plan: "mine" + a per-model answer base built offline from the model's own play,
         served while the live answer is on its way, checked against it and updated

    python -m tools.experiments.arch_compare --model local:qwen2.5-1.5b-instruct-q4_k_m.gguf --seeds 4
    python -m tools.experiments.arch_compare --model gemini:gemini-3.1-flash-lite --seeds 2 --round-s 45
    python -m tools.experiments.arch_compare --model openrouter:<id> --probe 12     (latency/validity only)
    python -m tools.experiments.arch_compare --model nvidia:google/gemma-3-4b-it --arms panel,mine,user

Keys: gemini comes from the player's saved key (client.ai_profiles.get_key); openrouter from the
OPENROUTER_API_KEY environment variable. Keys are never written to the logs.
Output: data/arch_compare/<run>/<model>/ (one JSON per match, one JSONL of answers per match,
results.jsonl for the run). tools/experiments/arch_report.py turns a run into tables and charts.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "data", "arch_compare")
WINDOW_S = 20.0


def make_model(spec: str):
    kind, _, name = spec.partition(":")
    from brain.llm.providers import make_engine
    if kind == "local":
        return make_engine("local", model_path=os.path.join(ROOT, "models", name)), False
    if kind == "gemini":
        from client.ai_profiles import get_key
        return make_engine("gemini", model=name, api_key=get_key("gemini"), timeout_s=30.0), True
    if kind == "openrouter":
        return make_engine("openrouter", model=name, api_key=os.environ.get("OPENROUTER_API_KEY"), timeout_s=40.0), True
    if kind == "nvidia":                                  # the player's saved key for NVIDIA's API catalog
        from brain.llm.providers import OpenAICompatEngine
        from client.ai_profiles import get_key, key_name
        url = "https://integrate.api.nvidia.com/v1"
        return OpenAICompatEngine(url, name, api_key=get_key(key_name("custom", url)), timeout_s=40.0,
                                  preset="custom"), True
    raise SystemExit(f"model spec must be local:/gemini:/openrouter:, got {spec!r}")


def tag_of(spec: str) -> str:
    return spec.replace(":", "_").replace("/", "_")


KILLS_TO_WIN = 5


def _new_match(seed: int, round_s: float, ai_factory):
    from client.pilot import Pilot
    from sim.fighters import FighterMatch
    m = FighterMatch(seed, [{"name": "Player", "team": 0}, {"name": "AI", "team": 1}], kills_to_win=KILLS_TO_WIN,
                     round_s=round_s)
    pl, ai = m.fighters
    pl.controller = Pilot(None, skill=0.6, seed=seed * 13, name=pl.name, zone=m.zone, zone_radius=m.zone_radius)
    ai.controller = ai_factory(m, ai)
    return m, pl, ai


def play(m, pl, ai, pace: str, max_wall_s: float | None = None) -> dict:
    """Run one match. pace realtime: wall clock = game clock; pause: the game waits for every answer."""
    from sim.game import DT
    t0 = time.perf_counter()
    shots, hits = Counter(), Counter()
    win_dealt: dict[int, Counter] = {}
    kill_diff, diffs = 0, []
    while not m.outcome:
        inputs = {f.id: f.controller.act(m.view(f), m.t, DT) for f in m.fighters if f.alive}
        m.step(inputs)
        w = int(m.t // WINDOW_S)
        for f in m.fighters:
            for ev in f.events:
                k = ev["kind"]
                if k == "shot":
                    shots[f.id] += 1
                elif k == "hit":
                    hits[f.id] += 1
                elif k == "damage_dealt":
                    win_dealt.setdefault(w, Counter())[f.id] += ev["amount"]
                elif k == "kill":
                    kill_diff += 1 if f.id == ai.id else -1
                    diffs.append(kill_diff)
        if pace == "pause":
            c = ai.controller
            while getattr(c, "busy", False):
                time.sleep(0.005)
        else:
            lag = m.t - (time.perf_counter() - t0)
            if lag > 0:
                time.sleep(lag)
        if max_wall_s and time.perf_counter() - t0 > max_wall_s:
            break
    windows = []
    for w in range(int(m.t // WINDOW_S) + 1):
        c = win_dealt.get(w, Counter())
        da, dp = c[ai.id], c[pl.id]
        windows.append({"w": w, "ai_dealt": round(da), "player_dealt": round(dp),
                        "player_adv": round(dp / (da + dp), 3) if da + dp > 0 else None})
    combat = [x for x in windows if x["player_adv"] is not None]
    leads = sum(1 for a, b in zip(diffs, diffs[1:]) if (a > 0) != (b > 0) and a != 0 and b != 0)
    total_k = ai.kills + pl.kills
    return {"seed": m.seed, "outcome": m.outcome, "winner": m.winner, "duration_s": round(m.t, 1),
            "wall_s": round(time.perf_counter() - t0, 1),
            "ai": {"kills": ai.kills, "deaths": ai.deaths, "damage": round(ai.damage), "shots": shots[ai.id],
                   "hits": hits[ai.id], "hit_rate": round(hits[ai.id] / shots[ai.id], 4) if shots[ai.id] else None},
            "player": {"kills": pl.kills, "deaths": pl.deaths, "damage": round(pl.damage), "shots": shots[pl.id],
                       "hits": hits[pl.id], "hit_rate": round(hits[pl.id] / shots[pl.id], 4) if shots[pl.id] else None},
            "windows": windows,
            "fun": {"closeness": round(1 - abs(ai.kills - pl.kills) / max(1, total_k), 3),
                    "engagement": round(len(combat) / max(1, len(windows)), 3),
                    "competitive": round(sum(1 for x in combat if 0.35 <= x["player_adv"] <= 0.65) / len(combat), 3)
                    if combat else None,
                    "lead_changes": leads}}


def build_cache(engine, remote: bool, spec: str, answers: int, out_dir: str, round_s: float, min_gap_s: float = 0.0):
    """The user's answer base: the model plays (pause pace, so latency does not shape what it learns)
    until `answers` answers are stored."""
    from client.answer_cache import AnswerCache
    from client.key_pilot_lab import LabKeyPilot, options_for
    cache = AnswerCache(tag_of(spec))
    seed, built = 9001, []
    t0 = time.perf_counter()
    while cache.summary()["answers"] < answers and seed < 9040:
        def factory(m, f, _seed=seed):
            o = options_for("user", remote)
            o.gap, o.in_flight, o.cache, o.min_gap_s = "hold", 1, None, min_gap_s
            return LabKeyPilot(engine, o, name=f.name, seed=_seed, zone=m.zone, zone_radius=m.zone_radius)
        m, pl, ai = _new_match(seed, round_s, factory)
        c = ai.controller
        # every live answer goes into the base as it completes
        orig = c._finish_answer

        def finish(rec, _orig=orig):
            _orig(rec)
            if rec["keys"] and cache.summary()["answers"] < answers:
                cache.observe(cache.key(rec["feats"]), rec["keys"], rec["hint"])
        c._finish_answer = finish
        # rate-limited providers: real time, so the requests-per-minute cap does not let the game race ahead
        play(m, pl, ai, "realtime" if min_gap_s else "pause", max_wall_s=900)
        c.close()
        built.append({"seed": seed, "answers": len(c.log)})
        seed += 1
    cache.stats.clear()
    path = os.path.join(out_dir, "cache.json")
    cache.save(path)
    s = cache.summary()
    s.update(build_wall_s=round(time.perf_counter() - t0, 1), matches=built)
    with open(os.path.join(out_dir, "cache_build.json"), "w", encoding="utf-8") as fh:
        json.dump(s, fh, indent=2)
    print("cache built:", json.dumps(s)[:300], flush=True)
    return cache


def probe(engine, spec: str, n: int, out_dir: str) -> None:
    """Latency / validity / aim on n real situations (for models whose quota cannot cover matches)."""
    from client.key_pilot import test_key_pilot
    t0 = time.perf_counter()
    r = test_key_pilot(engine, n=n, seed=5)
    r["wall_s"] = round(time.perf_counter() - t0, 1)
    r["model"] = spec
    lat = sorted(x["first_key_s"] for x in r["rows"] if x["first_key_s"] is not None)
    tot = sorted(x["total_s"] for x in r["rows"] if x["ok"])
    r["first_key_p95_s"] = round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 3) if lat else None
    r["answer_p50_s"] = round(tot[len(tot) // 2], 3) if tot else None
    with open(os.path.join(out_dir, "probe.json"), "w", encoding="utf-8") as fh:
        json.dump(r, fh, indent=2)
    print(json.dumps({k: v for k, v in r.items() if k != "rows"}), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--arms", default="base,panel,mine,user")
    ap.add_argument("--seeds", type=int, default=4)
    ap.add_argument("--seed0", type=int, default=101)
    ap.add_argument("--round-s", type=float, default=60.0)
    ap.add_argument("--cache-answers", type=int, default=None)
    ap.add_argument("--probe", type=int, default=0)
    ap.add_argument("--kills", type=int, default=5, help="kills to win; raise it so matches last the whole round")
    ap.add_argument("--rpm", type=float, default=0.0, help="provider requests-per-minute cap (e.g. 20 for OpenRouter :free)")
    ap.add_argument("--sig-cache", default="", help="prebuilt signature base for the user arm (batch_cache build)")
    ap.add_argument("--knn-cache", default="", help="prebuilt nearest-neighbour base for the user2 arm (batch_cache build)")
    ap.add_argument("--run", default=time.strftime("%Y%m%d"))
    a = ap.parse_args()
    global KILLS_TO_WIN
    KILLS_TO_WIN = a.kills
    from client.answer_cache import AnswerCache
    from client.key_pilot_lab import LabKeyPilot, options_for
    out_dir = os.path.join(OUT, a.run, tag_of(a.model))
    os.makedirs(out_dir, exist_ok=True)
    engine, remote = make_model(a.model)
    info = getattr(engine, "info", lambda: {})()
    print("model", a.model, json.dumps(info)[:200], flush=True)
    if a.probe:
        probe(engine, a.model, a.probe, out_dir)
        return
    arms = a.arms.split(",")
    caches = {}
    if "user" in arms:
        path = a.sig_cache or os.path.join(out_dir, "cache.json")
        if os.path.exists(path):
            caches["user"] = AnswerCache.load(path)
        else:
            caches["user"] = build_cache(engine, remote, a.model, a.cache_answers or (120 if remote else 400), out_dir,
                                         a.round_s, 60.0 / a.rpm if a.rpm else 0.0)
    if "user2" in arms or "hybrid" in arms:
        from client.answer_cache import HybridCache, KnnCache
        if not a.knn_cache:
            raise SystemExit("--knn-cache: build it with  python -m tools.experiments.batch_cache build")
        if "user2" in arms:
            caches["user2"] = KnnCache.load(a.knn_cache)
        if "hybrid" in arms:
            caches["hybrid"] = HybridCache.load(a.knn_cache)
    results_path = os.path.join(OUT, a.run, "results.jsonl")
    for k in range(a.seeds):
        seed = a.seed0 + k
        for arm in arms:
            cache = caches.get(arm)
            o = options_for(arm, remote, cache)
            o.min_gap_s = 60.0 / a.rpm if a.rpm else 0.0

            def factory(m, f, _o=o, _seed=seed):
                return LabKeyPilot(engine, _o, name=f.name, seed=_seed, zone=m.zone, zone_radius=m.zone_radius)
            m, pl, ai = _new_match(seed, a.round_s, factory)
            time.sleep(2.0 if remote else 0.5)               # let the briefing (warm-up) finish
            r = play(m, pl, ai, "realtime")
            c = ai.controller
            c.close()
            r.update(model=a.model, arm=arm, remote=remote, stats=c.stats(),
                     cache=cache.summary() if cache is not None else None)
            base = os.path.join(out_dir, f"{arm}_s{seed}")
            with open(base + ".json", "w", encoding="utf-8") as fh:
                json.dump(r, fh, indent=2)
            with open(base + "_answers.jsonl", "w", encoding="utf-8") as fh:
                for rec in c.log:
                    fh.write(json.dumps(rec) + "\n")
            with open(results_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps({k2: v for k2, v in r.items() if k2 != "windows"}) + "\n")
            s = r["stats"]
            print(f"{a.model} {arm} seed {seed}: K{r['ai']['kills']}-D{r['ai']['deaths']} hit {r['ai']['hit_rate']} "
                  f"live {s['share']['live']:.0%} idle {s['share']['idle']:.0%} playbook {s['share']['playbook']:.0%} "
                  f"cache {s['share']['cache']:.0%} first {s['first_key_p50_s']} calls {s['calls']} "
                  f"err {s['errors']}", flush=True)
            if cache is not None:
                cache.save(os.path.join(out_dir, f"cache_{arm}.json"))   # the base keeps learning from play
    print("done", out_dir)


if __name__ == "__main__":
    main()
