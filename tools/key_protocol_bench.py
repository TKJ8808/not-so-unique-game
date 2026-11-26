# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-9762fccc0274006ea09c
"""Compare key-mode protocols on real match situations (from data/logs/ai_calls).

The game's key pilot (client/key_pilot.py) sends a plain-English situation and gets spaced keys
back. This replays the logged situations through four protocols and measures, per model:

  now             today's prompt, situation and answer format (the baseline)
  compact         short codes for the situation (~half the tokens), answer unchanged
  compact_packed  short codes, and the answer without spaces ("RRMSSQ+S")
  tight_packed    the densest situation codes, packed answer

Measured: prompt tokens (fixed part and situation), answer tokens, seconds to the first key and to
the whole answer, answers with valid keys, "aim followed" (with an enemy in sight, the answer
starts with its aim keys, or shoots when it is already ahead), and "walks into a wall" (starts
forward with under 2 m free ahead).

    python tools/key_protocol_bench.py --models gguf:qwen2.5-1.5b-instruct-q4_k_m.gguf --n 40
    python tools/key_protocol_bench.py --models cloud:gemini:gemini-3.1-flash-lite --n 15 --gap 4

Results: data/ai_duels/key_protocol_bench.json (and printed).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import statistics as st
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from client import key_pilot as kp  # noqa: E402

KEYSET = set(kp.KEYS)

# ------------------------------------------------------------- parsing the plain text
_HINT = r"aim ((?:ahead)|(?:[LRNM](?: [LRNM])*)(?: \(more\))?)"


def _hint_keys(h: str) -> tuple[list[str], bool]:
    if h == "ahead":
        return [], False
    more = h.endswith("(more)")
    return h.replace("(more)", "").split(), more


def parse(text: str) -> dict:
    """The plain situation (client/key_pilot.situation, fighter_ai.gd situation) as fields."""
    s = {"enemies": [], "pickups": [], "incoming": None, "cover": False, "crouched": False, "parry": True}
    for line in text.splitlines():
        if line.startswith("you hp"):
            m = re.match(r"you hp (\d+), [\w ]+? (\d+)/(\d+)", line)          # "rifle", "plasma rifle"
            s["hp"] = int(re.match(r"you hp (\d+)", line)[1])
            s["ammo"], s["reserve"] = (int(m[2]), int(m[3])) if m else (0, 0)     # melee: no ammo
            s["cover"] = "near cover" in line
            s["crouched"] = "crouched" in line
            s["parry"] = "parry ready" in line
        elif line.startswith("free:"):
            s["free"] = [int(x) for x in re.findall(r"(\d+)m", line)]
        elif line.startswith("enemy "):
            name, rest = line[6:].split(": ", 1)
            e = {"name": name}
            m = re.match(_HINT + r" \(([+-]\d+)\) (\d+)m, visible, hp (\d+)", rest)
            if m:
                e.update(state="visible", keys=_hint_keys(m[1])[0], more=_hint_keys(m[1])[1], rel=int(m[2]),
                         dist=int(m[3]), ehp=int(m[4]), crouched="crouched" in rest, aiming="aiming at you" in rest)
            elif rest.startswith("not visible, last seen"):
                m = re.search(_HINT + r" (\d+)m (\d+)s ago", rest)
                e.update(state="seen", keys=_hint_keys(m[1])[0], more=_hint_keys(m[1])[1], dist=int(m[2]), ago=int(m[3]))
            elif rest.startswith("not visible, heard"):
                e.update(state="heard", dir=rest.rsplit(" ", 1)[1])
            elif rest.startswith("down"):
                e.update(state="down")
            else:
                e.update(state="unknown")
            s["enemies"].append(e)
        elif line.startswith("bullet incoming from"):
            s["incoming"] = line.rsplit(" ", 1)[1]
        elif line.startswith("pickups:"):
            for part in line[len("pickups: "):].split(", "):
                m = re.match(r"(\w+) " + _HINT + r" (\d+)m", part)
                if m:
                    k, more = _hint_keys(m[2])
                    s["pickups"].append({"kind": m[1], "keys": k, "more": more, "dist": int(m[3])})
        elif line.startswith("last 2s"):
            m = re.match(r"last 2s: dealt (\d+), took (\d+)", line)
            s["dealt"], s["took"] = int(m[1]), int(m[2])
    return s


# ------------------------------------------------------------------ the encodings
_DIR = {"ahead": "^", "the right": ">", "right": ">", "the left": "<", "left": "<", "behind": "v"}
_PK = {"health": "hp", "ammo": "am", "shield": "sh", "speed": "sp", "triple_shot": "x3"}


def _aim(keys: list[str], more: bool) -> str:
    return ("".join(keys) + ("+" if more else "")) if keys else "^"


def enc_compact(s: dict) -> str:
    flags = (" cov" if s["cover"] else "") + (" cr" if s["crouched"] else "") + (" P" if s["parry"] else " p")
    lines = [f"hp{s['hp']} am{s['ammo']}/{s['reserve']}{flags}", "fr " + " ".join(str(x) for x in s["free"])]
    for e in s["enemies"]:
        st_ = e["state"]
        if st_ == "visible":
            lines.append(f"E {_aim(e['keys'], e['more'])} {e['dist']}m v{e['ehp']}" + (" c" if e["crouched"] else "")
                         + (" !" if e["aiming"] else ""))
        elif st_ == "seen":
            lines.append(f"E seen {_aim(e['keys'], e['more'])} {e['dist']}m {e['ago']}s")
        elif st_ == "heard":
            lines.append(f"E heard {e['dir']}")
        elif st_ == "down":
            lines.append("E down")
        else:
            lines.append("E ?")
    if s["incoming"]:
        lines.append("inc " + _DIR.get(s["incoming"], s["incoming"]))
    if s["pickups"]:
        lines.append(" ".join(f"{_PK.get(p['kind'], p['kind'])}+ {_aim(p['keys'], p['more'])} {p['dist']}m" for p in s["pickups"]))
    lines.append(f"d{s.get('dealt', 0)} t{s.get('took', 0)}")
    return "\n".join(lines)


def enc_tight(s: dict) -> str:
    parts = [f"{s['hp']} {s['ammo']}{' c' if s['cover'] else ''}{' P' if s['parry'] else ''}",
             " ".join(str(x) for x in s["free"])]
    for e in s["enemies"]:
        st_ = e["state"]
        if st_ == "visible":
            parts.append(f"E{_aim(e['keys'], e['more'])} {e['dist']} {e['ehp']}{'!' if e['aiming'] else ''}")
        elif st_ == "seen":
            parts.append(f"E?{_aim(e['keys'], e['more'])}{e['dist']}")
        elif st_ == "heard":
            parts.append(f"E~{e['dir'][:1].upper()}")
        elif st_ == "down":
            parts.append("Ex")
        else:
            parts.append("E?")
    if s["incoming"]:
        parts.append("i" + _DIR.get(s["incoming"], "^"))
    for p in s["pickups"]:
        parts.append(f"{_PK.get(p['kind'], p['kind'])[0].upper()}{_aim(p['keys'], p['more'])}{p['dist']}")
    parts.append(f"{s.get('dealt', 0)} {s.get('took', 0)}")
    return "|".join(parts)


def packed(answer: str) -> str:
    return answer.replace(" ", "")


_RULES = """Strategy:
- enemy visible, aim ^: shoot now (S S S); strafe-shoot (Q+S, E+S) if it aims at you.
- enemy visible with aim keys: press exactly those keys first, then shoot.
- bullet incoming: K first, then the aim keys, then shoot.
- enemy seen earlier: its aim keys, then forward (U).
- enemy unknown or down: forward (U); turn (L, R) when ahead is not free.
- hp under 30 and a health pickup: its aim keys, then U, with U+X to dash.
- near cover and the enemy aims at you: C+S.
- free ahead under 2: turn or strafe, never U.
Answer instantly with keys only."""

_KEYS_LINE = ("Keys: U forward, D back, L/R turn 10 degrees left/right, N/M turn 2 degrees, Q/E strafe left/right, "
              "J jump, X dash, C crouch, K parry (blocks bullets from the front 0.3 s), S shoot, W wait. "
              "A+B presses two together (U+S runs forward shooting).")

PROMPT_COMPACT = f"""You play a 3D arena shooter by pressing keys. Each turn: a short status code; answer with 1 to 6 key presses separated by spaces, then a newline.
{_KEYS_LINE}
Status code:
hp<health> am<ammo>/<reserve> [cov = near cover] [cr = crouched] [P = parry ready, p = recharging]
fr <free metres ahead> <left> <right> <back>
E <aim> <dist>m v<enemy hp> [c crouched] [! aiming at you]   an enemy in sight
E seen <aim> <dist>m <s>s | E heard <dir> | E ? (unknown) | E down
inc <dir>   a bullet is coming (^ ahead, < left, > right, v behind)
hp+ / am+ / sh+ / sp+ / x3+ <aim> <dist>m   pickups: health, ammo, shield, speed, triple shot
d<damage dealt> t<damage taken> in the last 2 s
<aim> is the turn keys that face it: RRM = press R R M; ^ = already facing it; a trailing + = turn more.
{_RULES}"""

PROMPT_COMPACT_PACKED = PROMPT_COMPACT.replace(
    "answer with 1 to 6 key presses separated by spaces, then a newline.",
    "answer with 1 to 6 key presses written together without spaces (RRMSS), then a newline.").replace(
    "press exactly those keys first, then shoot.", "press exactly those keys first, then shoot (RRMSS).")

PROMPT_TIGHT_PACKED = f"""You play a 3D arena shooter by pressing keys. Each turn: a status code; answer with 1 to 6 keys written together (RRMSS), then a newline.
{_KEYS_LINE}
Code, fields split by |:
<your hp> <ammo> [c near cover] [P parry ready] | free metres: ahead left right back | enemies | [i<dir> bullet incoming] | pickups | dealt took (last 2 s)
Enemy in sight: E<aim> <dist> <hp>[! aiming at you]. Seen before: E?<aim><dist>. Heard: E~<N/E/S/W>. Unknown: E?. Down: Ex.
Pickups: H health, A ammo, S shield, S speed, X triple shot, then <aim><dist>.
<aim>: the turn keys that face it (RRM = R R M), ^ = already facing it, trailing + = turn more. Directions: ^ ahead < left > right v behind.
{_RULES}"""

PROTOCOLS = {
    "now": {"system": kp.SYSTEM_PROMPT, "enc": None, "packed": False},
    "compact": {"system": PROMPT_COMPACT, "enc": enc_compact, "packed": False},
    "compact_packed": {"system": PROMPT_COMPACT_PACKED, "enc": enc_compact, "packed": True},
    "tight_packed": {"system": PROMPT_TIGHT_PACKED, "enc": enc_tight, "packed": True},
}

PACKED_GRAMMAR = (f'root ::= press press? press? press? press? press? "\\n"\n'
                  f'press ::= key | hold "+" tap\n'
                  f'key ::= {kp._alts(kp.KEYS)}\n'
                  f'hold ::= {kp._alts(kp.CHORD_HOLD)}\n'
                  f'tap ::= {kp._alts(kp.CHORD_TAP)}\n')


def messages(proto: str, situation_plain: str) -> list[dict]:
    p = PROTOCOLS[proto]
    if p["enc"] is None:
        return kp.few_shot_messages(situation_plain)
    msgs = [{"role": "system", "content": p["system"]}]
    for user, keys in kp.FEW_SHOT:
        msgs += [{"role": "user", "content": p["enc"](parse(user))},
                 {"role": "assistant", "content": packed(keys) if p["packed"] else keys}]
    return msgs + [{"role": "user", "content": p["enc"](parse(situation_plain))}]


def parse_packed(text: str) -> list[list[str]]:
    """Presses from a packed answer: every key letter is a press; "+" joins it to the previous one."""
    out, join = [], False
    for ch in text:
        if ch == "\n" and out:
            break
        if ch == "+":
            join = bool(out)
            continue
        k = kp.ALIASES.get(ch, ch.upper())
        if k in KEYSET:
            if join and out:
                out[-1].append(k)
            elif len(out) < kp.MAX_PRESSES:
                out.append([k])
        join = False
    return out


def parse_spaced(text: str) -> list[list[str]]:
    out = []
    for key, chord in kp.KeyStreamParser().feed(text + "\n"):
        if chord and out:
            out[-1].append(key)
        else:
            out.append([key])
    return out


# ------------------------------------------------------------------------ scoring
def score(s: dict, presses: list[list[str]]) -> dict:
    out = {"valid": bool(presses), "aim": None, "wall": None}
    if not presses:
        return out
    vis = next((e for e in s["enemies"] if e["state"] == "visible"), None)
    first = presses[0]
    if vis is not None:
        if s["incoming"] and first == ["K"] and len(presses) > 1:
            first = presses[1]                      # parry first is right when a bullet is incoming
        out["aim"] = ("S" in first) if not vis["keys"] else (vis["keys"][0] in first)
    if s.get("free") and s["free"][0] < 2:
        out["wall"] = "U" in presses[0]
    return out


def run(model_id: str, protos: list[str], situations: list[str], gap: float) -> dict:
    from client import ai_profiles as aip
    prof = next((p for p in aip.discover() if p.id == model_id), None)
    if prof is None:
        raise SystemExit(f"model {model_id} not found")
    eng = aip.engine_for(prof)
    tok = getattr(getattr(eng, "llm", None), "tokenize", None)
    res = {}
    for proto in protos:
        rows = []
        p = PROTOCOLS[proto]
        grammar = PACKED_GRAMMAR if p["packed"] else kp.GRAMMAR
        warm = messages(proto, kp.BRIEFING_SITUATION)      # the briefing, as in the game (fills the cache)
        try:
            "".join(eng.stream(warm, max_tokens=kp.MAX_TOKENS, grammar=grammar, stop=["\n"], temperature=0.3))
        except Exception as exc:  # noqa: BLE001 - a busy provider: the timed requests show it
            print(f"  briefing for {proto} failed: {exc}"[:200])
        for sit in situations:
            msgs = messages(proto, sit)
            s = parse(sit)
            t0 = time.perf_counter()
            first, raw, err = None, [], ""
            try:
                for piece in eng.stream(msgs, max_tokens=kp.MAX_TOKENS, grammar=grammar, stop=["\n"], temperature=0.3):
                    if first is None and any(c.upper() in KEYSET for c in piece):
                        first = time.perf_counter() - t0
                    raw.append(piece)
            except Exception as exc:  # noqa: BLE001 - a failure is a result too
                err = f"{type(exc).__name__}: {exc}"[:160]
            total = time.perf_counter() - t0
            text = "".join(raw)
            presses = parse_packed(text) if p["packed"] else parse_spaced(text)
            row = {"first_s": first, "total_s": total, "answer": text, "presses": presses, "error": err,
                   **score(s, presses)}
            usage = dict(getattr(eng, "last_usage", {}) or {})
            row["prompt_tokens"] = usage.get("prompt_tokens")
            row["answer_tokens"] = len(tok(text.encode(), add_bos=False)) if tok and text else usage.get("completion_tokens")
            if tok:
                row["situation_tokens"] = len(tok(msgs[-1]["content"].encode(), add_bos=False))
                row["fixed_tokens"] = sum(len(tok(m["content"].encode(), add_bos=False)) for m in msgs[:-1])
            rows.append(row)
            if gap:
                time.sleep(gap)
        res[proto] = rows
    return res


def summary(rows: list[dict]) -> dict:
    def med(k):
        v = [r[k] for r in rows if r.get(k) is not None]
        return round(st.median(v), 3) if v else None

    def share(k):
        v = [r[k] for r in rows if r.get(k) is not None]
        return f"{sum(v)}/{len(v)}" if v else "-"

    return {"n": len(rows), "valid": share("valid"), "aim_followed": share("aim"), "walks_into_wall": share("wall"),
            "first_key_s": med("first_s"), "whole_answer_s": med("total_s"), "situation_tokens": med("situation_tokens"),
            "fixed_tokens": med("fixed_tokens"), "prompt_tokens": med("prompt_tokens"), "answer_tokens": med("answer_tokens"),
            "errors": sum(1 for r in rows if r["error"])}


def _sim_situations(n: int, seed: int = 11) -> list[str]:
    """Situations written by client/key_pilot.situation during playbook duels, every 0.5 s."""
    if n <= 0:
        return []
    from client.pilot import Pilot
    from sim.fighters import FighterMatch
    from sim.game import DT
    out, k = [], 0
    while len(out) < n and k < 20:
        m = FighterMatch(seed + k, [{"name": "You"}, {"name": "Rex"}])
        for f in m.fighters:
            f.controller = Pilot(None, seed=seed + k + f.id, name=f.name, zone=m.zone, zone_radius=m.zone_radius)
        me = m.fighters[1]
        for _ in range(60):
            for _s in range(10):
                m.step({f.id: f.controller.act(m.view(f), m.t, DT) for f in m.fighters if f.alive})
            if me.alive and not m.outcome:
                out.append(kp.situation(m.view(me), m.t, me.controller.agents[me.controller.tactic].memory and {}, [], []))
            if len(out) >= n or m.outcome:
                break
        k += 1
    return out[:n]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--models", required=True, help="comma-separated AI profile ids")
    ap.add_argument("--protocols", default=",".join(PROTOCOLS))
    ap.add_argument("--n", type=int, default=40, help="situations per protocol")
    ap.add_argument("--gap", type=float, default=0.0, help="seconds between requests (cloud rate limits)")
    ap.add_argument("--logs", default="data/logs/ai_calls/*.jsonl")
    ap.add_argument("--sim", type=int, default=0,
                    help="also this many situations from simulated playbook duels (sim/fighters.py), "
                         "which have enemies in sight far more often than the logs")
    a = ap.parse_args(argv)
    seen, situations = set(), []
    for sit in _sim_situations(a.sim):
        if sit not in seen:
            seen.add(sit)
            situations.append(sit)
    for path in sorted(glob.glob(a.logs)):
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            req = r.get("request", "")
            if r.get("rec") == "call" and r.get("kind") == "keys" and req and req not in seen:
                seen.add(req)
                situations.append(req)
    # keep a spread: situations with an enemy in sight first (they test aiming), then the rest
    # half with an enemy in sight (they test aiming), half without, in log order
    vis = [x for x in situations if ", visible," in x]
    other = [x for x in situations if ", visible," not in x]
    take = min(len(vis), a.n // 2)
    situations = vis[:take] + other[:a.n - take]
    print(f"{len(situations)} situations from the logs ({sum(', visible,' in x for x in situations)} with an enemy in sight)")
    out_path = os.path.join("data", "ai_duels", "key_protocol_bench.json")
    allres = json.load(open(out_path, encoding="utf-8")) if os.path.exists(out_path) else {}
    for model in a.models.split(","):
        res = run(model, a.protocols.split(","), situations, a.gap)
        allres[model] = {"summary": {k: summary(v) for k, v in res.items()}, "rows": res}
        print(f"\n{model}")
        for proto, sm in allres[model]["summary"].items():
            print(f"  {proto:15s} " + "  ".join(f"{k} {v}" for k, v in sm.items()))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    json.dump(allres, open(out_path, "w", encoding="utf-8"), indent=1)
    print("\nsaved", out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
