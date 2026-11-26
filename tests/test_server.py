# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-cd69b91907ad7b0d3fc8
import json
import math
import os
import time
import uuid
from collections import deque

import numpy as np
import pytest

from brain.coords import PYGAME, WorldFrame
from brain.features import CONTEXT_DIM
from brain.plans import OFFSETS, PLAN_NAMES
from brain.policy import make_policy
from brain.protocol import parse_client_message
from server.config import load_settings
from server.policy_store import PolicyStore
from server.security import Secrets
from server.session import Hub, MatchSession
from server.storage import Storage
from tools.sim_client import SimClient

Z_UP_CM = WorldFrame(100.0, "z")       # a centimeter, Z-up client frame (still supported by the protocol)


# ---------------------------------------------------------------- fixtures
def make_hub(tmp_path, **overrides):
    s = load_settings(str(tmp_path), bootstrap_policy=None, **overrides)
    return Hub(s, Storage(s.db_path), Secrets(s.data_dir), PolicyStore(s.policy_dir, None,
               cap_per_day=s.influence_cap_per_day, max_share=s.influence_max_share), None, [])


class FakeWS:
    """Routes a SimClient's messages straight into a session."""

    def __init__(self, session):
        self.session = session
        self.inbox = deque()
        self.sent = []

    def send(self, text):
        data = json.loads(text)
        self.sent.append(data)
        out = self.session.handle(parse_client_message(data))
        self.inbox.extend(json.dumps(m) for m in out)

    def recv(self, timeout=None):
        if not self.inbox:
            raise TimeoutError
        return self.inbox.popleft()


def play(session, frame, seed=3, agent="RUSHER", round_duration=120.0):
    ws = FakeWS(session)
    c = SimClient(ws, frame, seed=seed, archetype=agent, verbose=False, round_duration=round_duration)
    return c, c.play()


# ------------------------------------------------------------ session tests
def test_full_match_produces_plans_orders_and_snapshot(tmp_path):
    hub = make_hub(tmp_path)
    v0 = hub.policy_store.policy.version
    sess = MatchSession(hub, "sim", PYGAME, None, "test")
    c, r = play(sess, PYGAME)
    assert r["counts"]["plan"] >= 1 and r["counts"]["orders"] >= 1
    assert r["summary"] is not None and r["summary"]["windows"] >= 1
    assert hub.policy_store.policy.version == v0 + 1
    assert os.path.exists(os.path.join(hub.settings.policy_dir, f"v{v0 + 1:05d}.npz"))
    st = hub.storage.stats()
    assert st["matches_ended"] == 1 and st["windows"] == r["summary"]["windows"]
    assert st["windows_used_for_update"] >= 1


def test_z_up_cm_flank_targets_are_cm_and_on_ground(tmp_path):
    hub = make_hub(tmp_path)
    hub.policy_store.policy = make_policy("fixed:PINCER_PUSH", PLAN_NAMES, CONTEXT_DIM)
    sess = MatchSession(hub, "sim", Z_UP_CM, None, "test")
    ws = FakeWS(sess)
    c = SimClient(ws, Z_UP_CM, seed=5, archetype="CAMPER", verbose=False)
    c.match_start()
    sim = c.sim
    from sim.game import DT
    flank = None
    for _ in range(40):
        sim.step(c.agent.act(sim, sim.t, DT))
        if sim.step_i % 2 == 0:
            ws.send(json.dumps(c._state()))
        msgs = [json.loads(m) for m in ws.inbox]
        ws.inbox.clear()
        for m in msgs:
            if m["type"] == "orders":
                flank = [o for o in m["orders"] if o["action"] == "FLANK"] or flank
        if flank:
            break
    assert flank, "expected FLANK orders under PINCER_PUSH"
    px_cm, py_cm = sim.player.x * 100, sim.player.z * 100
    for o in flank:
        x, y, z = o["target_pos"]
        d_m = math.hypot(x - px_cm, y - py_cm) / 100.0
        assert abs(d_m - OFFSETS["flank"]) < 1.0 or d_m < OFFSETS["flank"]   # clamped near edges only
        assert d_m > 5.0, "flank offset must be meters, not centimeters"
        assert abs(z - 0.0) < 1e-6, "target must keep the bot's ground height (Z up)"


