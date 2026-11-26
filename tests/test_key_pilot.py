# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-e092f86716051c24dc2b
"""The LLM key pilot (client/key_pilot.py) and the crouch / parry moves it can use."""
import json
import time

import httpx

from brain.llm.engine import StubEngine
from client.key_pilot import (GRAMMAR, KEYS, MAX_PRESSES, KeyExecutor, KeyPilot, KeyStreamParser, few_shot_messages,
                              situation)
from sim.fighters import FighterBullet, FighterMatch
from sim.game import DT
from sim.inputs import PlayerInput


# ------------------------------------------------------------------ parsing
def test_parser_presses_each_key_as_it_streams():
    p = KeyStreamParser()
    assert p.feed("R") == [("R", False)]              # pressed before the space after it arrives
    assert p.feed(" R") == [("R", False)]
    assert p.feed(" U+") == [("U", False)]
    assert p.feed("S") == [("S", True)]                # joined to the previous press
    assert p.feed(" K\n") == [("K", False)] and p.done
    assert p.feed(" S") == []                           # nothing after the newline


def test_parser_is_lenient_with_chatty_models():
    # only a word's first letter counts: "LEFT" is L (not L, E), "then" is nothing
    assert KeyStreamParser().feed("LEFT, then: S S") == [("L", False), ("S", False), ("S", False)]
    assert KeyStreamParser().feed("↑↑→ s") == [("U", False), ("U", False), ("R", False), ("S", False)]
    keys = KeyStreamParser().feed("S " * 20)
    assert len(keys) == MAX_PRESSES


def test_grammar_lists_every_key():
    for k in KEYS:
        assert f'"{k}"' in GRAMMAR


# ---------------------------------------------------------------- execution
def test_executor_turns_presses_into_inputs():
    e = KeyExecutor()
    for k, c in KeyStreamParser().feed("R U+S K C\n"):
        e.push(1, k, c)
    steps = [e.step() for _ in range(1 + KEYS["U"][1] + 1 + KEYS["C"][1] + 1)]
    assert steps[0].yaw_delta == 10.0 and steps[0].forward == 0.0
    run = steps[1:1 + KEYS["U"][1]]
    assert all(s.forward == 1.0 and s.fire for s in run)
    parry = steps[1 + KEYS["U"][1]]
    assert parry.parry and not parry.fire
    crouch = steps[2 + KEYS["U"][1]:2 + KEYS["U"][1] + KEYS["C"][1]]
    assert all(s.crouch for s in crouch)
    assert steps[-1] == PlayerInput()                  # nothing left: the fighter stands still


def test_a_new_answer_replaces_the_old_one():
    e = KeyExecutor()
    for k in "UUUU":
        e.push(1, k, False)
    e.step()
    e.push(2, "R", False)                              # the press in progress finishes first
    held = [e.step() for _ in range(KEYS["U"][1] - 1)]
    assert all(s.forward == 1.0 for s in held)
    assert e.step().yaw_delta == 10.0
    assert e.remaining_s() == 0.0


