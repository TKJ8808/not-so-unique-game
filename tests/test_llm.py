# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-eba9761253c139c766e3
import json
import threading
import time

import pytest

from brain.llm.commander import PromptContext, ROLE_ACTIONS, build_prompt, validate_output
from brain.llm.engine import StubEngine
from brain.llm.scheduler import LLMRequest, LLMScheduler
from brain.plans import CoverIndex, PlanState, TacticalView, generate_orders


def _ctx(plan="PINCER_PUSH"):
    bots = [{"id": str(i), "x": 100.0 + 5 * i, "z": 100.0, "hp": 80, "alive": True} for i in range(4)]
    view = TacticalView(t=0.0, player_pos=(130.0, 140.0), player_vel=(0.0, 0.0), player_hp=100, bots=bots,
                        cover=CoverIndex([(120.0, 130.0), (140.0, 150.0)]))
    tmpl = generate_orders(plan, view, PlanState(plan))
    return PromptContext(plan=plan, archetype="CAMPER", archetype_scores={"CAMPER": 0.8, "RUSHER": 0.2},
                         signals=["stationary_streak high (+2.0)"], propensity=0.7, ucb=None, view=view,
                         template=tmpl)


def test_prompt_contains_plan_archetype_and_roles():
    ctx = _ctx()
    p = build_prompt(ctx)
    assert "PINCER_PUSH" in p and "CAMPER" in p
    for o in ctx.template:
        assert f"bot_id={o.bot_id}" in p


def test_valid_output_accepted():
    ctx = _ctx()
    out = StubEngine().generate(build_prompt(ctx))
    res = validate_output(out, ctx)
    assert res.ok, res.error
    assert sorted(str(o.bot_id) for o in res.orders) == ["0", "1", "2", "3"]


@pytest.mark.parametrize("bad, reason", [
    ("not json at all", "parse"),
    (json.dumps({"orders": [], "broadcast": "x"}), "missing"),
    (json.dumps({"orders": [{"bot_id": "9", "action": "ATTACK", "target": "player"}], "broadcast": ""}), "unknown"),
])
def test_invalid_outputs_rejected(bad, reason):
    res = validate_output(bad, _ctx())
    assert not res.ok and reason in res.error


def test_role_constraint_enforced():
    ctx = _ctx("PRESSURE_RELIEF")
    orders = [{"bot_id": str(o.bot_id), "action": "ATTACK", "target": "player"} for o in ctx.template]
    res = validate_output(json.dumps({"orders": orders, "broadcast": "go"}), ctx)
    assert not res.ok and "not allowed" in res.error
    assert "ATTACK" not in ROLE_ACTIONS["REGROUP"]


def test_broadcast_is_sanitized():
    ctx = _ctx()
    orders = [{"bot_id": str(o.bot_id), "action": o.action, "target": "plan"} for o in ctx.template]
    res = validate_output(json.dumps({"orders": orders, "broadcast": "x" * 250 + "<|im_start|>"}), ctx)
    assert res.ok and len(res.broadcast) <= 100 and "<|" not in res.broadcast


def _collect():
    got, ev = [], threading.Event()

    def deliver(mid, wid, res, meta):
        got.append((mid, wid, res.ok))
        ev.set()
    return got, ev, deliver


def test_scheduler_latest_only_and_stale_drop():
    got, ev, deliver = _collect()
    eng = StubEngine(delay=0.2)
    sch = LLMScheduler(eng, deliver, max_active=2, max_age_s=5.0)
    assert sch.register("m1")
    ctx = _ctx()
    key = ("0", "1", "2", "3")
    sch.submit(LLMRequest("m1", 0, key, ctx))
    time.sleep(0.05)   # worker picks up window 0
    sch.submit(LLMRequest("m1", 1, key, ctx))
    sch.submit(LLMRequest("m1", 2, key, ctx))   # replaces window 1
    time.sleep(0.8)
    assert [g[1] for g in got] == [0, 2]
    assert sch.stats["replaced"] == 1
    # roster change makes a pending request stale
    sch.submit(LLMRequest("m1", 3, key, ctx))
    sch.set_roster("m1", ("0", "1"))
    time.sleep(0.6)
    assert all(g[1] != 3 for g in got)
    assert sch.stats["stale_dropped"] >= 1
    sch.close()


def test_scheduler_cap():
    got, ev, deliver = _collect()
    sch = LLMScheduler(StubEngine(), deliver, max_active=1)
    assert sch.register("a")
    assert not sch.register("b")
    assert not sch.submit(LLMRequest("b", 0, (), _ctx()))
    assert sch.metrics()["rejected_cap"] == 1
    sch.close()


def test_scheduler_repairs_once():
    ctx = _ctx()
    good = StubEngine().generate(build_prompt(ctx))
    replies = iter(["garbage", good])
    eng = StubEngine(reply=lambda p: next(replies))
    got, ev, deliver = _collect()
    sch = LLMScheduler(eng, deliver, max_active=1, max_age_s=10.0)
    sch.register("m")
    sch.submit(LLMRequest("m", 0, ("0", "1", "2", "3"), ctx))
    assert ev.wait(3.0)
    assert got[0][2] is True and sch.stats["repaired"] == 1
    sch.close()


def test_post_round_coaching_and_prompt_injection():
    from types import SimpleNamespace
    from brain.llm.commander import coach_prompt, parse_coach_lesson
    from server.session import _run_post_match_coach

    sys_p, usr_p, schema = coach_prompt({"outcome": "loss", "round_s": 90})
    assert "lesson" in schema["required"] and "outcome=loss" in usr_p
    assert parse_coach_lesson('{"lesson": "Use cover before pushing mid."}') == "Use cover before pushing mid."
    assert parse_coach_lesson("Flank earlier\nwhen outnumbered.") == "Flank earlier when outnumbered."

    ctx = _ctx()
    ctx.coach_lessons = ["Use cover before pushing mid."]
    prompt = build_prompt(ctx)
    assert "COACH LESSONS" in prompt and "Use cover before pushing mid." in prompt

    hub = SimpleNamespace(session_lessons={})
    pushed = []
    eng = StubEngine(reply=lambda p: '{"lesson": "Pressure from two angles."}')
    _run_post_match_coach(hub, "player1", eng, {"outcome": "loss", "windows": 4}, pushed.extend)
    assert hub.session_lessons["player1"] == ["Pressure from two angles."]
    assert pushed == [{"type": "coach_note", "lesson": "Pressure from two angles.", "outcome": "loss"}]
