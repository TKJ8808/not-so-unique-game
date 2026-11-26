# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-68f7937f6b9988439349
"""The Godot game's local AI endpoints (server/local_api.py)."""
import os
import sys

import pytest

import client.ai_profiles as aip
from server.config import load_settings


class FakeKeyring:
    def __init__(self):
        self.store = {}

    def get_password(self, service, name):
        return self.store.get((service, name))

    def set_password(self, service, name, value):
        self.store[(service, name)] = value


@pytest.fixture()
def local(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server.app as app_mod
    import server.local_api as local_mod
    fake = FakeKeyring()
    monkeypatch.setitem(sys.modules, "keyring", fake)
    monkeypatch.setattr(aip, "_migrated", True)
    monkeypatch.setattr(aip, "PROFILES_FILE", str(tmp_path / "profiles.json"))
    monkeypatch.setattr(aip, "_model_files", lambda: [])
    monkeypatch.setattr(aip, "LOCAL_SERVERS", [])
    s = load_settings(str(tmp_path / "data"), bootstrap_policy=None)
    with TestClient(app_mod.create_app(s)) as c:
        key = open(os.path.join(s.data_dir, "admin.key"), encoding="utf-8").read().strip()
        monkeypatch.setattr(local_mod, "is_direct_local", lambda client, headers: True)
        yield c, {"X-Local-Key": key}, fake


def test_local_api_needs_loopback_and_the_key(tmp_path):
    from fastapi.testclient import TestClient
    import server.app as app_mod
    s = load_settings(str(tmp_path), bootstrap_policy=None)
    with TestClient(app_mod.create_app(s)) as c:
        assert c.get("/local/ais").status_code == 404           # TestClient is not a direct loopback client


def test_wrong_key_is_refused(local):
    c, _h, _f = local
    assert c.get("/local/ais", headers={"X-Local-Key": "wrong"}).status_code == 401
    assert c.get("/local/ais").status_code == 401


def test_list_add_remove_and_keys_stay_secret(local):
    c, h, fake = local
    ais = c.get("/local/ais", headers=h).json()
    assert [a["id"] for a in ais["ais"]] == ["none"] and "openai" in ais["cloud_presets"]
    assert c.post("/local/ais/cloud", headers=h, json={"preset": "openai", "model": "m1"}).status_code == 400
    r = c.post("/local/ais/cloud", headers=h, json={"preset": "openai", "model": "m1", "api_key": "sk-secret-123456"})
    assert r.status_code == 200 and r.json()["profile"]["id"] == "cloud:openai:m1"
    assert fake.store[(aip.KEYRING_SERVICE, "openai")] == "sk-secret-123456"
    listed = c.get("/local/ais", headers=h)
    assert "sk-secret-123456" not in listed.text and "3456" in listed.text      # masked: "key ...3456"
    assert c.post("/local/ais/remove", headers=h, json={"id": "cloud:openai:m1"}).json()["ok"]
    assert [a["id"] for a in c.get("/local/ais", headers=h).json()["ais"]] == ["none"]


def test_custom_server_needs_a_url(local):
    c, h, _f = local
    r = c.post("/local/ais/cloud", headers=h, json={"preset": "custom", "model": "m", "base_url": "ftp://x"})
    assert r.status_code == 400


def test_playbook_test_needs_no_model(local):
    c, h, _f = local
    r = c.post("/local/ais/test", headers=h, json={"id": "none"}).json()
    assert r["ok"] is True


def _fighter_client(local, monkeypatch, reply_chat, reply_keys):
    from brain.llm.engine import StubEngine
    c, h, _f = local

    class Eng(StubEngine):
        def chat(self, system, user, schema=None):
            return reply_chat

    prof = aip.AIProfile("cloud:openai:m", "OpenAI · m", "cloud", preset="openai", model="m")
    monkeypatch.setattr(aip, "discover", lambda timeout=0.6: [aip.NONE_PROFILE, prof])
    monkeypatch.setattr(aip, "engine_for", lambda p, timeout_s=60.0: Eng(reply=reply_keys))
    return c, h["X-Local-Key"]


def test_fighter_socket_tactics_and_streamed_keys(local, monkeypatch):
    import server.local_fighters as lf
    monkeypatch.setattr(lf, "is_direct_local", lambda client, headers: True)
    c, key = _fighter_client(local, monkeypatch, '{"tactic": "flank", "reason": "angle", "say": "Hi"}', "R R S\n")
    with c.websocket_connect("/local/fighter") as ws:
        ws.send_json({"type": "hello", "key": key, "fighters": [{"id": "1", "profile": "cloud:openai:m", "control": "keys"},
                                                                 {"id": "2", "profile": "none"}]})
        ready = ws.receive_json()
        assert ready["type"] == "ready" and [f["ok"] for f in ready["fighters"]] == [True, True]
        ws.send_json({"type": "think", "id": "1", "report": "Time left 2:00."})
        t = ws.receive_json()
        assert t["type"] == "tactic" and t["tactic"] == "FLANK" and t["say"] == "Hi"
        ws.send_json({"type": "keys", "id": "1", "situation": "you hp 100"})
        got = []
        while True:
            m = ws.receive_json()
            if m["type"] == "keys_done":
                break
            got.append(m["key"])
        assert got == ["R", "R", "S"] and m["n"] == 3 and m["first_s"] is not None
        ws.send_json({"type": "brief", "id": "1"})
        assert ws.receive_json()["type"] == "briefed"
    # every request and answer is in the match's call log (data/logs/ai_calls)
    import glob
    import json as _json
    s = c.app.state.hub.settings
    files = glob.glob(os.path.join(s.log_dir, "ai_calls", "*.jsonl"))
    assert len(files) == 1
    recs = [_json.loads(x) for x in open(files[0], encoding="utf-8")]
    kinds = [(r["rec"], r.get("kind")) for r in recs]
    assert ("fighter", None) in kinds and ("call", "think") in kinds and ("call", "keys") in kinds
    keys_call = next(r for r in recs if r.get("kind") == "keys")
    assert keys_call["request"] == "you hp 100" and keys_call["parsed"] == ["R", "R", "S"]
    assert any(r["rec"] == "prefix" and r["name"] == "keys_system_and_examples" for r in recs)


def test_fighter_socket_needs_the_key(local, monkeypatch):
    import server.local_fighters as lf
    monkeypatch.setattr(lf, "is_direct_local", lambda client, headers: True)
    c, _key = _fighter_client(local, monkeypatch, "{}", "S\n")
    with c.websocket_connect("/local/fighter") as ws:
        ws.send_json({"type": "hello", "key": "wrong", "fighters": []})
        assert ws.receive_json()["type"] == "error"


def test_fighter_error_knn_fallback_and_coach(tmp_path, monkeypatch):
    from client.ai_profiles import AIProfile
    from server import answer_base, local_api, local_fighters as lf
    monkeypatch.setattr(answer_base, "DIR", str(tmp_path))
    monkeypatch.setattr(answer_base, "_bases", {})
    base = answer_base.get("cloud:errfb.test")
    feats = answer_base.clean_feats({"hp": 80, "ammo": 60, "free_ahead": 15, "enemy": "visible", "rel": 12.0, "dist": 20.0})
    for _ in range(4):
        base.learn(feats, base.predict(feats), ["R", "S", "S"])

    class _FailEngine:
        def stream(self, *a, **kw):
            raise RuntimeError("429 key quota exhausted")

        def chat(self, *a, **kw):
            return '{"lesson": "Dodge right after firing."}'

    prof = AIProfile(id="cloud:errfb.test", label="T", kind="cloud", preset="gemini", model="m")
    fighter = lf._Fighter("1", prof, "keys", _FailEngine(), base=base)
    sent, done = [], []
    lf._work(fighter, "keys", {
        "id": "1", "situation": "you hp 80", "feats": feats, "hint_keys": ["R"],
    }, sent.append, lambda _f, m: done.append(m))
    assert any(m["type"] == "key" for m in sent)
    assert done and done[-1]["type"] == "keys_done" and done[-1]["cache_fallback"] is True
    assert "429" in done[-1]["error"] or "quota" in done[-1]["error"] or done[-1]["error"] != ""
    assert base._pending_fb is not None

    coached = []
    lf._coach_fighter(fighter, {"t": 22, "tactic": "FLANK", "dealt5": 20, "taken5": 80, "cause": "Bot"}, coached.append)
    assert coached == [{"type": "lesson", "id": "1", "lesson": "Dodge right after firing."}]

    hw = local_api.hardware()
    assert "system" in hw and "profile" in hw and hw["profile"]["max_local_fighters"] >= 1
