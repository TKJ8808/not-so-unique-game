# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-c5835eeeb7aacbae95db
"""Local-only WebSocket for the Godot game's LLM fighters: WS /local/fighter.

The Godot game moves, aims and shoots its fighters itself and builds their situation reports;
this socket only asks each fighter's model what to do, with the same prompts as the Pygame game:

  tactics  client/pilot.py      a tactic, a reason and a line to say, every couple of seconds
  keys     client/key_pilot.py  key presses, streamed one by one as the model writes them

    -> {"type": "hello", "key": "<data/admin.key>", "fighters": [{"id", "profile", "control"}]}
    <- {"type": "ready", "fighters": [{"id", "ok", "error", "engine"}]}
    -> {"type": "think", "id", "report"}          <- {"type": "tactic", "id", "tactic", "reason", "say", "latency_s"}
    -> {"type": "keys", "id", "situation"}        <- {"type": "key", "id", "answer", "key", "chord"} ... then
                                                     {"type": "keys_done", "id", "answer", "first_s", "total_s", "n"}
    -> {"type": "brief", "id"}                    <- {"type": "briefed", "id", "s"}   (warm-up before the match)
    -> {"type": "cancel", "id"}                   stop the answer being streamed for that fighter
    Hybrid fighters (hello fighter {"hybrid": true}; server/answer_base.py): "keys" also carries
    "feats" (the situation as numbers), and
    -> {"type": "cache", "id", "feats"}           <- {"type": "cached", "id", "head"}   ("" = nothing trusted)
    <- {"type": "fail", "id", "error"}            the model failed (slow, refused, ...): the game's playbook plays on

Each request runs on its own thread; one at a time per fighter (the game waits for the answer, and a
request sent while the last one is still being answered gets a "fail" straight away).
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import threading
import time

from fastapi import WebSocket, WebSocketDisconnect

from server.security import is_direct_local

log = logging.getLogger("brain.server")


class _Fighter:
    def __init__(self, fid: str, profile, control: str, engine, log=None, base=None, namespace: str = ""):
        self.id, self.profile, self.control, self.engine = fid, profile, control, engine
        self.namespace = namespace
        self.cancel = False
        self.busy = False
        self.log = log                 # server/ai_log.py CallLog of this match (or None)
        self.base = base               # server/answer_base.Base for a "Hybrid" fighter (or None)


_fracture_until: dict[str, float] = {}


def set_temp_fracture(namespace: str, seconds: float = 8.0) -> None:
    if namespace:
        _fracture_until[namespace] = max(_fracture_until.get(namespace, 0.0), time.monotonic() + max(0.0, float(seconds)))


async def fighter_ws(ws: WebSocket) -> None:
    if not is_direct_local(ws.client, ws.headers):
        await ws.close(code=1008)
        return
    await ws.accept()
    loop = asyncio.get_running_loop()
    out: asyncio.Queue = asyncio.Queue()

    loop_thread = threading.get_ident()

    def send(msg: dict | None) -> None:               # thread-safe; keeps the order of each thread's messages
        if threading.get_ident() == loop_thread:
            out.put_nowait(msg)
        else:
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(out.put_nowait, msg)

    async def sender():
        while True:
            m = await out.get()
            if m is None:
                return
            await ws.send_text(json.dumps(m))

    send_task = asyncio.create_task(sender())

    def _finish(f: _Fighter, msg: dict) -> None:
        f.busy = False                                # before the answer goes out, so the game's next
        out.put_nowait(msg)                           # request (sent once it has the answer) is never dropped

    def finish(f: _Fighter, msg: dict) -> None:       # from a worker: its last message for this request
        loop.call_soon_threadsafe(_finish, f, msg)

    fighters: dict[str, _Fighter] = {}
    try:
        hello = json.loads(await asyncio.wait_for(ws.receive_text(), timeout=10))
        if hello.get("type") != "hello" or not ws.app.state.hub.secrets.check_admin_key(hello.get("key")):
            send({"type": "error", "error": "hello with the local key (data/admin.key) required"})
            return
        call_log = _new_log(ws.app.state.hub.settings.log_dir)
        if call_log is not None and isinstance(hello.get("meta"), dict):
            call_log._write({"rec": "match", **hello["meta"]})
        ready = await asyncio.to_thread(_load, hello.get("fighters", []), fighters, call_log)
        send({"type": "ready", "fighters": ready})
        while True:
            m = json.loads(await ws.receive_text())
            f = fighters.get(str(m.get("id", "")))
            if f is None or f.engine is None:
                continue
            t = m.get("type")
            if t == "cancel":
                f.cancel = True
            elif t == "cache":                        # hybrid: async non-blocking L1/L2 answer-base lookup
                asyncio.create_task(_serve_cache(f, m.get("feats"), send, fallback=bool(m.get("fallback"))))
            elif t == "coach":
                threading.Thread(target=_coach_fighter, args=(f, m.get("facts"), send), daemon=True).start()
            elif t in ("think", "keys", "brief"):
                if f.busy:                            # the game asks one at a time; never leave it waiting
                    send({"type": "fail", "id": f.id, "error": "still answering the last request"})
                    continue
                f.busy, f.cancel = True, False
                threading.Thread(target=_work, args=(f, t, m, send, finish), daemon=True).start()
    except (WebSocketDisconnect, asyncio.TimeoutError, ValueError, RuntimeError):
        pass
    finally:
        for f in fighters.values():
            f.cancel = True
        if any(f.base is not None for f in fighters.values()):
            from server import answer_base
            await asyncio.to_thread(answer_base.save_all)   # what the hybrid fighters learned this match
        send(None)                                    # same path as the messages, so it goes out after them
        with contextlib.suppress(Exception):
            await asyncio.wait_for(send_task, timeout=2)
        with contextlib.suppress(Exception):
            await ws.close()


def _new_log(log_dir: str):
    try:
        from server.ai_log import CallLog
        return CallLog(os.path.join(log_dir, "ai_calls"))
    except OSError as exc:
        log.warning("AI call log not available: %s", exc)
        return None


def _load(specs: list, fighters: dict, call_log=None) -> list:
    from client import ai_profiles as aip
    ready = []
    found = {p.id: p for p in aip.discover()}
    for s in specs[:16]:
        fid, pid, control = str(s.get("id")), str(s.get("profile", "none")), str(s.get("control", "tactics"))
        p = found.get(pid)
        if p is None or p.kind == "none":
            ready.append({"id": fid, "ok": p is not None, "error": "" if p is not None else "AI not found", "engine": None})
            continue
        try:
            eng = aip.engine_for(p)
            ns = str(s.get("faiss_namespace") or "").strip()
            base = None
            if s.get("hybrid") is True:
                from server import answer_base
                base = answer_base.get(p.id, namespace=ns or None)
            fighters[fid] = _Fighter(fid, p, control, eng, call_log, base, namespace=ns)
            info = getattr(eng, "info", lambda: {})()
            ready.append({"id": fid, "ok": True, "error": "", "engine": info})
            if call_log is not None:
                call_log.fighter(fid, p, control, info)
        except Exception as exc:  # noqa: BLE001 - e.g. a model file too big for memory
            ready.append({"id": fid, "ok": False, "error": f"{type(exc).__name__}: {exc}"[:200], "engine": None})
    return ready


async def _serve_cache(f: _Fighter, raw_feats, send, fallback: bool = False) -> None:
    if f.base is None:
        send({"type": "cached", "id": f.id, "head": "", "sig": ""})
        return
    from server.answer_base import clean_feats
    feats = clean_feats(raw_feats)
    if feats is None:
        send({"type": "cached", "id": f.id, "head": "", "sig": ""})
        return
    sig, head = f.base.l1_head(feats)
    if head is None:
        sig, head = await asyncio.to_thread(f.base.best_with_sig, feats, fallback)
    send({"type": "cached", "id": f.id, "head": head or "", "sig": sig})


def _next_aid() -> int:
    global _answers
    with _answers_lock:
        _answers += 1
        return _answers


def _fallback_keys(f: _Fighter, m: dict, feats: dict, send, err_ui: str) -> dict | None:
    sig, fb_head = f.base.best_with_sig(feats, fallback=True)
    if not fb_head:
        return None
    from client.answer_cache import AnswerCache
    from client.key_pilot import aim_keys
    raw_hints = m.get("hint_keys")
    hints = [str(k) for k in raw_hints] if isinstance(raw_hints, list) else aim_keys(feats["rel"])
    steps = AnswerCache.expand(fb_head, hints)
    if not steps:
        return None
    aid = _next_aid()
    parsed = []
    for key, chord in steps:
        send({"type": "key", "id": f.id, "answer": aid, "key": key, "chord": chord})
        parsed.append(("+" if chord else "") + key)
    f.base.record_fallback(feats, fb_head)
    return {
        "type": "keys_done", "id": f.id, "answer": aid, "n": len(steps),
        "first_s": 0.0, "total_s": 0.0, "cache_fallback": True, "error": err_ui,
        "_parsed": parsed,
    }


def _coach_fighter(f: _Fighter, raw_facts, send) -> None:
    """Ask the fighter's LLM for one brief tactical adjustment during death respawn."""
    if not isinstance(raw_facts, dict) or f.engine is None:
        return
    from brain.llm.commander import coach_prompt, parse_coach_lesson
    clean = {str(k)[:24]: str(v)[:48] for k, v in raw_facts.items() if k in {
        "t", "hp", "tactic", "dealt5", "taken5", "target", "cause",
    }}
    if not clean:
        return
    sys_p, usr_p, schema = coach_prompt(clean)
    eng_lock = getattr(f.engine, "_lock", None) or contextlib.nullcontext()
    try:
        with eng_lock:
            if f.cancel:
                return
            raw = f.engine.chat(sys_p, usr_p, schema)
    except Exception:  # noqa: BLE001 - optional post-KO coaching must never stall respawn
        return
    lesson = parse_coach_lesson(raw)
    if lesson:
        send({"type": "lesson", "id": f.id, "lesson": lesson})


