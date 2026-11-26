# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-71167b008503c9fcd067
"""Benchmark the LLM commander on fixture game states taken from the simulator.

    python -m tools.llm_bench --states 20                      # quick validity check
    python -m tools.llm_bench --states 60 --modes roster,generic,free
    python -m tools.llm_bench --model models\\qwen2.5-3b-instruct-q4_k_m.gguf --states 40

Modes:
  roster  - per-request grammar: fixed bot order and IDs, role-limited actions (what the server uses)
  generic - one grammar for every request (any bot_id string, any action from the full list)
  free    - no grammar, the JSON format is only asked for in the prompt
Writes data/llm_bench/<name>.json and docs/report/llm_bench.md (all runs found in data/llm_bench/).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import random
import statistics
import time

from brain.archetypes import ARCHETYPES, ArchetypeModel
from brain.features import CONTEXT_DIM, FeatureStats
from brain.llm.commander import (SYSTEM_PROMPT, PromptContext, build_prompt, chatml, matching_doctrine,
                                 request_schema, validate_output)
from brain.match_brain import BrainConfig, MatchBrain, SessionState
from brain.plans import PLAN_NAMES, PlanState, generate_orders
from brain.policy import make_policy
from sim.agents import make_agent
from sim.game import DT, SAMPLE_EVERY, GameSim

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, "data", "llm_bench")
REPORT = os.path.join(ROOT, "docs", "report", "llm_bench.md")


def _playbook_rules() -> list:
    try:
        from rag_system.tactical_db import TacticalDB
        return TacticalDB(os.path.join(ROOT, "rag_system", "tactical_playbook.json")).rules
    except Exception:
        return []


def fixture_states(n: int, seed: int = 7) -> list[PromptContext]:
    """n prompt contexts from simulated matches (random plans, all archetypes, mixed skill)."""
    rng = random.Random(seed)
    stats, arch = FeatureStats.load(), ArchetypeModel.load()
    rules = _playbook_rules()
    out: list[PromptContext] = []
    k = 0
    while len(out) < n:
        a = ARCHETYPES[k % len(ARCHETYPES)]
        k += 1
        sim = GameSim(rng.randrange(1, 2 ** 31 - 1), level=rng.choice([1, 2, 3]))
        agent = make_agent(a, rng.uniform(0.2, 0.9), rng.randrange(1, 10 ** 6))
        pol = make_policy("random", PLAN_NAMES, CONTEXT_DIM, seed=rng.randrange(10 ** 6))
        brain = MatchBrain(pol, stats, arch, BrainConfig(learn=False), SessionState(), match_id=f"bench{k}")
        brain.start_match(0.0, sim.level, sim.round_duration, sim.grid.cover_points, sim.contested)
        brain.on_state(sim.state_sample())
        brain.set_pickups(sim.pickups())
        next_capture = rng.uniform(15.0, 30.0)
        while not sim.outcome and len(out) < n:
            res = brain.tick(sim.t)
            if "plan" in res:
                pl = res["plan"]
                sim.plan_params = {"aim_noise": pl["aim_noise"], "fire_mult": pl["fire_mult"], "lead": pl["lead"]}
            if "orders" in res:
                sim.apply_orders(res["orders"])
            ev = sim.step(agent.act(sim, sim.t, DT))
            agent.notice_events(ev, sim.t)
            for e in ev:
                brain.on_event(e)
            if sim.step_i % SAMPLE_EVERY == 0:
                brain.on_state(sim.state_sample())
                brain.set_pickups(sim.pickups())
            if sim.t >= next_capture and brain.latest is not None:
                next_capture = sim.t + rng.uniform(12.0, 25.0)
                view = brain.tactical_view(sim.t)
                tmpl = generate_orders(brain.plan, view, PlanState(brain.plan))
                if not tmpl:
                    continue
                lat = brain.latest
                alive = [b for b in view.bots if b["alive"]]
                label = brain.info.get("archetype")
                gs = {"player_health": lat["hp"], "player_near_cover": bool(lat["near_cover"]),
                      "bot_health": min((b["hp"] for b in alive), default=100),
                      "bot_health_avg": sum(b["hp"] for b in alive) / max(1, len(alive)),
                      "outnumbered": len(alive) < 2, "player_aggressive": label == "RUSHER",
                      "player_camping": label == "CAMPER"}
                out.append(PromptContext(plan=brain.plan, archetype=label, archetype_scores=brain.info.get("scores"),
                                         signals=arch.signals(brain.session.z_ema) if brain.session.z_ema else [],
                                         propensity=brain.prop, ucb=brain.ucb, view=view, template=tmpl,
                                         doctrine=matching_doctrine(rules, gs)))
    return out


def run_mode(engine, states, mode: str) -> dict:
    rows = []
    for ctx in states:
        prompt = chatml(SYSTEM_PROMPT, build_prompt(ctx))
        t0 = time.perf_counter()
        if mode == "roster":
            raw = engine.generate(prompt, request_schema(ctx))
        elif mode == "generic":
            raw = engine.generate(prompt, None)
        else:
            raw = engine.generate(prompt, None, grammar=False)
        dt = time.perf_counter() - t0
        res = validate_output(raw, ctx)
        usage = getattr(engine, "last_usage", {}) or {}
        agree = None
        if res.ok:
            tmpl = {str(o.bot_id): o.action for o in ctx.template}
            agree = sum(1 for o in res.orders if tmpl.get(str(o.bot_id)) == o.action) / max(1, len(res.orders))
        rows.append({"ok": res.ok, "error": res.error, "latency_s": dt, "plan": ctx.plan,
                     "n_bots": len(ctx.template), "prompt_tokens": usage.get("prompt_tokens"),
                     "completion_tokens": usage.get("completion_tokens"), "agree_default": agree,
                     "broadcast": res.broadcast if res.ok else None, "raw": raw[:400]})
    lat = sorted(r["latency_s"] for r in rows)
    ok = [r for r in rows if r["ok"]]

    def pct(p):
        return lat[min(len(lat) - 1, int(p * len(lat)))]
    comp = [r["completion_tokens"] for r in rows if r["completion_tokens"]]
    errors = {}
    for r in rows:
        if not r["ok"]:
            key = r["error"].split(":")[0][:40]
            errors[key] = errors.get(key, 0) + 1
    return {"mode": mode, "n": len(rows), "valid": len(ok), "valid_rate": len(ok) / len(rows),
            "p50_s": pct(0.5), "p95_s": pct(0.95), "mean_s": statistics.mean(lat),
            "mean_prompt_tokens": statistics.mean(r["prompt_tokens"] for r in rows if r["prompt_tokens"])
            if any(r["prompt_tokens"] for r in rows) else None,
            "mean_completion_tokens": statistics.mean(comp) if comp else None,
            "tokens_per_s": (sum(comp) / sum(r["latency_s"] for r in rows if r["completion_tokens"])) if comp else None,
            "agree_default": statistics.mean(r["agree_default"] for r in ok) if ok else None,
            "errors": errors, "examples": [r["broadcast"] for r in ok[:5]], "rows": rows}


def write_report() -> None:
    runs = []
    for p in sorted(glob.glob(os.path.join(OUT_DIR, "*.json"))):
        with open(p, "r", encoding="utf-8") as fh:
            runs.append(json.load(fh))
    lines = ["# LLM Commander Benchmark", "",
             "Generated by `python -m tools.llm_bench`. Fixture states come from simulated matches with random "
             "plans; each state is one commander request (one order per living bot plus a broadcast). "
             "**Valid** means the reply parsed and passed every check in `brain/llm/commander.py::validate_output` "
             "(known bot IDs, one order per living bot, actions allowed for the bot's role).", "",
             "| run | model | GPU offload | other load | mode | states | valid rate | p50 s | p95 s | completion tokens | tokens/s | agrees with template action |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for run in runs:
        for m in run["modes"]:
            lines.append(f"| {run['name']} | {run['model']} | {run['gpu_offload']} | {run['load']} | {m['mode']} | {m['n']} | "
                         f"{m['valid_rate']:.3f} | {m['p50_s']:.2f} | {m['p95_s']:.2f} | "
                         f"{(m['mean_completion_tokens'] or 0):.0f} | {(m['tokens_per_s'] or 0):.0f} | "
                         f"{(m['agree_default'] if m['agree_default'] is not None else float('nan')):.2f} |")
    lines += ["", "## Failure reasons", ""]
    for run in runs:
        for m in run["modes"]:
            if m["errors"]:
                lines.append(f"- {run['name']} / {m['mode']}: " + ", ".join(f"{k} x{v}" for k, v in m["errors"].items()))
    lines += ["", "## Example broadcasts", ""]
    for run in runs[-1:]:
        for m in run["modes"]:
            for b in m["examples"][:3]:
                lines.append(f"- ({m['mode']}) {b}")
    lines += ["", "## Setup findings", "",
              "- **flash_attn is required on CUDA.** With llama-cpp-python 0.2.77, Qwen2 models on CUDA produce "
              "garbage ('GGGG', '!!!!') unless `flash_attn=True`. Grammar-constrained decoding then aborts the "
              "process with `GGML_ASSERT: !grammar->stacks.empty()`. `tools/llm_gpu_probe.py` reproduces this; "
              "`brain/llm/engine.py` and `llm_commander/qwen_engine.py` now enable flash attention.",
              "- **Grammar decoding is slower per token.** llama.cpp checks the grammar against the full "
              "151k-token vocabulary on the CPU for every token, so grammar modes run at roughly a quarter of "
              "free decoding's tokens per second. Free decoding is faster, but only about half of its answers "
              "are usable.",
              "- **What the roster grammar prevents:** the generic-grammar and free failures (missing bots, "
              "duplicate orders, playbook rule IDs such as BV007 used as bot IDs, actions outside the role) "
              "cannot occur under the roster grammar, which fixes the bot IDs and order and limits each "
              "action to the role.",
              "", "Notes:", "",
              "- 'Agrees with template action' is the share of bots whose LLM action equals the plan template's "
              "default action. The LLM may legitimately pick another allowed action, so this measures how much "
              "the LLM deviates, not correctness.",
              "- 'Other load' records whether the CPU was busy with simulation workers during the run; GPU "
              "inference still uses CPU threads for sampling and the grammar.",
              "- Latency includes prompt processing and grammar-constrained sampling for one request."]
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--states", type=int, default=20)
    ap.add_argument("--modes", default="roster")
    ap.add_argument("--model", default=None)
    ap.add_argument("--name", default=None)
    ap.add_argument("--load", default="idle", help="free-text note on other CPU load during the run")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    from brain.llm.engine import LlamaEngine
    engine = LlamaEngine(a.model)
    states = fixture_states(a.states, a.seed)
    engine.generate(chatml(SYSTEM_PROMPT, build_prompt(states[0])), request_schema(states[0]))  # warm-up
    modes = [run_mode(engine, states, m.strip()) for m in a.modes.split(",") if m.strip()]
    name = a.name or time.strftime("%Y%m%d_%H%M%S")
    os.makedirs(OUT_DIR, exist_ok=True)
    rec = {"name": name, "model": engine.model_name, "gpu_offload": engine.gpu, "load_s": round(engine.load_s, 2),
           "load": a.load, "states": a.states, "seed": a.seed, "temperature": engine.temperature,
           "max_tokens": engine.max_tokens, "modes": modes, "created": time.time()}
    with open(os.path.join(OUT_DIR, f"{name}.json"), "w", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    write_report()
    for m in modes:
        print(f"{m['mode']:<8} valid {m['valid']}/{m['n']} ({m['valid_rate']:.2f})  p50 {m['p50_s']:.2f}s  "
              f"p95 {m['p95_s']:.2f}s  completion tokens {m['mean_completion_tokens']}  "
              f"agree {m['agree_default']}  errors {m['errors']}")
    print("examples:", modes[0]["examples"][:3])


if __name__ == "__main__":
    main()
