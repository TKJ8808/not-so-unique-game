# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-871e626c63b19c2acacb
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
import json

from brain.llm.engine import StubEngine
from brain.story.architect import generate_next_chapter
from brain.story.blocks import GOLDEN_BLUEPRINTS
from brain.story.state import (
    CampaignState,
    apply_chapter_outcome,
    compute_soul_deltas,
    summarize_match_jsonl,
)


def _write_sample_match_jsonl(path) -> str:
    rows = [
        {"rec": "meta", "fighters": [{"id": 0, "name": "Subject Zero", "human": True}, {"id": 10, "name": "hunter_kain", "human": False}]},
        {"rec": "move", "t": 0.2, "fighters": [{"id": 0, "name": "Subject Zero", "speed": 8.5, "crouching": False, "pos": [2.0, 0.0, 2.0], "ctrl": {"fire": True}}]},
        {"rec": "move", "t": 0.4, "fighters": [{"id": 0, "name": "Subject Zero", "speed": 8.2, "crouching": False, "pos": [12.0, 0.0, 2.0], "ctrl": {"fire": True}}]},
        {"rec": "move", "t": 0.6, "fighters": [{"id": 0, "name": "Subject Zero", "speed": 3.0, "crouching": True, "pos": [22.0, 0.0, 12.0], "ctrl": {"fire": False}}]},
        {"rec": "combat", "t": 1.0, "event": "hit", "shooter": "Subject Zero", "target": "hunter_kain", "amount": 20.0, "dist": 14.0},
        {"rec": "combat", "t": 1.4, "event": "yield", "tag": "vessel_09", "target": "vessel_09"},
        {"rec": "combat", "t": 1.8, "event": "wall_broken", "kind": "glass"},
        {"rec": "pickup", "t": 2.0, "fighter": "Subject Zero", "kind": "artifact:art_cache_scrambler"},
        {"rec": "end", "t": 32.0, "outcome": "win", "winner": "Subject Zero", "fighters": [{"name": "Subject Zero", "human": True, "shots": 10, "hits": 5, "kills": 2, "deaths": 0}]},
    ]
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    return str(path)


def test_telemetry_digest_and_soul_clamping(tmp_path):
    log_path = _write_sample_match_jsonl(tmp_path / "match.jsonl")
    st = CampaignState.create_new(campaign_id="test_camp", base_dir=str(tmp_path))
    st.nemesis_tags = ["hunter_kain"]
    metrics = summarize_match_jsonl(log_path, nemesis_tags={"hunter_kain"})
    assert metrics["outcome"] == "win"
    assert metrics["walls_broken"] == 1
    assert metrics["spared_tags"] == ["vessel_09"]
    assert metrics["nemesis_dmg_share"] == 1.0

    deltas = compute_soul_deltas(metrics, [{"mercy": 0.9, "anger": -0.9}])
    for axis, val in deltas.items():
        assert -0.25 <= val <= 0.25, f"{axis} escaped bounds: {val}"

    _, digest = apply_chapter_outcome(st, GOLDEN_BLUEPRINTS[1], metrics, [{"mercy": 0.2}])
    assert len(digest.split()) < 250
    assert "CH1" in digest
    assert "vessel_09" in st.allied_tags


def test_two_pass_architect_builds_chapter2_with_stub_engine(tmp_path):
    st = CampaignState.create_new(campaign_id="test_arch", base_dir=str(tmp_path))
    st.chapter_index = 2
    st.last_blueprint = GOLDEN_BLUEPRINTS[1]
    st.last_digest = "CH1 outcome=win mood=curious\nCOMBAT habit=tactical acc=0.50"
    reply = json.dumps({
        "arc_status": "ESCALATE",
        "world": {"biome": "open_hills", "seed": 2233, "cover_density": "dense", "lighting": "crimson_storm", "hazard": "none"},
        "objective": {"primary": "eliminate_all", "optional": "find_artifact"},
        "artifact_archetype": "bandit_spoofer",
        "rule_ids": ["r_anticamp", "r_relic"],
    })
    stub = StubEngine(reply=reply)
    bs, trace = generate_next_chapter(st, engine=stub, parley_line="Bring stronger hunters")
    assert bs.chapter_index == 2
    assert bs.world.biome == "open_hills"
    assert trace["pass1_ok"] is True


def test_story_routes_roundtrip(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import brain.story.state as st_mod
    import server.app as app_mod
    import server.local_api as local_mod
    import server.story_routes as sr_mod
    from server.config import load_settings

    monkeypatch.setattr(st_mod, "CAMPAIGNS_DIR", str(tmp_path / "campaigns"))
    monkeypatch.setattr(sr_mod, "CAMPAIGNS_DIR", str(tmp_path / "campaigns"))
    log_path = _write_sample_match_jsonl(tmp_path / "m1.jsonl")
    s = load_settings(str(tmp_path / "data"), bootstrap_policy=None)
    with TestClient(app_mod.create_app(s)) as client:
        key = open(f"{s.data_dir}/admin.key", encoding="utf-8").read().strip()
        monkeypatch.setattr(local_mod, "is_direct_local", lambda *_a: True)
        hdr = {"X-Local-Key": key}

        r1 = client.post("/story/new", json={"seed": 777, "capability_tier": "OFFLINE_FALLBACK"}, headers=hdr)
        assert r1.status_code == 200
        d1 = r1.json()
        cid = d1["campaign_id"]
        assert d1["blueprint"]["chapter_index"] == 1

        r2 = client.post("/story/next_chapter", json={
            "campaign_id": cid, "outcome": "win", "match_log": log_path, "parley_line": "Faster fights"
        }, headers=hdr)
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["chapter_index"] == 2
        assert "CH1" in d2["digest"]
        assert d2["soul"]["mercy"] > 0.0