def _work(f: _Fighter, kind: str, m: dict, send, finish) -> None:
    from client import ai_profiles as aip
    from client.pilot import short_error
    last = {"type": "fail", "id": f.id, "error": "no answer"}
    feats = None
    try:
        if kind == "think":
            last = _think(f, str(m.get("report", ""))[:6000])
        else:
            if f.base is not None and kind == "keys":
                from server.answer_base import clean_feats
                feats = clean_feats(m.get("feats"))
            last = _keys(f, "" if kind == "brief" else str(m.get("situation", ""))[:4000], send, brief=kind == "brief",
                         feats=feats)
    except Exception as exc:  # noqa: BLE001 - reported to the game, which keeps playing
        err_raw = short_error(exc)
        err_ui = aip.explain_error(err_raw, f.profile)[:240]
        if kind == "keys" and f.base is not None and feats is not None and not f.cancel:
            fb = _fallback_keys(f, m, feats, send, err_ui)
            if fb is not None:
                parsed = fb.pop("_parsed", [])
                last = fb
                if f.log is not None:
                    f.log.call(f.id, kind="keys_fallback", error=err_raw[:300],
                               parsed=parsed, request=str(m.get("situation") or "")[:6000])
                return
        last = {"type": "fail", "id": f.id, "error": err_ui}
        if f.log is not None:
            f.log.call(f.id, kind=kind, error=err_raw[:300],
                       request=str(m.get("report") or m.get("situation") or "")[:6000])
    finally:
        finish(f, last)


