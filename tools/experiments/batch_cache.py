# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6d3e3fc8da2b29afdce3
"""Batch-built answer base: many situations in one request (the user's idea), tested before it is trusted.

1. coverage  Generate situations from many simulated matches with different opponent styles (one
             tactic forced per match: rusher, flanker, camper, sniper, ...) and count how many distinct
             cache signatures (client/answer_cache.AnswerCache.key) they fall into as N grows.
             No model calls: this shows how many situations a cache really needs.
2. quality   For a sample of situations: ask the model one situation per request (as the game does),
             and again in batches of B numbered situations per request ("treat each separately").
             Compare the batch answers with the single answers (same intent / same first action),
             and the single answers with a second single answer (the model's own consistency).

    python -m tools.experiments.batch_cache coverage --matches 200
    python -m tools.experiments.batch_cache quality --model gemini:gemini-3.1-flash-lite --n 40 --batch 10,40 --rpm 10
Output: data/arch_compare/<run>/batch/
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import random
import re
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STYLES = ["RUSH", "FLANK", "HOLD_COVER", "SNIPE", "ADVANCE", "RETREAT", "GRAB_PICKUP", None]   # None: playbook


def gen_situations(matches: int, every_s: float = 0.5, seed0: int = 5000):
    """(text, features, hint, signature) from the AI's point of view, with fair perception (the
    user's and Kiro's arms). The opponent plays one forced tactic per match, or the playbook."""
    from client.answer_cache import AnswerCache
    from client.key_pilot_lab import LabOptions, situation_lab
    from client.pilot import Pilot
    from sim.fighters import FighterMatch
    from sim.game import DT
    o = LabOptions(parity=True, hint_noise=True, delay_lead=True)
    out = []
    for k in range(matches):
        seed = seed0 + k
        rng = random.Random(seed)
        m = FighterMatch(seed, [{"name": "Player", "team": 0}, {"name": "AI", "team": 1}])
        pl, ai = m.fighters
        pl.controller = Pilot(None, skill=rng.uniform(0.2, 0.9), seed=seed, name=pl.name, zone=m.zone,
                              zone_radius=m.zone_radius)
        ai.controller = Pilot(None, skill=rng.uniform(0.3, 0.8), seed=seed + 1, name=ai.name, zone=m.zone,
                              zone_radius=m.zone_radius)
        style = STYLES[k % len(STYLES)]
        if style is not None:
            pl.controller._set(style, "forced", "", "llm", 0.0)
            pl.controller._think = lambda view, t: None
        memory, last_shot, next_t = {}, {}, 1.0
        while not m.outcome:
            m.step({f.id: f.controller.act(m.view(f), m.t, DT) for f in m.fighters if f.alive})
            if any(ev["kind"] == "shot" for ev in pl.events):
                last_shot[pl.id] = m.t
            if ai.alive and pl.alive and m.sight_grid.los(ai.body.x, ai.body.z, pl.body.x, pl.body.z):
                memory[pl.id] = (pl.body.x, pl.body.z, m.t)
            if m.t >= next_t and ai.alive:
                next_t = m.t + every_s
                text, feats, hint, _vis = situation_lab(m.view(ai), m.t, memory, [], [], o, last_shot,
                                                        0.25, rng)
                out.append({"text": text, "feats": feats, "hint": hint, "sig": AnswerCache.key(feats),
                            "style": style or "PLAYBOOK"})
    return out


def coverage(a) -> None:
    t0 = time.perf_counter()
    sits = gen_situations(a.matches)
    seen, curve, counts = set(), [], {}
    for i, s in enumerate(sits, 1):
        seen.add(s["sig"])
        counts[s["sig"]] = counts.get(s["sig"], 0) + 1
        if i in (100, 300, 1000, 3000, 10000, 30000, 100000) or i == len(sits):
            curve.append({"situations": i, "signatures": len(seen)})
    top = sorted(counts.values(), reverse=True)
    total = len(sits)
    cum, share_top = 0, {}
    for i, c in enumerate(top, 1):
        cum += c
        for k in (10, 50, 100, 200, 500):
            if i == k:
                share_top[k] = round(cum / total, 3)
    res = {"matches": a.matches, "situations": total, "signatures": len(seen), "curve": curve,
           "share_of_situations_in_top_k_signatures": share_top,
           "signatures_seen_once": sum(1 for c in top if c == 1), "wall_s": round(time.perf_counter() - t0, 1)}
    out = os.path.join(ROOT, "data", "arch_compare", a.run, "batch")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "coverage.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(json.dumps(res))


BATCH_SYSTEM = """{rules}