def test_coordinate_roundtrip():
    rng = np.random.default_rng(0)
    for frame in (PYGAME, Z_UP_CM, WorldFrame(50.0, "z")):
        for _ in range(100):
            x, y, z = rng.uniform(-500, 500, size=3)
            p = frame.from_brain(x, y, z)
            assert np.allclose(frame.to_brain(p), (x, y, z))
    assert Z_UP_CM.to_brain((100.0, 200.0, 50.0)) == (1.0, 0.5, 2.0)
    assert Z_UP_CM.yaw_to_brain(0.0) == 90.0


def test_order_result_failed_triggers_new_order(tmp_path):
    hub = make_hub(tmp_path)
    sess = MatchSession(hub, "sim", PYGAME, None, "test")
    ws = FakeWS(sess)
    c = SimClient(ws, PYGAME, seed=7, verbose=False)
    c.match_start()
    ws.send(json.dumps(c._state()))
    orders = [json.loads(m) for m in ws.inbox if json.loads(m)["type"] == "orders"]
    assert orders
    o = orders[0]["orders"][0]
    out = sess.handle(parse_client_message({"type": "order_result", "order_id": o["order_id"],
                                            "bot_id": o["bot_id"], "status": "FAILED"}))
    assert out and out[0]["type"] == "orders"
    new = out[0]["orders"][0]
    assert new["bot_id"] == o["bot_id"] and new["order_id"] != o["order_id"]
    assert new["target_pos"] != o["target_pos"]


def test_roster_pruning(tmp_path):
    hub = make_hub(tmp_path, bot_prune_s=0.05)
    sess = MatchSession(hub, "sim", PYGAME, None, "test")
    sess.handle(parse_client_message({"type": "match_start", "match_id": "m", "roster": [
        {"bot_id": "a", "max_hp": 80}, {"bot_id": "b", "max_hp": 80}]}))
    base = {"type": "state", "t": 0.0, "player": {"pos": [10, 0, 10], "hp": 100}}
    sess.handle(parse_client_message(dict(base, bots=[{"id": "a", "pos": [50, 0, 50], "hp": 80},
                                                      {"id": "b", "pos": [60, 0, 50], "hp": 80}])))
    assert set(sess.roster) == {"a", "b"}
    time.sleep(0.1)
    sess.handle(parse_client_message(dict(base, t=0.1, bots=[{"id": "a", "pos": [50, 0, 50], "hp": 80}])))
    assert set(sess.roster) == {"a"}


def test_influence_cap_limits_updates(tmp_path):
    hub = make_hub(tmp_path, influence_cap_per_day=1, window_s=5.0)
    anon = str(uuid.uuid4())
    sess = MatchSession(hub, "web", PYGAME, anon, "test")
    c, r = play(sess, PYGAME, seed=9, round_duration=60.0)
    assert r["summary"]["windows"] >= 3
    assert r["summary"]["windows_used_for_update"] <= 1


def test_plausibility_filter_rejects_teleports(tmp_path):
    hub = make_hub(tmp_path, window_s=5.0)
    sess = MatchSession(hub, "sim", PYGAME, None, "test")
    sess.handle(parse_client_message({"type": "match_start", "match_id": "m", "roster": [{"bot_id": "a"}]}))
    for i in range(80):
        x = 10.0 if i % 2 == 0 else 700.0   # 690 m jumps every 0.1 s
        sess.handle(parse_client_message({"type": "state", "t": i * 0.1, "player": {"pos": [x, 0, 10], "hp": 100},
                                          "bots": [{"id": "a", "pos": [50, 0, 50], "hp": 80}]}))
    recs = sess.brain.records
    assert recs and all(not r.get("plausible", True) for r in recs)
    assert all(not r["used_for_update"] for r in recs)


def test_rollback_and_freeze(tmp_path):
    hub = make_hub(tmp_path)
    ps = hub.policy_store
    x = np.ones(CONTEXT_DIM)
    A0 = ps.policy.A.copy()
    ps.policy.update(0, x, 1.0)
    v1 = ps.snapshot()
    ps.rollback()
    assert np.allclose(ps.policy.A, A0)
    assert ps.policy.version == v1 + 1
    ps.set_frozen(True)
    ps.policy.update(0, x, 1.0)
    assert np.allclose(ps.policy.A, A0)
    ps2 = PolicyStore(hub.settings.policy_dir, None)
    assert ps2.policy.frozen


