# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c41ecdbd46263d24a390
"""Gemini latency lab: which request settings give the fastest key-mode answers on this key.

Each variant changes one thing from the game's current request (OpenAI-compatible endpoint,
streamed, the full key prompt with 12 examples, default thinking). Variants are interleaved
request by request (round robin) with a gap between requests, so the provider's rate limiting
falls on all of them alike. Every request answers a real fight situation (simulated duels, an
enemy in sight); answers are checked for valid keys and for following the aim hint.

Measured per request: seconds to the first answer text (TTFT) and to the end, HTTP status,
prompt / cached / thinking / answer tokens (from the usage the API returns).

    python tools/gemini_latency_lab.py --reps 6 --gap 4.5
    python tools/gemini_latency_lab.py --only native_short,native_short_min --reps 10

The key is read from the Windows Credential Manager (the game's saved Gemini key) and never printed.
Results: data/ai_duels/gemini_latency_lab.json.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics as st
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import httpx  # noqa: E402

from client import key_pilot as kp  # noqa: E402

BASE = "https://generativelanguage.googleapis.com/v1beta"

# ------------------------------------------------------------------ prompts
FULL = kp.few_shot_messages            # the game's prompt: ~1,850 tokens with 12 examples
RULES = kp.SYSTEM_PROMPT               # the rules without the examples (~600 tokens)
SHORT = """You press keys in a 3D shooter. Answer with 1-6 keys separated by spaces, then a newline. Nothing else.
Keys: U fwd, D back, L/R turn 10deg, N/M turn 2deg, Q/E strafe, J jump, X dash, C crouch, K parry, S shoot, W wait; A+B together.
"aim R R M": press R R M first, then S. "aim ahead": shoot now. Bullet incoming: K first. Free ahead under 2m: never U."""
TINY = "Shooter game. Reply only with 1-6 keys from U D L R N M Q E J X C K S W, spaces between, then newline. Follow the aim hint, then S."


def prompt_messages(kind: str, situation: str) -> tuple[str, list[dict]]:
    """(system text, chat turns) for a prompt kind."""
    if kind == "full":
        msgs = FULL(situation)
        return msgs[0]["content"], msgs[1:]
    if kind == "full2":                            # the rules plus 2 examples
        msgs = FULL(situation)
        return msgs[0]["content"], msgs[1:5] + msgs[-1:]
    sys_text = {"rules": RULES, "short": SHORT, "tiny": TINY}[kind]
    return sys_text, [{"role": "user", "content": situation}]


# ------------------------------------------------------------------ variants
# api: openai | native;  think: None (model default) | minimal | low | none
V = {
    "base_openai_full":    dict(model="gemini-3.1-flash-lite", api="openai", prompt="full", think=None),
    "openai_full_min":     dict(model="gemini-3.1-flash-lite", api="openai", prompt="full", think="minimal"),
    "native_full":         dict(model="gemini-3.1-flash-lite", api="native", prompt="full", think=None),
    "native_full_min":     dict(model="gemini-3.1-flash-lite", api="native", prompt="full", think="minimal"),
    "native_rules_min":    dict(model="gemini-3.1-flash-lite", api="native", prompt="rules", think="minimal"),
    "native_short_min":    dict(model="gemini-3.1-flash-lite", api="native", prompt="short", think="minimal"),
    "native_tiny_min":     dict(model="gemini-3.1-flash-lite", api="native", prompt="tiny", think="minimal"),
    "native_short_nostream": dict(model="gemini-3.1-flash-lite", api="native", prompt="short", think="minimal", stream=False),
    "native_short_newconn": dict(model="gemini-3.1-flash-lite", api="native", prompt="short", think="minimal", newconn=True),
    "fl35_short_min":      dict(model="gemini-3.5-flash-lite", api="native", prompt="short", think="minimal"),
    "fllatest_short":      dict(model="gemini-flash-lite-latest", api="native", prompt="short", think="minimal"),
    "openai_short_min":    dict(model="gemini-3.1-flash-lite", api="openai", prompt="short", think="minimal"),
    "native_short_low":    dict(model="gemini-3.1-flash-lite", api="native", prompt="short", think="low"),
    "native_short_default": dict(model="gemini-3.1-flash-lite", api="native", prompt="short", think=None),
    "gemma4_26b_short":    dict(model="gemma-4-26b-a4b-it", api="native", prompt="short", think=None, no_system=True,
                                max_out=400),
}


def _situations(n: int) -> list[str]:
    from tools.key_protocol_bench import _sim_situations
    sits = [s for s in _sim_situations(120) if ", visible," in s]
    return sits[:n]


def _usage_native(u: dict) -> dict:
    return {"prompt": u.get("promptTokenCount"), "cached": u.get("cachedContentTokenCount", 0),
            "thoughts": u.get("thoughtsTokenCount", 0), "answer": u.get("candidatesTokenCount")}


def _usage_openai(u: dict) -> dict:
    det = u.get("prompt_tokens_details") or {}
    cdet = u.get("completion_tokens_details") or {}
    return {"prompt": u.get("prompt_tokens"), "cached": det.get("cached_tokens", 0),
            "thoughts": cdet.get("reasoning_tokens", 0), "answer": u.get("completion_tokens")}


def call(client: httpx.Client, key: str, v: dict, situation: str) -> dict:
    sys_text, turns = prompt_messages(v["prompt"], situation)
    stream = v.get("stream", True)
    t0 = time.perf_counter()
    first, text, usage, status, err = None, [], {}, 0, ""
    try:
        if v["api"] == "openai":
            body = {"model": v["model"], "messages": [{"role": "system", "content": sys_text}] + turns,
                    "max_tokens": 40, "temperature": 0.3, "stop": ["\n"], "stream": stream}
            if stream:
                body["stream_options"] = {"include_usage": True}
            if v["think"]:
                body["reasoning_effort"] = v["think"]
            url = f"{BASE}/openai/chat/completions"
            headers = {"Authorization": f"Bearer {key}"}
        else:
            contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                        for m in turns]
            body = {"contents": contents,
                    "generationConfig": {"maxOutputTokens": v.get("max_out", 40), "temperature": 0.3,
                                         "stopSequences": ["\n"]}}
            if v.get("no_system"):
                contents[0]["parts"][0]["text"] = sys_text + "\n\n" + contents[0]["parts"][0]["text"]
            else:
                body["systemInstruction"] = {"parts": [{"text": sys_text}]}
            if v["think"]:
                body["generationConfig"]["thinkingConfig"] = {"thinkingLevel": v["think"]}
            url = f"{BASE}/models/{v['model']}:" + ("streamGenerateContent?alt=sse" if stream else "generateContent")
            headers = {"x-goog-api-key": key}
        if stream:
            with client.stream("POST", url, json=body, headers=headers, timeout=60) as r:
                status = r.status_code
                if status != 200:
                    r.read()
                    err = r.text[:200]
                else:
                    for line in r.iter_lines():
                        if not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        obj = json.loads(data)
                        if v["api"] == "openai":
                            if obj.get("usage"):
                                usage = _usage_openai(obj["usage"])
                            piece = ((obj.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                        else:
                            if obj.get("usageMetadata"):
                                usage = _usage_native(obj["usageMetadata"])
                            parts = ((obj.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                            piece = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                        if piece:
                            if first is None:
                                first = time.perf_counter() - t0
                            text.append(piece)
        else:
            r = client.post(url, json=body, headers=headers, timeout=60)
            status = r.status_code
            if status != 200:
                err = r.text[:200]
            else:
                obj = r.json()
                parts = ((obj.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                text.append("".join(p.get("text", "") for p in parts if not p.get("thought")))
                usage = _usage_native(obj.get("usageMetadata") or {})
                first = time.perf_counter() - t0
    except Exception as exc:  # noqa: BLE001 - a failure is a measurement too
        err = f"{type(exc).__name__}: {exc}"[:200]
    total = time.perf_counter() - t0
    answer = "".join(text)
    from tools.key_protocol_bench import parse, parse_spaced, score
    sc = score(parse(situation), parse_spaced(answer))
    return {"status": status, "ttft_s": first, "total_s": total, "answer": answer[:60], "error": err,
            "valid": sc["valid"], "aim": sc["aim"], **{f"tok_{k}": v_ for k, v_ in usage.items()}}


# ------------------------------------------------------------------ Live API
async def live_test(key: str, model: str, situations: list[str], gap: float) -> dict:
    """One WebSocket session, the short prompt as its system instruction, one turn per situation."""
    import websockets
    url = f"wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={key}"
    rows = []
    t_open = time.perf_counter()
    try:
        async with websockets.connect(url, max_size=None, open_timeout=20) as ws:
            await ws.send(json.dumps({"setup": {"model": f"models/{model}", "generationConfig": {
                "responseModalities": ["TEXT"], "maxOutputTokens": 40, "temperature": 0.3},
                "systemInstruction": {"parts": [{"text": SHORT}]}}}))
            setup = json.loads(await asyncio.wait_for(ws.recv(), 20))
            if "setupComplete" not in setup:
                return {"error": f"setup answer: {str(setup)[:200]}"}
            setup_s = time.perf_counter() - t_open
            for sit in situations:
                t0 = time.perf_counter()
                await ws.send(json.dumps({"clientContent": {"turns": [{"role": "user", "parts": [{"text": sit}]}],
                                                            "turnComplete": True}}))
                first, text = None, []
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), 30))
                    sc_ = msg.get("serverContent") or {}
                    for p in ((sc_.get("modelTurn") or {}).get("parts") or []):
                        if p.get("text"):
                            first = first or (time.perf_counter() - t0)
                            text.append(p["text"])
                    if sc_.get("turnComplete"):
                        break
                from tools.key_protocol_bench import parse, parse_spaced, score
                ans = "".join(text)
                s = score(parse(sit), parse_spaced(ans))
                rows.append({"ttft_s": first, "total_s": time.perf_counter() - t0, "answer": ans[:60],
                             "valid": s["valid"], "aim": s["aim"], "status": 200, "error": ""})
                await asyncio.sleep(gap)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"{type(exc).__name__}: {exc}"[:300], "rows": rows}
    return {"setup_s": round(setup_s, 3), "rows": rows}


# ------------------------------------------------------------------ summary
def summarize(rows: list[dict]) -> dict:
    ok = [r for r in rows if r["status"] == 200 and not r["error"]]

    def med(k, src=ok):
        v = [r[k] for r in src if r.get(k) is not None]
        return round(st.median(v), 3) if v else None

    def best(k):
        v = [r[k] for r in ok if r.get(k) is not None]
        return round(min(v), 3) if v else None

    aims = [r["aim"] for r in ok if r.get("aim") is not None]
    return {"n": len(rows), "ok": len(ok), "errors": sorted({str(r["status"]) + (" " + r["error"][:60] if r["error"] else "")
                                                               for r in rows if r not in ok})[:3],
            "ttft_median": med("ttft_s"), "ttft_best": best("ttft_s"), "total_median": med("total_s"),
            "valid": f"{sum(r['valid'] for r in ok)}/{len(ok)}", "aim": f"{sum(aims)}/{len(aims)}",
            "prompt_tok": med("tok_prompt"), "cached_tok": med("tok_cached"), "thinking_tok": med("tok_thoughts"),
            "answer_tok": med("tok_answer")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reps", type=int, default=6)
    ap.add_argument("--gap", type=float, default=4.5, help="seconds between requests")
    ap.add_argument("--only", default="", help="comma-separated variant names")
    ap.add_argument("--live", default="", help="Live API model to try, e.g. gemini-3.1-flash-live-preview (it "
                                                "refused text output on 2026-10-31: audio only)")
    a = ap.parse_args(argv)
    from client import ai_profiles as aip
    key = aip.get_key("gemini")
    if not key:
        raise SystemExit("no Gemini key saved in the game")
    names = [n for n in (a.only.split(",") if a.only else V)]
    sits = _situations(max(a.reps, 1))
    print(f"{len(names)} variants x {a.reps} requests, {a.gap} s apart; {len(sits)} situations with an enemy in sight")
    shared = httpx.Client(timeout=60)
    # the network itself: a tiny authenticated GET, 3 times
    rtt = []
    for _ in range(3):
        t0 = time.perf_counter()
        shared.get(f"{BASE}/models/gemini-3.1-flash-lite", headers={"x-goog-api-key": key})
        rtt.append(time.perf_counter() - t0)
    print(f"network: GET model info {', '.join(f'{x * 1000:.0f} ms' for x in rtt)} (the first opens the connection)")
    rows = {n: [] for n in names}
    for i in range(a.reps):
        for n in names:
            v = V[n]
            if v.get("newconn"):
                with httpx.Client(timeout=60) as c:
                    r = call(c, key, v, sits[i % len(sits)])
            else:
                r = call(shared, key, v, sits[i % len(sits)])
            rows[n].append(r)
            print(f"  rep {i + 1} {n:24s} {r['status']} ttft {r['ttft_s'] if r['ttft_s'] is None else round(r['ttft_s'], 2)}"
                  f" total {r['total_s']:.2f} {r['answer']!r} {r['error'][:60]}", flush=True)
            time.sleep(a.gap)
    out = {"rtt_ms": [round(x * 1000) for x in rtt], "variants": {n: {"config": V[n], "summary": summarize(rows[n]),
                                                                      "rows": rows[n]} for n in names}}
    if a.live:
        print(f"Live API ({a.live}): one session, {len(sits)} turns...")
        lv = asyncio.run(live_test(key, a.live, sits, a.gap))
        if lv.get("rows"):
            lv["summary"] = summarize(lv["rows"])
        out["live"] = lv
    print("\nRESULTS (median over successful requests)")
    for n in names:
        s = out["variants"][n]["summary"]
        print(f"  {n:24s} ok {s['ok']}/{s['n']}  ttft {s['ttft_median']} (best {s['ttft_best']})  total {s['total_median']}"
              f"  valid {s['valid']} aim {s['aim']}  tokens prompt {s['prompt_tok']} cached {s['cached_tok']}"
              f" thinking {s['thinking_tok']} answer {s['answer_tok']}  {s['errors'] if s['errors'] else ''}")
    if a.live:
        lv = out["live"]
        if "summary" in lv:
            s = lv["summary"]
            print(f"  {'live ' + a.live:24s} setup {lv.get('setup_s')} s  ok {s['ok']}/{s['n']}  ttft {s['ttft_median']}"
                  f" (best {s['ttft_best']})  total {s['total_median']}  valid {s['valid']} aim {s['aim']}")
        else:
            print(f"  live {a.live}: {lv.get('error')}")
    path = os.path.join("data", "ai_duels", "gemini_latency_lab.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1)
    print("saved", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
