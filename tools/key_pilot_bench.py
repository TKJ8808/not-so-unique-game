# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ba09d8c5d35a5e298615
"""How fast and how sensibly a model presses keys (client/key_pilot.py), on real arena situations.

    python -m tools.key_pilot_bench                                  # the local Qwen2.5-1.5B GGUF
    python -m tools.key_pilot_bench --model-path models\\qwen2.5-3b-instruct-q4_k_m.gguf
    python -m tools.key_pilot_bench --ai cloud:openai:<model>         # a cloud profile from the menu

Prints the time to the first key (what the fighter waits for) and the whole answer, per
situation, with the keys the model pressed. Results go to data/key_pilot_bench/<time>.json.
"""
from __future__ import annotations

import argparse
import json
import os
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "key_pilot_bench")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-path", default=None, help="GGUF file (default: the 1.5B model in models/)")
    ap.add_argument("--ai", default=None, help="an AI id from python -m tools.ai_duel --list instead of a GGUF")
    ap.add_argument("--states", type=int, default=12)
    ap.add_argument("--seed", type=int, default=3)
    ap.add_argument("--show", action="store_true", help="print each situation the model saw")
    a = ap.parse_args()
    from client.key_pilot import test_key_pilot
    if a.ai:
        from client.ai_profiles import discover, engine_for
        prof = next((p for p in discover() if p.id == a.ai), None)
        if prof is None:
            raise SystemExit(f"unknown AI id {a.ai!r}; see python -m tools.ai_duel --list")
        engine = engine_for(prof)
    else:
        from brain.llm.engine import LlamaEngine
        engine = LlamaEngine(a.model_path)
    test_key_pilot(engine, 1, a.seed)              # warm-up: loads the few-shot prefix into the cache
    t0 = time.perf_counter()
    rep = test_key_pilot(engine, a.states, a.seed + 1)
    for r in rep["rows"]:
        fk = f"{r['first_key_s'] * 1000:.0f} ms" if r["first_key_s"] is not None else "-"
        if a.show:
            print("\n" + r["situation"])
        print(f"first key {fk:>8}   whole answer {r['total_s'] * 1000:.0f} ms   keys: {r['keys'] or r['error']}")
    totals = sorted(r["total_s"] for r in rep["rows"])
    print(json.dumps({k: rep[k] for k in ("states", "valid", "aim_followed", "first_key_p50_s", "first_error")}
                     | {"answer_p50_s": round(totals[len(totals) // 2], 3), "wall_s": round(time.perf_counter() - t0, 1),
                        "engine": engine.info()}, indent=2))
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, time.strftime("%Y%m%d_%H%M%S") + ".json"), "w", encoding="utf-8") as fh:
        json.dump(dict(rep, engine=engine.info()), fh, indent=2)


if __name__ == "__main__":
    main()