def _think(f: _Fighter, report: str) -> dict:
    from client.pilot import SCHEMA, SYSTEM_PROMPT, TACTICS, _json_object
    if f.log is not None:
        f.log.prefix("tactics_system", SYSTEM_PROMPT)
    t0 = time.perf_counter()
    raw = f.engine.chat(SYSTEM_PROMPT, report, SCHEMA)
    total = time.perf_counter() - t0
    out: dict
    try:
        data = _json_object(raw)
        tactic = str(data.get("tactic", "")).upper().replace(" ", "_")
        if tactic not in TACTICS:
            out = {"type": "fail", "id": f.id, "error": f"unknown tactic {tactic!r}"}
        else:
            out = {"type": "tactic", "id": f.id, "tactic": tactic, "latency_s": round(total, 3),
                   "reason": " ".join(str(data.get("reason", "")).split())[:70],
                   "say": " ".join(str(data.get("say", "")).replace("<|", " ").split())[:80]}
    except ValueError as exc:
        out = {"type": "fail", "id": f.id, "error": f"no usable answer: {exc}"}
    if f.log is not None:
        f.log.call(f.id, kind="think", prefix="tactics_system", request=report, answer=raw[:2000],
                   parsed={k: out.get(k) for k in ("tactic", "reason", "say", "error") if k in out},
                   total_s=round(total, 3), usage=dict(getattr(f.engine, "last_usage", {}) or {}))
    return out


