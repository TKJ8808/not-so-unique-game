# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-dc7b739bb319da49c93e
"""Key pilot: a language model plays one fighter by pressing keys on its own keyboard.

The model sees a short situation report and answers with up to 6 key presses, for example
"R R R S S U+S". The answer is streamed: each key is pressed the moment the model writes it, so
the fighter starts moving after the first token instead of after the whole answer. The next
request goes out while the last keys are still being pressed, so a fast model never leaves the
fighter idle. While the model's keys drive the fighter there is no scripted aim, movement or
tactics; the only help is what any shooter does by itself (reload an empty gun, switch to the
other weapon when one is out of ammo). When the model is slower than the game (a cloud model can
take seconds) and no keys are left, the built-in playbook moves the fighter until the next keys
arrive; stats()["llm_share"] and the HUD say how much of the time the model itself drove.

The AI keyboard (letters the model writes, keys shown on screen):

    U ↑ forward      D ↓ back        L ← turn left 10°   R → turn right 10°
    Q strafe left    E strafe right  J SPACE jump        X SHIFT dash
    C crouch         K parry         S shoot             W wait

"U+S" presses two keys together. Few-shot examples (a fixed prefix of chat turns) teach the
format; a GBNF grammar forces it on local models, and remote answers are parsed leniently.
Speed comes from: streaming, a short prompt (about 90 tokens of state), a cached few-shot prefix
on llama.cpp, at most ~20 output tokens, and requesting the next answer before the keys run out.
"""
from __future__ import annotations

import contextlib
import math
import queue
import threading
import time
from collections import Counter, deque

from client.pilot import _manage_weapons, compass, short_error
from sim.game import DT
from sim.inputs import PlayerInput

TURN_DEG = 10.0               # L / R
FINE_DEG = 2.0                # N / M: a body 25 m away is only about 3.4 degrees wide
MAX_PRESSES = 6
MAX_TOKENS = 20
URGENT_GAP_S = 0.6            # taking damage asks for fresh keys at most this often
STANDIN_AFTER_S = 0.3         # no keys for this long while the model thinks: the playbook moves the fighter
# letter -> (key shown on screen, steps the press lasts at 20 Hz)
KEYS = {"U": ("↑", 6), "D": ("↓", 6), "L": ("←", 1), "R": ("→", 1), "N": ("‹", 1), "M": ("›", 1),
        "Q": ("Q", 6), "E": ("E", 6), "J": ("SPACE", 1), "X": ("SHIFT", 4), "C": ("C", 10), "K": ("K", 1),
        "S": ("S", 3), "W": ("wait", 5)}
TURNS = {"L": -TURN_DEG, "R": TURN_DEG, "N": -FINE_DEG, "M": FINE_DEG}
KEYBOARD = ["Q", "U", "E", "L", "N", "D", "M", "R", "J", "X", "C", "K", "S"]      # on-screen layout order
ALIASES = {"↑": "U", "↓": "D", "←": "L", "→": "R"}
CHORD_HOLD = "UDQEC"          # keys that can be held while another is pressed: move or crouch
CHORD_TAP = "SJX"             # ...and what goes with them: shoot, jump, dash (turns stay separate presses)


def _alts(keys: str) -> str:
    return " | ".join(f'"{k}"' for k in keys)


GRAMMAR = (f'root ::= press tail\n'
           f'tail ::= (" " press (" " press (" " press (" " press (" " press)?)?)?)?)? "\\n"\n'
           f'press ::= key | hold "+" tap\n'
           f'key ::= {_alts(KEYS)}\n'
           f'hold ::= {_alts(CHORD_HOLD)}\n'
           f'tap ::= {_alts(CHORD_TAP)}\n')

