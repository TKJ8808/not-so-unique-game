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
    def __init__(self, fid: str, profile, control: str, engine, log=None):
        self.id, self.profile, self.control, self.engine = fid, profile, control, engine
        self.cancel = False
        self.busy = False
        self.log = log                 # server/ai_log.py CallLog of this match (or None)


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
        ready = await asyncio.to_thread(_load, hello.get("fighters", []), fighters,
                                        _new_log(ws.app.state.hub.settings.log_dir))
        send({"type": "ready", "fighters": ready})
        while True:
            m = json.loads(await ws.receive_text())
            f = fighters.get(str(m.get("id", "")))
            if f is None or f.engine is None:
                continue
            t = m.get("type")
            if t == "cancel":
                f.cancel = True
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
            fighters[fid] = _Fighter(fid, p, control, eng, call_log)
            info = getattr(eng, "info", lambda: {})()
            ready.append({"id": fid, "ok": True, "error": "", "engine": info})
            if call_log is not None:
                call_log.fighter(fid, p, control, info)
        except Exception as exc:  # noqa: BLE001 - e.g. a model file too big for memory
            ready.append({"id": fid, "ok": False, "error": f"{type(exc).__name__}: {exc}"[:200], "engine": None})
    return ready


def _work(f: _Fighter, kind: str, m: dict, send, finish) -> None:
    from client import ai_profiles as aip
    from client.pilot import short_error
    last = {"type": "fail", "id": f.id, "error": "no answer"}
    try:
        if kind == "think":
            last = _think(f, str(m.get("report", ""))[:6000])
        else:
            last = _keys(f, "" if kind == "brief" else str(m.get("situation", ""))[:4000], send, brief=kind == "brief")
    except Exception as exc:  # noqa: BLE001 - reported to the game, which keeps playing
        last = {"type": "fail", "id": f.id, "error": aip.explain_error(short_error(exc), f.profile)[:240]}
        if f.log is not None:
            f.log.call(f.id, kind=kind, error=short_error(exc)[:300],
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


def _keys(f: _Fighter, situation: str, send, brief: bool = False) -> dict:
    from client.key_pilot import (BRIEFING_SITUATION, GRAMMAR, MAX_TOKENS, KeyStreamParser, few_shot_messages)
    global _answers
    with _answers_lock:
        _answers += 1
        aid = _answers
    msgs = few_shot_messages(BRIEFING_SITUATION if brief else situation)
    if f.log is not None:
        f.log.prefix("keys_system_and_examples", "\n\n".join(f"[{m['role']}]\n{m['content']}" for m in msgs[:-1]))
    t0 = time.perf_counter()
    parser, n, first = KeyStreamParser(), 0, None
    raw, keys = [], []
    stream = getattr(f.engine, "stream", None)
    pieces = (stream(msgs, max_tokens=MAX_TOKENS, grammar=GRAMMAR, stop=["\n"], temperature=0.3) if stream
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
    total = time.perf_counter() - t0
    if f.log is not None:
        f.log.call(f.id, kind="brief" if brief else "keys", prefix="keys_system_and_examples",
                   request=msgs[-1]["content"], answer="".join(raw)[:500], parsed=keys,
                   first_s=round(first, 3) if first is not None else None, total_s=round(total, 3),
                   cancelled=bool(f.cancel), usage=dict(getattr(f.engine, "last_usage", {}) or {}))
    if brief:
        return {"type": "briefed", "id": f.id, "s": round(total, 3)}
    return {"type": "keys_done", "id": f.id, "answer": aid, "n": n,
            "first_s": round(first, 3) if first is not None else None, "total_s": round(total, 3)}
