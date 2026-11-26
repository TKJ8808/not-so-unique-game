# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-8a47673052483f4428c1
import pytest

from brain.rules import RuleError, compile_condition, evaluate
from rag_system.tactical_db import TacticalDB


def test_basic_conditions():
    s = {"player_health": 25, "player_near_cover": True, "phase": "COMBAT"}
    assert evaluate("player_health < 30 AND player_near_cover", s)
    assert not evaluate("player_health > 30 OR NOT player_near_cover", s)
    assert evaluate("phase == 'COMBAT'", s)
    assert evaluate("10 < player_health <= 25", s)
    assert evaluate("", s)


def test_missing_variable_is_false():
    assert not evaluate("bot_health < 20", {"player_health": 10})


@pytest.mark.parametrize("payload", [
    "().__class__.__base__.__subclasses__()",
    "__import__('os').system('echo pwned')",
    "player_health < 30 or open('x')",
    "[x for x in range(10)]",
    "lambda: 1",
    "a.b == 1",
    "a[0] == 1",
])
def test_injection_payloads_rejected(payload):
    with pytest.raises(RuleError):
        compile_condition(payload)
    assert evaluate(payload, {"player_health": 10, "a": 1}) is False


def test_untrusted_string_values_are_inert():
    # The old evaluator pasted values into source text; a quote could break out.
    s = {"player_health": "1' or __import__('os').system('echo pwned') or '"}
    assert evaluate("player_health < 30", s) is False


def test_tactical_db_uses_safe_evaluator():
    db = TacticalDB()
    assert db.rules, "playbook should load"
    hits = db.query_by_condition({"player_health": 10, "player_near_cover": True})
    assert any(r["id"] == "T001" for r in hits)
    assert db._evaluate_condition("__import__('os')", {}) is False