SYSTEM_PROMPT = """You play a 3D arena shooter by pressing keys. Each turn you get the situation; answer with 1 to 6 key presses separated by spaces, then a newline. Nothing else.
Keys: U forward, D back, L turn left 10 degrees, R turn right 10 degrees, N turn left 2 degrees, M turn right 2 degrees, Q strafe left, E strafe right, J jump, X dash, C crouch (smaller target, slower), K parry (blocks bullets from the front for 0.3 s), S shoot, W wait.
Join two keys with + to press them together: U+S runs forward while shooting.
"aim R R M" means: press R R M to face the enemy, then shoot. "aim ahead" means you already face them: shoot now.
Always start your answer with the aim keys of the enemy you fight, then shoot. Strafe while shooting (Q+S, E+S) when they shoot back. Parry (K) only when a bullet is incoming. Crouch (C+S) only when you are near cover and already aimed. Get health when low. Do not walk into walls: check "free".

The match: a deathmatch, first to 5 kills (or the most kills when time runs out). You have 100 health and come back 3 s after you die. The fight stays in a zone about 40 m across with walls, platforms and low logs. Bullets fly, they are not instant; the aim hints already lead a moving enemy. Your gun reloads by itself when empty; with no ammo at all you switch to a melee weapon that hits within 1.7 m. Pickups: health (+40), ammo (+30), shield (no damage for 5 s), speed (faster for 6 s), triple_shot (three bullets per shot for 6 s).

What to do in each situation:
- Enemy visible, "aim ahead": shoot now (S S S), strafe-shoot (Q+S, E+S) if they shoot back.
- Enemy visible, aim keys given: press exactly those keys first, then shoot.
- "bullet incoming": K first, then the aim keys, then shoot.
- Enemy "not visible, last seen": press its aim keys, then walk forward (U).
- Enemy "position unknown" or "down": walk forward (U); turn (L, R) when ahead is not free.
- Your hp under 30 and a health pickup listed: its aim keys, then U, with U+X to dash.
- Out of ammo: go for the ammo pickup, or close in for melee.
- Near cover and the enemy is aiming at you: C+S.
- "free: ahead" under 2 m: turn or strafe, never U.

You are playing live, against a real opponent, every second. Answer instantly with keys only. Do not think, plan out loud or explain: every moment you wait, the enemy keeps shooting and you lose."""

BRIEFING_SITUATION = ("you hp 100, rifle 30/90, parry ready\nfree: ahead 15m, left 15m, right 15m, back 15m\n"
                      "enemy Rex: position unknown\nlast 2s: dealt 0, took 0")


def aim_keys(rel_deg: float) -> list[str]:
    """The turn keys that face a direction rel_deg degrees to the right (negative = left): 10-degree
    turns first, then 2-degree nudges, within about one degree."""
    units = int(round(rel_deg / FINE_DEG))
    coarse, fine = divmod(abs(units), int(TURN_DEG / FINE_DEG))
    big, small = ("R", "M") if units > 0 else ("L", "N")
    return [big] * coarse + [small] * fine


def aim_hint(rel_deg: float) -> str:
    keys = aim_keys(rel_deg)
    if not keys:
        return "aim ahead"
    return "aim " + " ".join(keys[:MAX_PRESSES]) + (" (more)" if len(keys) > MAX_PRESSES else "")


def _fs(you, free, enemy, angle, then, extra="", last="dealt 0, took 0", lead=None):
    """One few-shot pair. The aim hint comes from aim_hint(), so the examples always match what the
    game writes; the answer starts with exactly those keys (or `lead`), then `then`."""
    hint = f"{aim_hint(angle)} ({angle:+.0f}) " if angle is not None else ""
    lines = [you, f"free: {free}", f"enemy Rex: {hint}{enemy}"] + ([extra] if extra else []) + [f"last 2s: {last}"]
    keys = (aim_keys(angle) if angle is not None else []) if lead is None else lead
    return "\n".join(lines), " ".join((keys + then)[:MAX_PRESSES])