# ------------------------------------------------------------ HTTP / WS tests
@pytest.fixture()
def client(tmp_path):
    from fastapi.testclient import TestClient
    from server.app import create_app
    s = load_settings(str(tmp_path), bootstrap_policy=None, consent_per_ip_per_hour=3)
    with TestClient(create_app(s)) as c:
        yield c, s


def _consent(c):
    anon = str(uuid.uuid4())
    r = c.post("/v1/consent", json={"anon_id": anon, "consent_version": "2026-10-v1"})
    return anon, r


def test_consent_and_rate_limit(client):
    c, s = client
    _a, r = _consent(c)
    assert r.status_code == 200 and "token" in r.json()
    assert c.post("/v1/consent", json={"anon_id": "not-a-uuid", "consent_version": "2026-10-v1"}).status_code == 400
    _consent(c)
    assert _consent(c)[1].status_code == 429


def test_cors_only_for_allowed_origins_and_public_paths(client):
    c, s = client
    ok, bad = s.allowed_origins[0], "https://evil.example"
    pre = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
    r = c.options("/v1/consent", headers=dict(pre, Origin=ok))
    assert r.status_code == 204 and r.headers["access-control-allow-origin"] == ok
    assert c.options("/v1/consent", headers=dict(pre, Origin=bad)).status_code == 403
    assert c.get("/v1/health", headers={"Origin": ok}).headers.get("access-control-allow-origin") == ok
    assert "access-control-allow-origin" not in c.get("/v1/health", headers={"Origin": bad}).headers
    assert "access-control-allow-origin" not in c.get("/admin/status", headers={"Origin": ok}).headers


def test_ws_requires_hello_and_auth(client):
    c, s = client
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text("garbage")
        assert ws.receive_json()["code"] == "hello_required"
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text(json.dumps({"type": "hello", "role": "web", "token": "x.1.y"}))
        assert ws.receive_json()["code"] == "auth"
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text(json.dumps({"type": "hello", "role": "desktop", "api_key": "wrong"}))
        assert ws.receive_json()["code"] == "auth"
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text(json.dumps({"type": "hello", "role": "ue5", "api_key": "wrong"}))   # role removed
        assert ws.receive_json()["code"] == "hello_required"


def test_ws_web_session_size_limit_and_injection(client):
    c, s = client
    _a, r = _consent(c)
    token = r.json()["token"]
    with c.websocket_connect("/v1/ws", headers={"origin": "http://localhost:8000"}) as ws:
        ws.send_text(json.dumps({"type": "hello", "role": "web", "token": token}))
        assert ws.receive_json()["type"] == "welcome"
        ws.send_text("x" * (70 * 1024))
        assert ws.receive_json()["code"] == "too_large"
        ws.send_text(json.dumps({"type": "match_start", "match_id": "m1", "roster": [{"bot_id": "0"}]}))
        assert ws.receive_json()["type"] == "match_ack"
        ws.send_text(json.dumps({"type": "state", "t": 0, "player": {
            "pos": [1, 0, 1], "hp": "1' or __import__('os').system('echo pwned') or '"}, "bots": []}))
        assert ws.receive_json()["code"] == "invalid"
        ws.send_text(json.dumps({"type": "state", "t": 0, "player": {"pos": [10, 0, 10], "hp": 100},
                                 "bots": [{"id": "0", "pos": [40, 0, 40], "hp": 80}]}))
        got = [ws.receive_json()["type"], ws.receive_json()["type"]]
        assert got == ["plan", "orders"]
        ws.send_text(json.dumps({"type": "match_end", "outcome": "loss", "t": 1.0}))
        assert ws.receive_json()["type"] == "match_summary"


def test_ws_rejects_bad_origin(client):
    c, s = client
    _a, r = _consent(c)
    with c.websocket_connect("/v1/ws", headers={"origin": "https://evil.example"}) as ws:
        ws.send_text(json.dumps({"type": "hello", "role": "web", "token": r.json()["token"]}))
        assert ws.receive_json()["code"] == "origin"


