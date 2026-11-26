# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-57fe340da5fa3d88ee7f
"""Several LLM fighters at once on one GPU: one shared engine (the game today: fighters on the same
profile share one llama.cpp instance and its lock) against one engine per fighter (the panel's N2/O5
and Kiro's plan). Each fighter thread sends key-mode requests back to back, using real situations from
the arena; the time to the first key is what a fighter waits.

    python -m tools.experiments.slot_bench --model qwen2.5-1.5b-instruct-q4_k_m.gguf --fighters 1,2,4 --requests 15
Output: data/arch_compare/<run>/slot_bench.json
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def situations(n: int) -> list[str]:
    from client.key_pilot import situation
    from client.pilot import Pilot
    from sim.fighters import FighterMatch
    from sim.game import DT
    m = FighterMatch(77, [{"name": "Rex"}, {"name": "AI"}])
    for f in m.fighters:
        f.controller = Pilot(None, seed=77 + f.id, name=f.name, zone=m.zone, zone_radius=m.zone_radius)
    me, out = m.fighters[1], []
    while len(out) < n:
        for _ in range(10):
            m.step({f.id: f.controller.act(m.view(f), m.t, DT) for f in m.fighters if f.alive})
        if me.alive:
            out.append(situation(m.view(me), m.t, {}, [], []))
    return out


def one_request(engine, text: str) -> tuple[float | None, float]:
    from client.key_pilot import GRAMMAR, MAX_TOKENS, KeyStreamParser, few_shot_messages
    parser, first, t0 = KeyStreamParser(), None, time.perf_counter()
    with contextlib.closing(engine.stream(few_shot_messages(text), max_tokens=MAX_TOKENS, grammar=GRAMMAR,
                                          stop=["\n"], temperature=0.3)) as it:
        for piece in it:
            if parser.feed(piece) and first is None:
                first = time.perf_counter() - t0
            if parser.done:
                break
    return first, time.perf_counter() - t0


def run(engines: list, n_fighters: int, sits: list[str], requests: int) -> dict:
    firsts, totals = [], []
    lock = threading.Lock()

    def fighter(i):
        eng = engines[i % len(engines)]
        one_request(eng, sits[0])                      # warm the prefix, as the game's briefing does
        for k in range(requests):
            f, t = one_request(eng, sits[(i * 7 + k) % len(sits)])
            with lock:
                if f is not None:
                    firsts.append(f)
                totals.append(t)
    ths = [threading.Thread(target=fighter, args=(i,)) for i in range(n_fighters)]
    t0 = time.perf_counter()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    firsts.sort()
    totals.sort()

    def q(xs, p):
        return round(xs[min(len(xs) - 1, int(p * len(xs)))], 4) if xs else None
    return {"fighters": n_fighters, "engines": len(engines), "requests": len(totals), "wall_s": round(time.perf_counter() - t0, 2),
            "first_p50_s": q(firsts, 0.5), "first_p95_s": q(firsts, 0.95), "answer_p50_s": q(totals, 0.5),
            "answer_p95_s": q(totals, 0.95)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5-1.5b-instruct-q4_k_m.gguf")
    ap.add_argument("--fighters", default="1,2,4")
    ap.add_argument("--requests", type=int, default=15)
    ap.add_argument("--run", default=time.strftime("%Y%m%d"))
    a = ap.parse_args()
    from brain.llm.engine import LlamaEngine
    path = os.path.join(ROOT, "models", a.model)
    sits = situations(40)
    ns = [int(x) for x in a.fighters.split(",")]
    rows = []
    shared = LlamaEngine(path)
    for n in ns:
        r = run([shared], n, sits, a.requests)
        r["mode"] = "shared engine (today)"
        rows.append(r)
        print(json.dumps(r), flush=True)
    own = [shared] + [LlamaEngine(path) for _ in range(max(ns) - 1)]
    for n in ns:
        r = run(own[:n], n, sits, a.requests)
        r["mode"] = "one engine per fighter"
        rows.append(r)
        print(json.dumps(r), flush=True)
    out = os.path.join(ROOT, "data", "arch_compare", a.run, "slot_bench.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"model": a.model, "rows": rows}, fh, indent=2)
    print("saved", out)


if __name__ == "__main__":
    main()