FEW_SHOT = [
    _fs("you hp 100, rifle 30/90, parry ready", "ahead 12m, left 3m, right 8m, back 10m",
        "14m, visible, hp 100", 0.0, ["S", "S", "S", "U+S", "S", "S"]),
    _fs("you hp 90, rifle 22/90, parry ready", "ahead 9m, left 6m, right 5m, back 12m",
        "18m, visible, hp 60", 31.0, ["S", "S"]),
    _fs("you hp 80, rifle 26/90, parry ready", "ahead 15m, left 15m, right 15m, back 15m",
        "30m, visible, hp 100", -11.0, ["S", "S", "U+S", "S"]),
    _fs("you hp 70, rifle 12/90, parry ready", "ahead 4m, left 7m, right 2m, back 6m",
        "6m, visible, hp 80, aiming at you", 4.0, ["Q+S", "S", "Q+S"], extra="bullet incoming from ahead",
        last="dealt 10, took 20", lead=["K", "M", "M"]),
    _fs("you hp 100, rifle 30/90, parry ready", "ahead 2m, left 10m, right 4m, back 9m",
        "not visible, last seen aim L L L L L L (more) 25m 3s ago", None, ["L"] * 6),
    _fs("you hp 100, rifle 30/90, parry ready", "ahead 15m, left 9m, right 11m, back 15m",
        "position unknown", None, ["R", "R", "U", "U", "U", "U"], extra="pickups: ammo aim R R 30m"),
    _fs("you hp 90, rifle 20/90, parry ready", "ahead 8m, left 6m, right 9m, back 12m",
        "9m, visible, hp 70, aiming at you", -1.0, ["S", "S", "E+S", "S", "S"],
        extra="bullet incoming from ahead", last="dealt 0, took 10", lead=["K"]),
    _fs("you hp 85, rifle 24/90, parry ready", "ahead 10m, left 10m, right 4m, back 10m",
        "8m, visible, hp 40", -22.0, ["S", "S", "S"], last="dealt 20, took 0"),
    _fs("you hp 25, rifle 8/40, parry ready", "ahead 10m, left 5m, right 6m, back 3m",
        "16m, visible, hp 90", -68.0, ["U+X", "U", "U", "U"], extra="pickups: health aim R R 9m",
        last="dealt 0, took 30", lead=["R", "R"]),
    _fs("you hp 60, rifle 18/90, near cover, parry ready", "ahead 1m, left 6m, right 6m, back 8m",
        "11m, visible, hp 50, aiming at you", 19.0, ["C+S", "C+S", "C+S", "C+S"], last="dealt 20, took 30"),
    _fs("you hp 100, rifle 28/90, near cover, parry ready", "ahead 15m, left 4m, right 12m, back 15m",
        "24m, visible, hp 100, aiming at you", -33.0, ["S", "E+S"]),
    _fs("you hp 70, rifle 10/90, parry ready", "ahead 15m, left 8m, right 15m, back 6m",
        "down", None, ["L", "U", "U", "U", "U", "U"], extra="pickups: ammo aim L 12m", last="dealt 30, took 0"),
]


def few_shot_messages(situation: str) -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}]
    for user, keys in FEW_SHOT:
        msgs += [{"role": "user", "content": user}, {"role": "assistant", "content": keys}]
    return msgs + [{"role": "user", "content": situation}]


# ------------------------------------------------------------------ parsing
class KeyStreamParser:
    """Turns streamed text into key presses as soon as each key letter arrives.

    feed() returns (letter, chord) pairs; chord=True means "press together with the previous key"
    (the text had "+" before it). Stops at the first newline or after MAX_PRESSES presses. Anything
    that is not a key letter, an arrow, a space or "+" is ignored, so a chatty remote model still
    works as long as it writes the keys."""

    def __init__(self):
        self.done = False
        self.presses = 0
        self._boundary = True        # the previous character ended a word (start, space, "+", arrow)
        self._chord = False          # the previous character was "+" right after a key
        self._last_key = False

    def feed(self, text: str) -> list[tuple[str, bool]]:
        """A key letter counts the moment it arrives if it starts a word, so "R" is pressed before
        the space after it is even generated; later letters of a word ("LEFT") are ignored."""
        out = []
        for ch in text:
            if self.done:
                break
            if ch == "\n":
                if self.presses:
                    self.done = True
                self._boundary, self._chord, self._last_key = True, False, False
                continue
            if ch == "+":
                self._chord, self._boundary = self._last_key, True
                continue
            k = ALIASES.get(ch, ch.upper())
            if k in KEYS and self._boundary:
                chord = self._chord and self.presses > 0
                if not chord:
                    if self.presses >= MAX_PRESSES:
                        self.done = True
                        break
                    self.presses += 1
                out.append((k, chord))
                self._last_key = True
            else:
                self._last_key = False
            self._chord = False
            self._boundary = ch in ALIASES or not ch.isalnum()
        return out


# ---------------------------------------------------------------- execution
class Press:
    __slots__ = ("keys", "steps", "started")

    def __init__(self, key: str):
        self.keys = {key}
        self.steps = KEYS[key][1]
        self.started = False

    def add(self, key: str) -> None:
        self.keys.add(key)
        self.steps = max(self.steps, KEYS[key][1])