def test_delete_by_token(client):
    c, s = client
    anon, r = _consent(c)
    token = r.json()["token"]
    out = c.post("/v1/data/delete", json={"token": token})
    assert out.status_code == 200 and out.json()["deleted"]["players"] == 1
    assert c.post("/v1/data/delete", json={"token": "bad.1.sig"}).status_code == 401


def test_admin_is_local_only_and_old_ws_is_gone(client, monkeypatch):
    c, s = client
    assert c.get("/admin/status").status_code == 404            # TestClient is not loopback
    with pytest.raises(Exception):
        with c.websocket_connect("/ws") as ws:                  # the old Unreal endpoint was removed
            ws.receive_text()
    import server.app as app_mod
    monkeypatch.setattr(app_mod, "is_direct_local", lambda client, headers: True)
    assert c.get("/admin/status").status_code == 401
    key = open(os.path.join(s.data_dir, "admin.key"), encoding="utf-8").read().strip()
    st = c.get("/admin/status", headers={"x-admin-key": key})
    assert st.status_code == 200 and "policy" in st.json()
    v = st.json()["policy"]["version"]
    assert c.post("/admin/policy/freeze", headers={"x-admin-key": key}).json()["frozen"] is True
    assert c.post("/admin/policy/unfreeze", headers={"x-admin-key": key}).json()["frozen"] is False
    assert c.post("/admin/policy/rollback", headers={"x-admin-key": key}).status_code in (200, 409)


# ------------------------------------------------------------ players' own API keys
def _desktop_hello(s, **extra):
    key = open(os.path.join(s.data_dir, "client_api_key"), encoding="utf-8").read().strip()
    return dict({"type": "hello", "role": "desktop", "api_key": key}, **extra)


def test_player_engine_commands_their_match_and_is_dropped(tmp_path):
    from brain.llm.engine import StubEngine
    from brain.llm.scheduler import LLMScheduler
    hub = make_hub(tmp_path, window_s=5.0, llm_cadence_s=1.0)
    hub.scheduler = LLMScheduler(None, hub.deliver_llm, max_active=0, workers=2)   # no server model at all
    eng = StubEngine()
    eng.third_party = True
    sess = MatchSession(hub, "web", PYGAME, str(uuid.uuid4()), "test", engine=eng)
    received = []
    sess.push = received.extend
    out = sess.handle(parse_client_message({"type": "match_start", "match_id": "m",
                                            "roster": [{"bot_id": "0"}, {"bot_id": "1"}]}))
    # a web player with their own third-party key gets the LLM; the shared cap (0) does not apply
    assert next(m for m in out if m["type"] == "match_ack")["llm"] is True
    deadline = time.time() + 10
    i = 0
    while not any(m["type"] == "orders" and m.get("source") == "llm" for m in received) and time.time() < deadline:
        sess.handle(parse_client_message({"type": "state", "t": i * 0.1, "player": {"pos": [100, 0, 100], "hp": 100},
                                          "bots": [{"id": "0", "pos": [150, 0, 150], "hp": 80},
                                                   {"id": "1", "pos": [160, 0, 150], "hp": 80}]}))
        i += 1
        time.sleep(0.02)
    assert eng.calls >= 1
    assert any(m["type"] == "orders" and m.get("source") == "llm" for m in received)
    assert hub.scheduler.metrics()["player_key_matches"] == 1
    sess.close()
    assert sess.engine is None
    hub.scheduler.close()


def test_no_key_and_no_server_model_means_template_orders(tmp_path):
    from brain.llm.scheduler import LLMScheduler
    hub = make_hub(tmp_path)
    hub.scheduler = LLMScheduler(None, hub.deliver_llm, max_active=4)
    sess = MatchSession(hub, "desktop", PYGAME, None, "test")
    out = sess.handle(parse_client_message({"type": "match_start", "match_id": "m", "roster": [{"bot_id": "0"}]}))
    assert next(m for m in out if m["type"] == "match_ack")["llm"] is False
    sess.close()
    hub.scheduler.close()


