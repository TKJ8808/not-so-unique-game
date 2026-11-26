# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-92ec3503057b8f5a7182
"""Offline self-check of the model adapters: fake HTTP servers, no network, no real keys.

    python -m tools.check_llm_providers

Checks the portable schema, answer normalisation, the OpenAI-compatible fallback ladder and
parameter fallbacks, the Anthropic forced tool call, that keys come only from the player (never
the environment), that errors never contain
keys, and that consented web players never reach a third-party model unless allowed.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import httpx  # noqa: E402

from brain.llm.providers import (AnthropicEngine, OpenAICompatEngine, ProviderError, make_engine,  # noqa: E402
                                 normalize_orders, portable_schema)

SCHEMA = {"type": "object", "properties": {
    "orders": {"type": "array", "prefixItems": [
        {"type": "object", "properties": {"bot_id": {"const": "0"}, "action": {"enum": ["ATTACK", "FLANK"]},
                                          "target": {"enum": ["player", "cover"]}}, "required": ["bot_id", "action", "target"]},
        {"type": "object", "properties": {"bot_id": {"const": "1"}, "action": {"enum": ["DEFEND"]},
                                          "target": {"enum": ["player", "cover"]}}, "required": ["bot_id", "action", "target"]}]},
    "broadcast": {"type": "string", "maxLength": 90}}, "required": ["orders", "broadcast"]}
ANSWER = {"orders": {"bot_0": {"action": "FLANK", "target": "cover"}, "bot_1": {"action": "DEFEND", "target": "player"}},
          "broadcast": "Flank them."}
checks = []


def check(name, cond):
    checks.append((name, bool(cond)))
    print(("PASS " if cond else "FAIL ") + name)


# 1. portable schema shape
ps = portable_schema(SCHEMA)
o = ps["properties"]["orders"]
check("orders become one required property per bot", o["type"] == "object" and o["required"] == ["bot_0", "bot_1"])
check("no prefixItems/const/maxLength left", all(k not in json.dumps(ps) for k in ('"prefixItems"', '"const"', '"maxLength"')))
check("additionalProperties false everywhere", json.dumps(ps).count('"additionalProperties": false') == 4)
out = json.loads(normalize_orders(json.dumps(ANSWER)))
check("normalize back to list form", out["orders"] == [{"action": "FLANK", "target": "cover", "bot_id": "0"},
                                                        {"action": "DEFEND", "target": "player", "bot_id": "1"}])
check("fenced answers are unwrapped", json.loads(normalize_orders("```json\n" + json.dumps(ANSWER) + "\n```"))["broadcast"] == "Flank them.")

# 2. OpenAI-compatible: ladder json_schema_strict -> json_schema -> json_object, and parameter fallbacks
seen = []


def openai_handler(request: httpx.Request):
    body = json.loads(request.content)
    seen.append(body)
    assert request.headers["authorization"] == "Bearer sk-test-SECRET"
    rf = body.get("response_format", {})
    if "temperature" in body:
        return httpx.Response(400, json={"error": {"message": "Unsupported parameter: 'temperature'"}})
    if "max_tokens" in body:
        return httpx.Response(400, json={"error": {"message": "Use 'max_completion_tokens' instead of 'max_tokens'"}})
    if rf.get("type") == "json_schema":
        return httpx.Response(400, json={"error": {"message": "response_format json_schema is not supported"}})
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(ANSWER)}}],
                                     "usage": {"prompt_tokens": 10, "completion_tokens": 5}})


eng = OpenAICompatEngine("https://api.example.com/v1", "m", api_key="sk-test-SECRET", timeout_s=5,
                         client=httpx.Client(transport=httpx.MockTransport(openai_handler)))
txt = eng.chat("sys", "user", SCHEMA)
check("openai answer normalised", json.loads(txt)["orders"][0]["bot_id"] == "0")
check("fell back to json_object", eng.mode == "json_object" and seen[-1]["response_format"] == {"type": "json_object"})
check("dropped temperature, switched to max_completion_tokens",
      "temperature" not in seen[-1] and "max_completion_tokens" in seen[-1])
check("system and user messages sent", seen[-1]["messages"][0] == {"role": "system", "content": "sys"})
check("third party detected", eng.third_party and eng.info()["host"] == "api.example.com")


def failing(request):
    return httpx.Response(401, json={"error": {"message": "invalid api key"}})


bad = OpenAICompatEngine("https://api.example.com/v1", "m", api_key="sk-test-SECRET",
                         client=httpx.Client(transport=httpx.MockTransport(failing)))
try:
    bad.chat("s", "u", SCHEMA)
    check("auth failure raises", False)
except ProviderError as e:
    check("auth failure raises ProviderError without the key", "SECRET" not in str(e) and "401" in str(e))

# 3. Anthropic: forced tool call, tool input returned as orders
abody = {}


def anthropic_handler(request: httpx.Request):
    abody.update(json.loads(request.content))
    assert request.headers["x-api-key"] == "ak-SECRET" and request.headers["anthropic-version"] == "2023-06-01"
    assert request.url.path == "/v1/messages"
    return httpx.Response(200, json={"content": [{"type": "tool_use", "name": "issue_orders", "input": ANSWER}],
                                     "usage": {"input_tokens": 12, "output_tokens": 7}})


ae = AnthropicEngine("claude-x", "ak-SECRET", client=httpx.Client(transport=httpx.MockTransport(anthropic_handler)))
at = json.loads(ae.chat("sys", "user", SCHEMA))
check("anthropic tool input normalised", at["orders"][1]["bot_id"] == "1" and at["broadcast"] == "Flank them.")
check("anthropic request has forced tool and system", abody["tool_choice"] == {"type": "tool", "name": "issue_orders"}
      and abody["system"] == "sys" and abody["tools"][0]["input_schema"]["properties"]["orders"]["type"] == "object")

# 4. keys: only the player's explicit key; never the environment
os.environ["OPENAI_API_KEY"] = "env-key-must-not-be-used"
try:
    make_engine("openai", model="m")
    check("environment key is ignored (no key = error)", False)
except ValueError as e:
    check("environment key is ignored (no key = error)", "no API key" in str(e))
del os.environ["OPENAI_API_KEY"]
explicit = make_engine("openai", model="m", api_key="player-key")
check("player's explicit key used", explicit._headers.get("Authorization") == "Bearer player-key")
local = make_engine("ollama", model="any-model")
check("local preset: no key, not third party", "Authorization" not in local._headers and not local.third_party)

# 5. privacy: web (consented) matches never use a third-party model unless allowed
def llm_used(role: str, allow: bool) -> bool:
    from brain.coords import PYGAME
    from brain.llm.engine import StubEngine
    from brain.llm.scheduler import LLMScheduler
    from brain.protocol import parse_client_message
    from client import messages as msgs
    from server.config import load_settings
    from server.policy_store import PolicyStore
    from server.security import Secrets
    from server.session import Hub, MatchSession
    from server.storage import Storage
    from sim.game import GameSim

    class CloudStub(StubEngine):
        third_party = True

    s = load_settings(tempfile.mkdtemp(), bootstrap_policy=None, llm_allow_third_party_for_web=allow)
    hub = Hub(s, Storage(s.db_path), Secrets(s.data_dir), PolicyStore(s.policy_dir, None), None, [])
    hub.scheduler = LLMScheduler(CloudStub(), hub.deliver_llm, max_active=4)
    anon = "a1b2c3d4-0000-4000-8000-000000000000" if role == "web" else None
    sess = MatchSession(hub, role, PYGAME, anon, "check")
    out = sess.handle(parse_client_message(msgs.match_start(GameSim(5), f"m-{role}-{allow}")))
    hub.scheduler.close()
    hub.storage.close()
    return next(m for m in out if m["type"] == "match_ack")["llm"]


check("web player + third-party model: LLM off", llm_used("web", False) is False)
check("web player + third-party model + explicitly allowed: LLM on", llm_used("web", True) is True)
check("desktop player + third-party model: LLM on", llm_used("desktop", False) is True)

print(f"\n{sum(ok for _, ok in checks)}/{len(checks)} checks passed")
sys.exit(0 if all(ok for _, ok in checks) else 1)