BATCH MODE: you get several numbered situations from different moments and different matches.
They are NOT a sequence: treat every situation on its own, exactly as if it were the only one you got.
Answer with one line per situation, in order, in the form "<number>: <keys>", using the same key rules
as for a single situation (1 to 6 presses, aim keys first). Nothing else.

Examples of single situations and the right keys:
{examples}"""


def batch_messages(sits: list[dict]) -> list[dict]:
    from client.key_pilot import FEW_SHOT, SYSTEM_PROMPT
    ex = "\n\n".join(f"Situation:\n{u}\nKeys: {k}" for u, k in FEW_SHOT)
    user = "\n\n".join(f"Situation {i}:\n{s['text']}" for i, s in enumerate(sits, 1))
    return [{"role": "system", "content": BATCH_SYSTEM.format(rules=SYSTEM_PROMPT, examples=ex)},
            {"role": "user", "content": user + f"\n\nAnswer all {len(sits)} situations now, one line each."}]


def parse_batch(text: str, n: int) -> dict[int, list[str]]:
    from client.key_pilot import KeyStreamParser
    out, pending = {}, None
    for line in text.splitlines():
        line = line.strip().strip("*`")
        if not line:
            continue
        mm = re.match(r"(?:situation\s*)?(\d+)\s*[:.)\-]\s*(.*)$", line, re.I)
        if mm:
            i, rest = int(mm.group(1)), mm.group(2)
            rest = re.sub(r"^(?:situation\s*\d+\s*[:.)\-]\s*)", "", rest, flags=re.I)   # "situation 1: situation 1: ..."
            if not rest.strip():
                pending = i                          # "Situation 3:" on its own line: keys on the next line
                continue
        elif pending is not None:
            i, rest = pending, line
        else:
            continue
        pending = None
        if 1 <= i <= n and i not in out:
            keys = [("+" if c else "") + k for k, c in KeyStreamParser().feed(rest + "\n")]
            if keys:
                out[i] = keys
    return out


def ask_single(engine, text: str) -> tuple[list[str], float | None, float]:
    from client.key_pilot import GRAMMAR, MAX_TOKENS, KeyStreamParser, few_shot_messages
    p, keys, first, t0 = KeyStreamParser(), [], None, time.perf_counter()
    with contextlib.closing(engine.stream(few_shot_messages(text), max_tokens=MAX_TOKENS, grammar=GRAMMAR,
                                          stop=["\n"], temperature=0.3)) as it:
        for piece in it:
            for k, c in p.feed(piece):
                if first is None:
                    first = time.perf_counter() - t0
                keys.append(("+" if c else "") + k)
            if p.done:
                break
    return keys, first, time.perf_counter() - t0


def ask_batch(engine, sits: list[dict]) -> tuple[dict, float, str]:
    t0 = time.perf_counter()
    with contextlib.closing(engine.stream(batch_messages(sits), max_tokens=40 * len(sits) + 50,
                                          temperature=0.3)) as it:
        raw = "".join(it)
    return parse_batch(raw, len(sits)), time.perf_counter() - t0, raw


def quality(a) -> None:
    from client.answer_cache import first_action, intent_of
    from tools.experiments.arch_compare import make_model, tag_of
    engine, _remote = make_model(a.model)
    gap = 60.0 / a.rpm if a.rpm else 0.0
    last = [0.0]

    def pace():
        w = gap - (time.perf_counter() - last[0])
        if w > 0:
            time.sleep(w)
        last[0] = time.perf_counter()
    sits = gen_situations(24)
    rng = random.Random(11)
    by_sig = {}
    for s in sits:
        by_sig.setdefault(s["sig"], []).append(s)
    sample = [rng.choice(v) for v in by_sig.values()]          # one per signature: spread over situations
    rng.shuffle(sample)
    sample = sample[:a.n]
    rows = [{"sig": s["sig"], "style": s["style"]} for s in sample]
    for i, s in enumerate(sample):
        pace()
        try:
            keys, first, total = ask_single(engine, s["text"])
        except Exception as exc:  # noqa: BLE001
            keys, first, total = [], None, 0.0
            rows[i]["error"] = f"{type(exc).__name__}: {exc}"[:160]
        rows[i].update(single=keys, single_first_s=first, single_total_s=round(total, 3))
        if i < a.repeat:
            pace()
            try:
                k2, _f, _t = ask_single(engine, s["text"])
            except Exception:  # noqa: BLE001
                k2 = []
            rows[i]["single2"] = k2
    batches = []
    for b in [int(x) for x in a.batch.split(",")]:
        for j in range(0, len(sample), b):
            chunk = sample[j:j + b]
            pace()
            try:
                got, wall, raw = ask_batch(engine, chunk)
                err = ""
            except Exception as exc:  # noqa: BLE001
                got, wall, raw, err = {}, 0.0, "", f"{type(exc).__name__}: {exc}"[:160]
            batches.append({"batch": b, "size": len(chunk), "answered": len(got), "wall_s": round(wall, 2),
                            "error": err, "raw_head": raw[:300]})
            for i, keys in got.items():
                rows[j + i - 1][f"batch{b}"] = keys

    def agree(x, y, f):
        pairs = [(r[x], r[y]) for r in rows if r.get(x) and r.get(y)]
        return (round(sum(f(p, q) for p, q in pairs) / len(pairs), 3) if pairs else None), len(pairs)
    same = lambda p, q: intent_of(p) == intent_of(q)                     # noqa: E731
    first = lambda p, q: first_action(intent_of(p)) == first_action(intent_of(q))   # noqa: E731
    res = {"model": a.model, "n": len(sample), "single_valid": sum(1 for r in rows if r.get("single")),
           "self_consistency_intent": agree("single", "single2", same),
           "self_consistency_first": agree("single", "single2", first), "batches": batches}
    for b in [int(x) for x in a.batch.split(",")]:
        res[f"batch{b}_answered"] = sum(1 for r in rows if r.get(f"batch{b}"))
        res[f"batch{b}_vs_single_intent"] = agree("single", f"batch{b}", same)
        res[f"batch{b}_vs_single_first"] = agree("single", f"batch{b}", first)
        bb = [x for x in batches if x["batch"] == b and x["answered"]]
        res[f"batch{b}_wall_per_answer_s"] = round(sum(x["wall_s"] for x in bb) / max(1, sum(x["answered"] for x in bb)), 3)
    lat = sorted(r["single_total_s"] for r in rows if r.get("single"))
    res["single_answer_p50_s"] = lat[len(lat) // 2] if lat else None
    out = os.path.join(ROOT, "data", "arch_compare", a.run, "batch")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"quality_{tag_of(a.model)}.json"), "w", encoding="utf-8") as fh:
        json.dump({"summary": res, "rows": rows}, fh, indent=2)
    print(json.dumps(res))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["coverage", "quality", "within", "build"])
    ap.add_argument("--per-sig", type=int, default=5)
    ap.add_argument("--top", type=int, default=500)
    ap.add_argument("--matches", type=int, default=200)
    ap.add_argument("--model", default="local:qwen2.5-1.5b-instruct-q4_k_m.gguf")
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--repeat", type=int, default=20, help="situations asked twice singly (self-consistency)")
    ap.add_argument("--batch", default="10,40")
    ap.add_argument("--rpm", type=float, default=0.0)
    ap.add_argument("--run", default="r2")
    a = ap.parse_args()
    if a.what == "within":
        within(a.model, a.n, a.rpm, a.run)
    elif a.what == "build":
        build(a.model, a.per_sig, a.top, int(a.batch.split(",")[-1]), a.rpm, a.run)
    else:
        coverage(a) if a.what == "coverage" else quality(a)


def build(model: str, per_sig: int, top: int, batch: int, rpm: float, run: str, matches: int = 60) -> dict:
    """Build both answer bases (signature counts and nearest-neighbour items) from batched requests:
    the `top` most common signatures, up to `per_sig` situations each, `batch` situations per request."""
    from client.answer_cache import AnswerCache, KnnCache, intent_of
    from tools.experiments.arch_compare import make_model, tag_of
    engine, _r = make_model(model)
    sits = gen_situations(matches, seed0=7000)                   # other seeds than the matches use
    by_sig = {}
    for s in sits:
        by_sig.setdefault(s["sig"], []).append(s)
    rng = random.Random(5)
    chosen = []
    for sig, v in sorted(by_sig.items(), key=lambda kv: -len(kv[1]))[:top]:
        chosen += rng.sample(v, min(per_sig, len(v)))
    rng.shuffle(chosen)
    sig_cache, knn = AnswerCache(tag_of(model)), KnnCache(tag_of(model))
    gap, last, t0 = (60.0 / rpm if rpm else 0.0), 0.0, time.perf_counter()
    requests = answered = errors = 0
    for j in range(0, len(chosen), batch):
        chunk = chosen[j:j + batch]
        w = gap - (time.perf_counter() - last)
        if w > 0:
            time.sleep(w)
        last = time.perf_counter()
        requests += 1
        try:
            if batch == 1:                                    # small local models: one situation per request
                keys, _f, _t = ask_single(engine, chunk[0]["text"])
                got = {1: keys} if keys else {}
            else:
                got, _wall, _raw = ask_batch(engine, chunk)
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print("batch failed:", f"{type(exc).__name__}: {exc}"[:160], flush=True)
            continue
        for i, keys in got.items():
            s = chunk[i - 1]
            sig_cache.observe(s["sig"], keys, s["hint"])
            knn.add(KnnCache.key(s["feats"]), intent_of(keys))
            answered += 1
        print(f"batch {requests}: {len(got)}/{len(chunk)} answered, {answered} total", flush=True)
    sig_cache.stats.clear()
    out = os.path.join(ROOT, "data", "arch_compare", run, "batch")
    os.makedirs(out, exist_ok=True)
    sig_cache.save(os.path.join(out, f"base_{tag_of(model)}_sig.json"))
    knn.save(os.path.join(out, f"base_{tag_of(model)}_knn.json"))
    res = {"model": model, "situations": len(chosen), "signatures": len({s["sig"] for s in chosen}),
           "requests": requests, "errors": errors, "answered": answered,
           "servable_signatures": sig_cache.summary()["servable"], "wall_s": round(time.perf_counter() - t0, 1)}
    with open(os.path.join(out, f"base_{tag_of(model)}.json"), "w", encoding="utf-8") as fh:
        json.dump(res, fh, indent=2)
    print(json.dumps(res))
    return res


def within(model: str, pairs: int, rpm: float, run: str) -> dict:
    """The cache serves one answer for every situation with the same signature. How often does the
    model give the same answer to two DIFFERENT situations that share a signature? That is the
    ceiling on how often a served cache answer can match what the live model would have said."""
    from client.answer_cache import first_action, intent_of
    from tools.experiments.arch_compare import make_model, tag_of
    engine, _r = make_model(model)
    sits = gen_situations(24)
    by_sig = {}
    for s in sits:
        by_sig.setdefault(s["sig"], []).append(s)
    rng = random.Random(3)
    sigs = [k for k, v in by_sig.items() if len(v) >= 2]
    rng.shuffle(sigs)
    gap, last, rows = (60.0 / rpm if rpm else 0.0), 0.0, []
    for sig in sigs[:pairs]:
        a_, b_ = rng.sample(by_sig[sig], 2)
        got = []
        for s in (a_, b_):
            w = gap - (time.perf_counter() - last)
            if w > 0:
                time.sleep(w)
            last = time.perf_counter()
            try:
                got.append(ask_single(engine, s["text"])[0])
            except Exception:  # noqa: BLE001
                got.append([])
        if got[0] and got[1]:
            rows.append({"sig": sig, "a": got[0], "b": got[1], "same": intent_of(got[0]) == intent_of(got[1]),
                         "first": first_action(intent_of(got[0])) == first_action(intent_of(got[1]))})
    res = {"model": model, "pairs": len(rows), "same_intent": round(sum(r["same"] for r in rows) / max(1, len(rows)), 3),
           "same_first": round(sum(r["first"] for r in rows) / max(1, len(rows)), 3)}
    out = os.path.join(ROOT, "data", "arch_compare", run, "batch")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"within_{tag_of(model)}.json"), "w", encoding="utf-8") as fh:
        json.dump({"summary": res, "rows": rows}, fh, indent=2)
    print(json.dumps(res))
    return res


if __name__ == "__main__":
    main()