# ------------------------------------------------------------- the report
def test_situation_tells_the_model_which_keys_face_the_enemy():
    m = FighterMatch(3, [{"name": "Rex"}, {"name": "AI"}])
    me, rex = m.fighters[1], m.fighters[0]
    me.body.x, me.body.z, me.body.yaw = 400.0, 300.0, 0.0
    rex.body.x, rex.body.z = 400.0 + 10.0 * 0.5, 300.0 - 10.0 * 0.866      # 30 degrees right, 10 m
    text = situation(m.view(me), 0.0, {}, [], [])
    if "visible" in text:
        assert "aim R R R" in text
    assert text.splitlines()[0].startswith("you hp 100")
    msgs = few_shot_messages(text)
    assert msgs[0]["role"] == "system" and msgs[-1] == {"role": "user", "content": text}
    assert [x["role"] for x in msgs[1:-1]] == ["user", "assistant"] * ((len(msgs) - 2) // 2)


# --------------------------------------------------------- crouch and parry
def _duel():
    m = FighterMatch(5, [{"name": "A"}, {"name": "B"}])
    a, b = m.fighters
    a.body.x, a.body.z, b.body.x, b.body.z = 400.0, 300.0, 400.0, 290.0     # b is 10 m north of a
    a.body.y = b.body.y = 0.0
    a.body.yaw, b.body.yaw = 0.0, 180.0                                      # facing each other
    m.bullets = []
    return m, a, b


def test_parry_blocks_a_bullet_from_the_front():
    m, a, b = _duel()
    b.body.apply_input(PlayerInput(parry=True), DT, m.arena)
    hp = b.body.health
    m.bullets = [FighterBullet((400.0, 0.8, 292.0), (0.0, 0.0, -1.0), 60.0, 20.0, a.id, a.team)]
    for _ in range(3):
        m._update_bullets()
    assert b.body.health == hp
    assert any(ev["kind"] == "parry" for ev in b.events)


def test_parry_does_not_cover_the_back():
    m, a, b = _duel()
    b.body.yaw = 0.0                                                         # turned away from a
    b.body.apply_input(PlayerInput(parry=True), DT, m.arena)
    hp = b.body.health
    m.bullets = [FighterBullet((400.0, 0.8, 292.0), (0.0, 0.0, -1.0), 60.0, 20.0, a.id, a.team)]
    for _ in range(3):
        m._update_bullets()
    assert b.body.health < hp


def test_crouching_ducks_under_a_head_high_shot():
    m, a, b = _duel()
    shot = (400.0, 1.45, 292.0)                                              # passes at head height
    m.bullets = [FighterBullet(shot, (0.0, 0.0, -1.0), 60.0, 20.0, a.id, a.team)]
    hp = b.body.health
    for _ in range(3):
        m._update_bullets()
    assert b.body.health < hp                                                # standing: hit
    m, a, b = _duel()
    b.body.apply_input(PlayerInput(crouch=True), DT, m.arena)
    assert b.body.crouching
    m.bullets = [FighterBullet(shot, (0.0, 0.0, -1.0), 60.0, 20.0, a.id, a.team)]
    hp = b.body.health
    for _ in range(3):
        m._update_bullets()
    assert b.body.health == hp                                               # crouched: missed


def test_crouching_halves_speed():
    m, a, _b = _duel()
    x0 = a.body.z
    a.body.apply_input(PlayerInput(forward=1.0), DT, m.arena)
    walk = abs(a.body.z - x0)
    x1 = a.body.z
    a.body.apply_input(PlayerInput(forward=1.0, crouch=True), DT, m.arena)
    assert abs(abs(a.body.z - x1) - walk * 0.5) < 1e-6


# ------------------------------------------------------- a match, end to end
def test_key_pilot_plays_a_match_with_a_streaming_model():
    eng = StubEngine(reply="R S S U+S\n", delay=0.001)
    m = FighterMatch(9, [{"name": "Bot"}, {"name": "LLM"}], round_s=20.0)
    from client.pilot import Pilot
    m.fighters[0].controller = Pilot(None, seed=1, name="Bot", zone=m.zone, zone_radius=m.zone_radius)
    kp = KeyPilot(eng, name="LLM")
    m.fighters[1].controller = kp
    fired = 0
    t_end = time.time() + 20
    while not m.outcome and time.time() < t_end:
        inputs = {f.id: f.controller.act(m.view(f), m.t, DT) for f in m.fighters if f.alive}
        fired += bool(inputs.get(1) and inputs[1].fire)
        m.step(inputs)
        time.sleep(0.002)
    kp.worker.close()
    st = kp.stats()
    assert st["valid"] >= 3 and st["errors"] == 0
    assert st["first_key_p50_s"] is not None and st["first_key_p50_s"] < 0.1
    assert fired > 0 and kp.key_counts["S"] > 0 and kp.key_counts["R"] > 0
    assert "→" in kp.summary() or "S" in kp.summary()


# --------------------------------------------------------- remote streaming
def test_openai_compatible_stream_yields_pieces():
    from brain.llm.providers import OpenAICompatEngine
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        chunks = ["R", " R", " S", "\n"]
        sse = "".join(f'data: {json.dumps({"choices": [{"delta": {"content": c}}]})}\n\n' for c in chunks)
        return httpx.Response(200, text=sse + "data: [DONE]\n\n", headers={"content-type": "text/event-stream"})

    eng = OpenAICompatEngine("https://api.example.com/v1", "m", api_key="k",
                             client=httpx.Client(transport=httpx.MockTransport(handler)))
    out = list(eng.stream(few_shot_messages("x"), max_tokens=20, stop=["\n"]))
    assert "".join(out) == "R R S\n"
    assert seen["body"]["stream"] is True and seen["body"]["stop"] == ["\n"]


def test_anthropic_stream_yields_pieces():
    from brain.llm.providers import AnthropicEngine
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        events = [{"type": "message_start"}, {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "L"}},
                  {"type": "content_block_delta", "delta": {"type": "text_delta", "text": " S\n"}}, {"type": "message_stop"}]
        sse = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

    eng = AnthropicEngine("claude-x", "k", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "".join(eng.stream(few_shot_messages("x"), stop=["\n"])) == "L S\n"
    b = seen["body"]
    assert b["stream"] is True and "stop_sequences" not in b          # whitespace-only stops are not sent
    assert b["system"] and all(m["role"] != "system" for m in b["messages"])


def test_briefing_runs_before_the_match_and_presses_nothing():
    eng = StubEngine(reply="R R R\n")
    m = FighterMatch(4, [{"name": "Bot"}, {"name": "LLM"}])
    kp = KeyPilot(eng, name="LLM")             # the briefing starts here, during loading
    t_end = time.time() + 5
    while kp.worker.warm_s is None and time.time() < t_end:
        time.sleep(0.005)
    assert kp.worker.warm_s is not None and eng.calls == 1
    assert kp.worker.out.empty() and kp.worker.calls == 0     # its keys were thrown away
    assert "briefed" in kp.model_line()[0]
    kp.act(m.view(m.fighters[1]), 0.0, DT)                    # the first real request goes out now
    kp.worker.close()


def test_a_slow_model_still_plays_the_playbook_fills_the_gaps():
    eng = StubEngine(reply="S S\n", delay=0.4)            # about 1.6 s per answer: much slower than the game
    m = FighterMatch(6, [{"name": "Bot"}, {"name": "LLM"}])
    kp = KeyPilot(eng, name="LLM", zone=m.zone, zone_radius=m.zone_radius)
    me = m.fighters[1]
    moved = False
    x0, z0 = me.body.x, me.body.z
    t_end = time.time() + 4.0
    while time.time() < t_end and not m.outcome:
        inp = kp.act(m.view(me), m.t, DT)
        m.step({me.id: inp})
        moved = moved or abs(me.body.x - x0) + abs(me.body.z - z0) > 0.5
        time.sleep(DT)
    kp.worker.close()
    assert moved, "the fighter must not stand still while a slow model thinks"
    assert kp.steps_standin > 0 and kp.steps_model > 0
    assert 0.0 < kp.stats()["llm_share"] < 1.0
    assert "model drove" in kp.model_line()[0]


def test_no_standin_when_asked_for():
    kp = KeyPilot(StubEngine(reply="S\n", delay=0.5), name="LLM", standin=False)
    m = FighterMatch(6, [{"name": "Bot"}, {"name": "LLM"}])
    for _ in range(20):
        kp.act(m.view(m.fighters[1]), m.t, DT)
    kp.worker.close()
    assert kp.steps_standin == 0


def test_thinking_model_gets_room_to_answer():
    """A reasoning model spends its token budget thinking; an empty, cut-off answer is asked again
    with room (chat and stream), and later requests keep the bigger budget."""
    from brain.llm.providers import REASONING_BUDGET, OpenAICompatEngine
    budgets = []

    def handler(request):
        body = json.loads(request.content)
        budget = body.get("max_tokens")
        budgets.append(budget)
        roomy = budget > REASONING_BUDGET
        if body.get("stream"):
            ev = [{"choices": [{"delta": {"reasoning_content": "hmm"}}]}]
            ev += ([{"choices": [{"delta": {"content": "S S\n"}, "finish_reason": "stop"}]}] if roomy else
                   [{"choices": [{"delta": {}, "finish_reason": "length"}]}])
            sse = "".join(f"data: {json.dumps(e)}\n\n" for e in ev) + "data: [DONE]\n\n"
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})
        msg = {"role": "assistant", "reasoning_content": "hmm", "content": '{"tactic": "RUSH"}' if roomy else None}
        return httpx.Response(200, json={"choices": [{"message": msg, "finish_reason": "stop" if roomy else "length"}]})

    eng = OpenAICompatEngine("https://api.example.com/v1", "m", api_key="k", timeout_s=10,
                             client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "RUSH" in eng.chat("sys", "user", None)
    assert budgets[0] < REASONING_BUDGET < budgets[1]
    assert "".join(eng.stream(few_shot_messages("x"), max_tokens=20)) == "S S\n"
    assert budgets[-1] > REASONING_BUDGET            # remembered: no wasted first try