class KeyExecutor:
    """Presses keys in order, each for its own duration, and turns them into PlayerInput steps.
    A new answer replaces whatever is left of the previous one (newer information wins)."""

    def __init__(self):
        self.queue: deque[Press] = deque()
        self.current: Press | None = None
        self.answer_id = -1
        self.pressed: set = set()            # keys held during the last step (for the HUD)

    def clear(self) -> None:
        self.queue.clear()
        self.current = None

    def push(self, answer_id: int, key: str, chord: bool) -> None:
        if answer_id != self.answer_id:
            self.answer_id = answer_id
            self.queue.clear()                 # the press in progress finishes; the rest is replaced
        if chord:
            last = self.queue[-1] if self.queue else self.current
            if last is not None:
                last.add(key)
                return
        self.queue.append(Press(key))

    def remaining_s(self) -> float:
        steps = sum(p.steps for p in self.queue) + (self.current.steps if self.current else 0)
        return steps * DT

    def step(self) -> PlayerInput:
        if self.current is None or self.current.steps <= 0:
            self.current = self.queue.popleft() if self.queue else None
        inp = PlayerInput()
        p = self.current
        if p is None:
            self.pressed = set()
            return inp
        first = not p.started
        p.started = True
        k = p.keys
        inp.forward = (1.0 if "U" in k else 0.0) - (1.0 if "D" in k else 0.0)
        inp.strafe = (1.0 if "E" in k else 0.0) - (1.0 if "Q" in k else 0.0)
        inp.fire = "S" in k
        inp.crouch = "C" in k
        if first:
            inp.yaw_delta = sum(TURNS.get(x, 0.0) for x in k)
            inp.jump = "J" in k
            inp.parry = "K" in k
            if "X" in k:
                inp.dash = True
                if inp.forward == 0.0 and inp.strafe == 0.0:
                    inp.forward = 1.0                  # a dash on its own goes forward
        elif "X" in k and inp.forward == 0.0 and inp.strafe == 0.0:
            inp.forward = 1.0
        inp.key_events = [(0.0, CATEGORY.get(x, "OTHER")) for x in sorted(k)] if first else []
        p.steps -= 1
        self.pressed = set(k)
        return inp


CATEGORY = {"U": "MOVE_F", "D": "MOVE_B", "Q": "MOVE_L", "E": "MOVE_R", "J": "JUMP", "X": "DASH", "S": "FIRE"}


# ------------------------------------------------------------------- worker
class KeyWorker:
    """Streams one answer at a time on a background thread; keys go out through a queue the
    moment they are parsed. Same counters as client.pilot.DecisionWorker for the HUD and reports;
    `latencies` holds the time to the first key."""

    def __init__(self, engine):
        self.engine = engine
        self._req: "queue.Queue[tuple]" = queue.Queue(maxsize=1)
        self.out: "queue.Queue[tuple]" = queue.Queue()
        self.busy = False
        self.calls = self.valid = self.errors = 0
        self.latencies: list[float] = []         # seconds to the first key
        self.totals: list[float] = []            # seconds for the whole answer
        self.keys_sent = 0
        self.last_error = ""
        self.answer_id = 0
        self.warm_s: float | None = None         # how long the briefing took (None: not done)
        self.warm_error = ""
        self._cancel = False
        self._stop = False
        threading.Thread(target=self._run, daemon=True).start()

    def submit(self, messages: list[dict], warm_up: bool = False) -> bool:
        """warm_up: a briefing request whose keys are thrown away. It makes the model read the fixed
        prompt (rules, situations, examples) once before the match, so llama.cpp keeps it in its KV
        cache and providers with prompt caching can reuse it; real answers then start sooner."""
        if self.busy:
            return False
        self.busy = True
        self._cancel = False
        try:
            self._req.put_nowait((messages, time.perf_counter(), warm_up))
        except queue.Full:
            self.busy = False
            return False
        return True

    def warm_up(self) -> bool:
        return self.submit(few_shot_messages(BRIEFING_SITUATION), warm_up=True)

    def cancel(self) -> None:
        """Stop the answer being streamed (a newer situation needs a newer answer)."""
        self._cancel = True

    def close(self) -> None:
        self._stop = True
        self._cancel = True

    def _pieces(self, messages):
        stream = getattr(self.engine, "stream", None)
        if stream is not None:
            return stream(messages, max_tokens=MAX_TOKENS, grammar=GRAMMAR, stop=["\n"], temperature=0.3)
        system = messages[0]["content"]
        user = "\n\n".join(f"{m['role']}: {m['content']}" for m in messages[1:])
        return iter([self.engine.chat(system, user, None)])        # engines without streaming

    def _run(self):
        while not self._stop:
            try:
                messages, t0, warm = self._req.get(timeout=0.5)
            except queue.Empty:
                continue
            if warm:
                self._warm(messages, t0)
                continue
            self.answer_id += 1
            aid, parser, n, first = self.answer_id, KeyStreamParser(), 0, None
            try:
                with contextlib.closing(self._pieces(messages)) as pieces:
                    for piece in pieces:
                        for key, chord in parser.feed(piece):
                            if first is None:
                                first = time.perf_counter() - t0
                            self.out.put(("key", aid, key, chord))
                            n += 1
                        if parser.done or self._cancel:
                            break
            except Exception as exc:  # noqa: BLE001 - a failed call must never stop the game
                self.errors += 1
                self.last_error = short_error(exc)
            self.calls += 1
            if n:
                self.valid += 1
                self.keys_sent += n
                self.latencies.append(first)
                self.totals.append(time.perf_counter() - t0)
                del self.latencies[:-200], self.totals[:-200]
            elif not self.last_error or self.errors == 0:
                self.last_error = "answer had no keys"
            self.busy = False

    def _warm(self, messages, t0) -> None:
        try:
            with contextlib.closing(self._pieces(messages)) as pieces:
                parser = KeyStreamParser()
                for piece in pieces:
                    parser.feed(piece)
                    if parser.done or self._stop:
                        break
            self.warm_s = time.perf_counter() - t0
        except Exception as exc:  # noqa: BLE001 - a failed briefing only means no head start
            self.warm_error = f"{type(exc).__name__}: {exc}"[:160]
        self.busy = False