def test_ws_player_key_accepted_and_never_stored_or_logged(client):
    c, s = client
    secret = "sk-test-PLAYER-SECRET-1234567890"
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text(json.dumps(_desktop_hello(s, llm={"preset": "openai", "model": "some-model", "api_key": secret})))
        w = ws.receive_json()
        assert w["type"] == "welcome" and w["llm"] is True and w["llm_source"] == "player_key"
        assert "llm_error" not in w
        ws.send_text(json.dumps({"type": "match_start", "match_id": "m1", "roster": [{"bot_id": "0"}]}))
        assert ws.receive_json()["llm"] is True
        ws.send_text(json.dumps({"type": "match_end", "outcome": "abort"}))
        assert ws.receive_json()["type"] == "match_summary"
    for root, _dirs, files in os.walk(s.data_dir):
        for f in files:
            with open(os.path.join(root, f), "rb") as fh:
                assert secret.encode() not in fh.read(), f"the player's key was written to {f}"


def test_ws_local_profile_requires_loopback_and_local_admin_key(client, monkeypatch):
    import server.app as app_mod

    c, s = client
    admin_key = open(os.path.join(s.data_dir, "admin.key"), encoding="utf-8").read().strip()
    monkeypatch.setattr(app_mod, "is_direct_local", lambda *_args: True)
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text(json.dumps(_desktop_hello(s, local_profile_id="story-combat")))
        assert ws.receive_json()["code"] == "auth"

    monkeypatch.setattr(app_mod, "is_direct_local", lambda *_args: False)
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text(json.dumps(_desktop_hello(
            s, local_profile_id="story-combat", local_profile_key=admin_key)))
        assert ws.receive_json()["code"] == "auth"


def test_ws_local_profile_is_resolved_on_server(client, monkeypatch):
    from brain.llm.engine import StubEngine
    import server.app as app_mod

    c, s = client
    admin_key = open(os.path.join(s.data_dir, "admin.key"), encoding="utf-8").read().strip()
    engine = StubEngine()
    monkeypatch.setattr(app_mod, "is_direct_local", lambda *_args: True)
    monkeypatch.setattr(app_mod, "_local_profile_engine", lambda _profile_id: (engine, None))
    with c.websocket_connect("/v1/ws") as ws:
        ws.send_text(json.dumps(_desktop_hello(
            s, local_profile_id="story-combat", local_profile_key=admin_key)))
        welcome = ws.receive_json()
        assert welcome["llm"] is True
        assert welcome["llm_source"] == "local_profile"
        ws.send_text(json.dumps({
            "type": "match_start", "match_id": "story-profile-test", "roster": [{"bot_id": "enemy"}],
        }))
        assert ws.receive_json()["type"] == "match_ack"
        ws.send_text(json.dumps({"type": "match_end", "outcome": "abort"}))
        assert ws.receive_json()["type"] == "match_summary"


def test_ws_player_key_only_for_fixed_cloud_providers(client):
    c, s = client
    for preset in ("ollama", "vllm", "custom", "http://169.254.169.254"):
        with c.websocket_connect("/v1/ws") as ws:
            ws.send_text(json.dumps(_desktop_hello(s, llm={"preset": preset, "model": "m", "api_key": "k"})))
            w = ws.receive_json()
            assert w["type"] == "welcome" and w["llm"] is False and w["llm_source"] is None
            assert "unknown provider" in w["llm_error"]


def test_ws_player_keys_can_be_turned_off(tmp_path):
    from fastapi.testclient import TestClient
    from server.app import create_app
    s = load_settings(str(tmp_path), bootstrap_policy=None, llm_player_keys=False)
    with TestClient(create_app(s)) as c:
        with c.websocket_connect("/v1/ws") as ws:
            ws.send_text(json.dumps(_desktop_hello(s, llm={"preset": "openai", "model": "m", "api_key": "k"})))
            w = ws.receive_json()
            assert w["llm"] is False and "does not accept" in w["llm_error"]


def test_cloud_keys_never_come_from_the_environment(monkeypatch):
    from brain.llm.providers import make_engine
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "env-key")
    with pytest.raises(ValueError):
        make_engine("openai", model="m")
    with pytest.raises(ValueError):
        make_engine("anthropic", model="m")
    assert make_engine("groq", model="m", api_key="mine")._headers["Authorization"] == "Bearer mine"


def test_old_client_key_file_is_renamed(tmp_path):
    (tmp_path / "ue5_api_key").write_text("old-key", encoding="utf-8")
    sec = Secrets(str(tmp_path))
    assert sec.check_api_key("old-key")
    assert not (tmp_path / "ue5_api_key").exists() and (tmp_path / "client_api_key").exists()
