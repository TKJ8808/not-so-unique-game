# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-69253c4cb5311bf360b6
"""Test any LLM as the bot commander on real game states; save a keyless one as the server's model.

    python -m tools.llm_connect --list                                       # presets
    python -m tools.llm_connect --preset openai --model <model> --ask-key    # test a cloud model (not saved)
    python -m tools.llm_connect --preset ollama --model <model> --save        # local server, no key
    python -m tools.llm_connect --base-url http://127.0.0.1:8080/v1 --model <model> --save
    python -m tools.llm_connect --local --save                               # the local GGUF model

Use the model names your provider lists today; this tool does not assume any.

The test plays N game states captured from the simulator through the same prompt, schema and
validator the server uses, and reports valid orders, latency and the structured-output mode
the provider accepted. --save writes the settings into data/server_config.json (other keys are
kept). Restart the brain server afterwards.

Cloud API keys are never saved for the server: players bring their own key (hello.llm, see
docs/llm_providers.md), so the server's own model must run without one.
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CONFIG = os.path.join(DATA, "server_config.json")
RECORDS = os.path.join(DATA, "llm_connect")


def calibrate(engine, n: int, seed: int = 11) -> dict:
    from brain.llm.commander import SYSTEM_PROMPT, build_prompt, request_schema, validate_output
    from tools.llm_bench import fixture_states
    states = fixture_states(n, seed)
    rows = []
    for ctx in states:
        t0 = time.perf_counter()
        err = ""
        try:
            raw = engine.chat(SYSTEM_PROMPT, build_prompt(ctx), request_schema(ctx))
            res = validate_output(raw, ctx)
            ok, why = res.ok, (res.error or "")
        except Exception as exc:  # noqa: BLE001 - report every provider failure
            ok, why, raw = False, "", ""
            err = f"{type(exc).__name__}: {exc}"[:300]
        rows.append({"ok": ok, "latency_s": round(time.perf_counter() - t0, 3), "invalid_reason": why[:160],
                     "error": err, "usage": dict(getattr(engine, "last_usage", {}) or {}), "sample": (raw or "")[:200]})
    lat = sorted(r["latency_s"] for r in rows if not r["error"])
    tok = [r["usage"] for r in rows if r["usage"]]

    def mean_of(*keys):
        vals = [next((u[k] for k in keys if k in u), None) for u in tok]
        vals = [v for v in vals if isinstance(v, (int, float))]
        return round(sum(vals) / len(vals)) if vals else None
    return {"states": n, "valid": sum(r["ok"] for r in rows), "errors": sum(1 for r in rows if r["error"]),
            "mean_input_tokens": mean_of("prompt_tokens", "input_tokens"),
            "mean_output_tokens": mean_of("completion_tokens", "output_tokens"),
            "p50_s": round(statistics.median(lat), 3) if lat else None,
            "p95_s": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 3) if lat else None,
            "structured_mode": getattr(engine, "mode", "grammar"), "engine": engine.info(),
            "first_error": next((r["error"] for r in rows if r["error"]), ""),
            "first_invalid": next((r["invalid_reason"] for r in rows if r["invalid_reason"]), ""),
            "rows": rows}


def save(settings: dict) -> None:
    os.makedirs(DATA, exist_ok=True)
    cfg = {}
    if os.path.exists(CONFIG):
        with open(CONFIG, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    for k in ("llm_provider", "llm_preset", "llm_base_url", "llm_model", "llm_model_path", "llm_api_key_env",
              "llm_structured"):
        cfg.pop(k, None)
    cfg.update({k: v for k, v in settings.items() if v is not None})
    cfg["llm_enabled"] = True
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    os.replace(tmp, CONFIG)
    print(f"saved to {CONFIG}")
    print("restart the brain server to use it: .\\.venv\\Scripts\\python.exe -m uvicorn server.app:app "
          "--host 127.0.0.1 --port 8000")


def main() -> None:
    from brain.llm.providers import PRESETS, is_third_party, make_engine
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="list presets and exit")
    ap.add_argument("--preset", choices=sorted(PRESETS), help="provider preset")
    ap.add_argument("--base-url", help="OpenAI-compatible base URL (instead of, or overriding, a preset)")
    ap.add_argument("--model", help="model name as your provider lists it")
    ap.add_argument("--local", action="store_true", help="use the local GGUF model through llama.cpp")
    ap.add_argument("--model-path", help="GGUF file for --local (default: models/qwen2.5-1.5b-instruct-q4_k_m.gguf)")
    ap.add_argument("--ask-key", action="store_true", help="type an API key (hidden) for this test; never saved")
    ap.add_argument("--states", type=int, default=8, help="game states to test")
    ap.add_argument("--timeout", type=float, default=15.0, help="seconds per request during the test")
    ap.add_argument("--save", action="store_true", help="write the settings for the brain server")
    ap.add_argument("--force", action="store_true", help="save even if fewer than half the answers were valid")
    a = ap.parse_args()

    if a.list:
        for name, p in sorted(PRESETS.items()):
            where = "cloud: players bring their key" if is_third_party(p["base_url"]) else "local, no key"
            print(f"{name:<11} {p['kind']:<10} {p['base_url']:<58} {where}")
        return
    key = getpass.getpass("API key (input hidden, used for this test only): ").strip() if a.ask_key else None
    if a.local:
        provider, settings = "local", {"llm_provider": "local", "llm_model_path": a.model_path}
    else:
        if not (a.preset or a.base_url) or not a.model:
            ap.error("give --preset or --base-url, and --model (or --local)")
        url = a.base_url or PRESETS[a.preset]["base_url"]
        if a.save and is_third_party(url):
            ap.error("cloud models are not saved for the server: players use their own keys. "
                     "Run without --save to test one.")
        kind = PRESETS[a.preset]["kind"] if a.preset else "openai"
        provider = kind
        settings = {"llm_provider": kind, "llm_preset": a.preset, "llm_base_url": a.base_url, "llm_model": a.model}
    try:
        engine = make_engine(provider, preset=a.preset, base_url=a.base_url, model=a.model, model_path=a.model_path,
                             api_key=key, timeout_s=a.timeout)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"could not create the engine: {exc}")
    print(f"testing {engine.info()} on {a.states} game states...", flush=True)
    rep = calibrate(engine, a.states)
    rows = rep.pop("rows")
    print(json.dumps(rep, indent=2))
    os.makedirs(RECORDS, exist_ok=True)
    name = f"{time.strftime('%Y%m%d_%H%M%S')}_{(a.model or 'local').replace('/', '_').replace(':', '_')}"
    with open(os.path.join(RECORDS, name + ".json"), "w", encoding="utf-8") as fh:
        json.dump(dict(rep, rows=rows), fh, indent=2)
    if not a.save:
        return
    if rep["valid"] < rep["states"] / 2 and not a.force:
        raise SystemExit(f"only {rep['valid']}/{rep['states']} valid answers; not saved (use --force to save anyway)")
    if provider != "local" and rep["structured_mode"] not in ("grammar", None):
        settings["llm_structured"] = rep["structured_mode"]
    save(settings)


if __name__ == "__main__":
    sys.exit(main())