# --------------------------------------------------------------- controller
class KeyPilot:
    """Controller for one fighter: the model presses every key (see the module docstring)."""

    def __init__(self, engine, name: str = "AI", seed: int = 1, worker: KeyWorker | None = None,
                 zone=(400.0, 300.0), zone_radius: float = 70.0, standin: bool = True, **_ignored):
        self.name = name
        self.worker = worker if worker is not None else KeyWorker(engine)
        self.exec = KeyExecutor()
        self.tactic, self.reason, self.say, self.say_t = "KEYS", "", "", -99.0
        self.source = "llm"
        self.history: list[tuple[float, str, str]] = []
        self.memory: dict = {}                   # enemy id -> (x, z, t) last seen
        self.dealt: list[tuple[float, float]] = []
        self.taken: list[tuple[float, float]] = []
        self.recent: deque = deque(maxlen=10)    # keys pressed lately, shown on the HUD
        self.key_counts: Counter = Counter()
        self.urgent = False
        self.sent_t = -99.0
        self.ema_first = 0.4                     # running estimate of the time to the first key
        # While the model is still thinking and no keys are left, the built-in playbook keeps the
        # fighter moving (a slow cloud model would otherwise stand still for seconds). The share of
        # steps the model's own keys drove is reported, so this help is never hidden.
        from client.pilot import Pilot
        self.standin = Pilot(None, seed=seed, name=name, zone=zone, zone_radius=zone_radius) if standin else None
        self.steps_model = self.steps_standin = 0
        self.idle_since: float | None = None
        self.worker.warm_up()                    # brief the model while the match loads and counts down

    # -------------------------------------------------------------- loop
    def on_respawn(self) -> None:
        self.exec.clear()
        self.urgent = True
        if self.standin is not None:
            self.standin.on_respawn()

    def report(self, view, t: float) -> list[dict]:
        """The full request (few-shot prefix + this situation); also used by the arena's prewarm."""
        return few_shot_messages(situation(view, t, self.memory, self.dealt, self.taken))

    def act(self, view, t: float, dt: float) -> PlayerInput:
        w = self.worker
        while True:
            try:
                _kind, aid, key, chord = w.out.get_nowait()
            except queue.Empty:
                break
            self.exec.push(aid, key, chord)
            self.recent.append(KEYS[key][0] if not chord else "+" + KEYS[key][0])
            self.key_counts[key] += 1
            self.history.append((round(t, 1), key, "llm"))
            del self.history[:-400]
        for ev in view.fighter.events:
            k = ev["kind"]
            if k == "damage_dealt":
                self.dealt.append((t, ev["amount"]))
            elif k == "damage_taken":
                self.taken.append((t, ev["amount"]))
                if t - self.sent_t > URGENT_GAP_S:      # not on every hit, or nothing but turns would ever run
                    self.urgent = True
        self.dealt = [x for x in self.dealt if t - x[0] < 2.0]
        self.taken = [x for x in self.taken if t - x[0] < 2.0]
        self._remember(view, t)
        if w.latencies:
            self.ema_first = 0.7 * self.ema_first + 0.3 * w.latencies[-1]
        lead = min(1.5, max(0.1, self.ema_first * 1.3))
        if not w.busy:
            if self.urgent or self.exec.remaining_s() <= lead:
                if w.submit(self.report(view, t)):
                    self.sent_t, self.urgent = t, False
        elif self.urgent and t - self.sent_t > URGENT_GAP_S and self.ema_first < 1.0:
            w.cancel()                           # a fast model's old answer: drop it, ask again
        # the stand-in follows the match every step, so it is ready the moment it is needed
        fallback = self.standin.act(view, t, dt) if self.standin is not None else None
        has_keys = self.exec.queue or (self.exec.current is not None and self.exec.current.steps > 0)
        if has_keys:
            self.idle_since = None
        elif self.idle_since is None:
            self.idle_since = t
        if fallback is not None and not has_keys and t - self.idle_since >= STANDIN_AFTER_S:
            self.exec.pressed = set()
            self.steps_standin += 1
            self.reason = "model thinking · playbook moves meanwhile"
            return fallback
        inp = self.exec.step()
        _manage_weapons(view.player, inp)
        self.steps_model += 1
        self.reason = " ".join(self.recent) if self.recent else "waiting for the first key..."
        return inp

    def _remember(self, view, t: float) -> None:
        p = view.player
        for e in view.bots:
            if math.hypot(e.x - p.x, e.z - p.z) < 110 and view.grid.los(p.x, p.z, e.x, e.z):
                self.memory[e.id] = (e.x, e.z, t)

    # ------------------------------------------------------------- reports
    def model_line(self) -> tuple[str, bool]:
        """(text, failing) for the HUD card."""
        w = self.worker
        if w.calls == 0:
            if w.warm_s is not None:
                return f"briefed in {w.warm_s:.1f} s · waiting for the first key...", False
            if w.warm_error:
                return f"briefing failed: {w.warm_error}", True
            return "reading the briefing...", False
        if w.errors and w.valid == 0:
            slow = w.last_error.startswith("slow")
            return (w.last_error if slow else f"model failing: {w.last_error}"), not slow
        lat = sorted(w.latencies[-20:])
        p50 = lat[len(lat) // 2] if lat else 0.0
        share = self.steps_model / max(1, self.steps_model + self.steps_standin)
        speed = f"first key {p50 * 1000:.0f} ms" if p50 < 1.0 else f"first key {p50:.1f} s"
        return f"{speed} · model drove {share:.0%} of the time", False

    def summary(self) -> str:
        total = sum(self.key_counts.values()) or 1
        return ", ".join(f"{KEYS[k][0]} {v / total:.0%}" for k, v in self.key_counts.most_common(3)) or "-"

    def stats(self) -> dict:
        w = self.worker
        lat, tot = sorted(w.latencies), sorted(w.totals)
        return {"control": "keys", "calls": w.calls, "valid": w.valid, "errors": w.errors,
                "p50_s": round(lat[len(lat) // 2], 3) if lat else None,
                "first_key_p50_s": round(lat[len(lat) // 2], 3) if lat else None,
                "first_key_p95_s": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 3) if lat else None,
                "answer_p50_s": round(tot[len(tot) // 2], 3) if tot else None,
                "keys": w.keys_sent, "key_mix": dict(self.key_counts), "last_error": w.last_error,
                "llm_share": round(self.steps_model / max(1, self.steps_model + self.steps_standin), 3)}


# ----------------------------------------------------------------- the report
def _free(grid, x: float, z: float, yaw_deg: float, max_m: float = 15.0) -> int:
    """Metres a fighter can walk in a direction before a wall, platform or the arena edge."""
    a = math.radians(yaw_deg)
    dx, dz = math.sin(a), -math.cos(a)
    d = 0.0
    while d < max_m:
        nx, nz = x + dx * (d + 1.0), z + dz * (d + 1.0)
        if not grid.in_world(nx, nz) or grid.blocked_circle(nx, nz, 0.45):
            break
        d += 1.0
    return int(d)


def _bearing(p, x: float, z: float) -> tuple[float, str]:
    """Angle from where the fighter faces to a point (positive = to the right) and the turn keys
    that face it, written the way the model answers ("aim R R M", "aim ahead"). Small models copy a
    key sequence far more reliably than they turn a count into presses."""
    rel = ((math.degrees(math.atan2(x - p.x, -(z - p.z))) - p.yaw + 540.0) % 360.0) - 180.0
    return rel, aim_hint(rel)


def _lead_point(p, e, w) -> tuple[float, float]:
    """Where to aim at a moving enemy: where it will be when a bullet gets there."""
    speed = max(1.0, getattr(w, "bullet_speed", 30.0)) if w is not None and hasattr(w, "current_ammo") else 1e9
    tf = math.hypot(e.x - p.x, e.z - p.z) / speed
    return e.x + getattr(e, "vx", 0.0) * tf, e.z + getattr(e, "vz", 0.0) * tf


def _incoming(view, me) -> str | None:
    """An enemy bullet that will pass within 1.2 m of us in the next 0.5 s, and where it comes from."""
    p = me.body
    for bl in view.match.bullets:
        if bl.team == me.team:
            continue
        rx, rz = p.x - bl.x, p.z - bl.z
        vv = bl.vx * bl.vx + bl.vz * bl.vz
        if vv < 1e-6:
            continue
        tc = (rx * bl.vx + rz * bl.vz) / vv
        if 0 < tc < 0.5:
            cx, cz = bl.x + bl.vx * tc - p.x, bl.z + bl.vz * tc - p.z
            if math.hypot(cx, cz) < 1.2:
                rel, _aim = _bearing(p, bl.x, bl.z)
                return "ahead" if abs(rel) < 45 else ("the right" if rel > 0 else "the left") if abs(rel) < 135 \
                    else "behind"
    return None


def situation(view, t: float, memory: dict, dealt: list, taken: list) -> str:
    m, me, p = view.match, view.fighter, view.player
    w = p.weapons[p.active_weapon_idx] if p.weapons else None
    if w is None:
        gun = "no weapon"
    elif hasattr(w, "current_ammo"):
        gun = f"{getattr(w, 'name', 'gun').lower()} {w.current_ammo}/{w.total_ammo}"
    else:
        gun = f"{getattr(w, 'name', 'melee').lower()} (melee, hit within 1.7m)"
    extra = []
    if view.grid.near_cover(p.x, p.z):
        extra.append("near cover")
    if p.crouching:
        extra.append("crouched")
    extra.append("parry ready" if p.parry_cooldown <= 0 else "parry recharging")
    lines = [f"you hp {int(p.health)}, {gun}, " + ", ".join(extra)]
    lines.append(f"free: ahead {_free(view.grid, p.x, p.z, p.yaw)}m, left {_free(view.grid, p.x, p.z, p.yaw - 90)}m, "
                 f"right {_free(view.grid, p.x, p.z, p.yaw + 90)}m, back {_free(view.grid, p.x, p.z, p.yaw + 180)}m")
    enemies = sorted([f for f in m.fighters if f.team != me.team],
                     key=lambda f: math.hypot(f.body.x - p.x, f.body.z - p.z))
    for e in enemies[:2]:
        b = e.body
        if not e.alive:
            lines.append(f"enemy {e.name}: down")
            continue
        d = math.hypot(b.x - p.x, b.z - p.z)
        if d < 110 and view.grid.los(p.x, p.z, b.x, b.z):
            rel, turn = _bearing(p, *_lead_point(p, b, w))
            to_me = math.degrees(math.atan2(p.x - b.x, -(p.z - b.z)))
            aiming = abs(((to_me - b.yaw + 540.0) % 360.0) - 180.0) < 12.0
            state = ", crouched" if b.crouching else ""
            lines.append(f"enemy {e.name}: {turn} ({rel:+.0f}) {d:.0f}m, visible, hp {int(round(b.health, -1))}"
                         f"{state}{', aiming at you' if aiming else ''}")
        elif e.id in memory:
            mx, mz, ts = memory[e.id]
            _rel, turn = _bearing(p, mx, mz)
            lines.append(f"enemy {e.name}: not visible, last seen {turn} {math.hypot(mx - p.x, mz - p.z):.0f}m "
                         f"{t - ts:.0f}s ago")
        else:
            c = compass(b.x - p.x, b.z - p.z)
            lines.append(f"enemy {e.name}: not visible, heard to the {c}" if d < 30 else
                         f"enemy {e.name}: position unknown")
    inc = _incoming(view, me)
    if inc is not None:
        lines.append(f"bullet incoming from {inc}")
    pk = sorted(view.pickups(), key=lambda k: math.hypot(k[1] - p.x, k[2] - p.z))[:2]
    if pk:
        lines.append("pickups: " + ", ".join(f"{k} {_bearing(p, x, z)[1]} {math.hypot(x - p.x, z - p.z):.0f}m"
                                             for k, x, z in pk))
    lines.append(f"last 2s: dealt {sum(a for _, a in dealt):.0f}, took {sum(a for _, a in taken):.0f}")
    return "\n".join(lines)


def _aim_followed(text: str, keys: list[str]):
    """For a situation with a visible enemy: did the answer start by facing them (the hinted turn
    key, or a shot when the hint was "aim ahead")? None when no enemy was visible."""
    line = next((ln for ln in text.splitlines() if ln.startswith("enemy") and "visible" in ln
                 and "not visible" not in ln), None)
    if line is None or not keys:
        return None
    hint = line.split("aim ", 1)[1]
    first = keys[0].lstrip("+")
    if hint.startswith("ahead"):
        return "S" in keys[0] or first == "S"
    return first == hint[0]


def test_key_pilot(engine, n: int = 4, seed: int = 3) -> dict:
    """Ask a model for keys in n real arena situations; time to the first key and valid answers.
    Used by the menu's Test button and the tools."""
    from sim.fighters import FighterMatch
    from client.pilot import Pilot
    m = FighterMatch(seed, [{"name": "You"}, {"name": "AI"}])
    for f in m.fighters:
        f.controller = Pilot(None, seed=seed + f.id, name=f.name, zone=m.zone, zone_radius=m.zone_radius)
    me = m.fighters[1]
    rows = []
    for _k in range(n):
        for _ in range(40):
            m.step({f.id: f.controller.act(m.view(f), m.t, DT) for f in m.fighters if f.alive})
        while not me.alive and not m.outcome:          # a fighter that is down does not press keys
            m.step({f.id: f.controller.act(m.view(f), m.t, DT) for f in m.fighters if f.alive})
        msgs = few_shot_messages(situation(m.view(me), m.t, {}, [], []))
        parser, keys, first, t0 = KeyStreamParser(), [], None, time.perf_counter()
        err = ""
        try:
            stream = engine.stream(msgs, max_tokens=MAX_TOKENS, grammar=GRAMMAR, stop=["\n"], temperature=0.3)
            with contextlib.closing(stream) as pieces:
                for piece in pieces:
                    for key, chord in parser.feed(piece):
                        if first is None:
                            first = time.perf_counter() - t0
                        keys.append(("+" if chord else "") + key)
                    if parser.done:
                        break
        except Exception as exc:  # noqa: BLE001 - report any provider failure
            err = f"{type(exc).__name__}: {exc}"[:200]
        rows.append({"ok": bool(keys), "first_key_s": first, "total_s": time.perf_counter() - t0,
                     "keys": " ".join(keys), "error": err, "situation": msgs[-1]["content"],
                     "aim_ok": _aim_followed(msgs[-1]["content"], keys)})
    lat = sorted(r["first_key_s"] for r in rows if r["ok"])
    aimed = [r for r in rows if r.get("aim_ok") is not None]
    return {"states": n, "valid": sum(r["ok"] for r in rows),
            "aim_followed": f"{sum(r['aim_ok'] for r in aimed)}/{len(aimed)}",
            "first_key_p50_s": round(lat[len(lat) // 2], 3) if lat else None,
            "first_error": next((r["error"] for r in rows if r["error"]), ""),
            "sample_keys": next((r["keys"] for r in rows if r["keys"]), ""), "rows": rows}