_answers = 0
_answers_lock = threading.Lock()


def _keys(f: _Fighter, situation: str, send, brief: bool = False, feats: dict | None = None) -> dict:
    from client.key_pilot import (BRIEFING_SITUATION, GRAMMAR, MAX_TOKENS, KeyStreamParser, few_shot_messages)
    aid = _next_aid()
    msgs = few_shot_messages(BRIEFING_SITUATION if brief else situation)
    shadow = f.base.predict(feats) if f.base is not None and feats is not None else None   # before the answer
    if f.log is not None:
        f.log.prefix("keys_system_and_examples", "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in msgs[:-1]))
    t0 = time.perf_counter()
    parser, n, first = KeyStreamParser(), 0, None
    raw, keys = [], []
    stream = getattr(f.engine, "stream", None)
    eng_lock = getattr(f.engine, "_lock", None) or contextlib.nullcontext()
    with eng_lock:
        if f.cancel:
            return {"type": "briefed", "id": f.id, "s": 0.0} if brief else {
                "type": "keys_done", "id": f.id, "answer": aid, "n": 0, "first_s": None, "total_s": 0.0,
            }
        if brief and getattr(f.engine, "_briefed", False):
            return {"type": "briefed", "id": f.id, "s": 0.0}
        temp = 1.15 if (f.namespace and time.monotonic() < _fracture_until.get(f.namespace, 0.0)) else 0.3
        pieces = (stream(msgs, max_tokens=MAX_TOKENS, grammar=GRAMMAR, stop=["\n"], temperature=temp) if stream
                  else iter([f.engine.chat(msgs[0]["content"], situation, None)]))
        with contextlib.closing(pieces) if hasattr(pieces, "close") else contextlib.nullcontext(pieces) as it:
            for piece in it:
                raw.append(piece)
                for key, chord in parser.feed(piece):
                    if first is None:
                        first = time.perf_counter() - t0
                    if not brief:
                        send({"type": "key", "id": f.id, "answer": aid, "key": key, "chord": chord})
                    keys.append(("+" if chord else "") + key)
                    n += 1
                if parser.done or f.cancel:
                    break
        if brief and parser.presses > 0:
            with contextlib.suppress(Exception):
                f.engine._briefed = True
    total = time.perf_counter() - t0
    if f.base is not None and feats is not None and keys and not brief:
        # Async write: learn, pre-warm FAISS, update L1, and sync Godot without holding up keys_done.
        f.base.learn_async(
            feats, shadow, keys,
            on_sync=lambda sig, head: send({"type": "cache_sync", "id": f.id, "sig": sig, "head": head}),
        )
    if f.log is not None:
        f.log.call(f.id, kind="brief" if brief else "keys", prefix="keys_system_and_examples",
                   request=msgs[-1]["content"], answer="".join(raw)[:500], parsed=keys,
                   first_s=round(first, 3) if first is not None else None, total_s=round(total, 3),
                   cancelled=bool(f.cancel), usage=dict(getattr(f.engine, "last_usage", {}) or {}))
    if brief:
        return {"type": "briefed", "id": f.id, "s": round(total, 3)}
    return {"type": "keys_done", "id": f.id, "answer": aid, "n": n,
            "first_s": round(first, 3) if first is not None else None, "total_s": round(total, 3)}
