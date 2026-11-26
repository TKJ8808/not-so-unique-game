# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-981602d886bf661eb597
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
import json
import os

from brain.story.benchmark import compare_campaigns, list_campaigns, score_campaign
from brain.story.blocks import GOLDEN_BLUEPRINTS
from brain.story.state import CampaignState
from server.config import load_settings


def _seed_campaign(tmp_path, cid: str, seed: int, arch_model: str, hit_ratio: float, cache_hits: int) -> None:
    st = CampaignState.create_new(
        campaign_id=cid,
        seed=seed,
        combat_profile_id=arch_model,
        architect_profile_id=arch_model,
        base_dir=str(tmp_path),
    )
    st.ending_id = "bitter_truce"
    st.finished = True
    st.save(base_dir=str(tmp_path))

    for ch in (1, 2):
        log_file = tmp_path / f"{cid}_ch{ch}.jsonl"
        shots = 20
        hits = int(round(shots * hit_ratio))
        rows = [
            {"rec": "prompt", "event": "keys_answer", "first_s": 0.25 if ch == 1 else 0.18},
            {"rec": "prompt", "event": "cache_l1", "played": True},
            {"rec": "move", "fighters": [{"id": 10, "ai": {"control_mode": "keys", "free": [12, 8, 9, 10]}}]},
            {"rec": "end", "outcome": "win" if ch == 2 else "loss", "fighters": [{"human": False, "shots": shots, "hits": hits}]},
        ]
        with open(log_file, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r) + "\n")

        bp = dict(GOLDEN_BLUEPRINTS[1 if ch == 1 else 2])
        bp["roster"] = [{"tag": "hunter_kain", "control": "commander_squad"}]
        st.append_chronicle({
            "chapter_index": ch,
            "metrics": {"outcome": "win" if ch == 2 else "loss", "cache_hits": cache_hits * ch, "cache_misses": 10},
            "blueprint": bp,
            "match_log": str(log_file),
        }, base_dir=str(tmp_path))


def test_four_axis_benchmark_and_cross_llm_compare(tmp_path, monkeypatch):
    _seed_campaign(tmp_path, "run_05b", seed=42, arch_model="gguf:qwen2.5-0.5b", hit_ratio=0.25, cache_hits=2)
    _seed_campaign(tmp_path, "run_15b", seed=42, arch_model="gguf:qwen2.5-1.5b", hit_ratio=0.50, cache_hits=4)

    s_a = score_campaign("run_05b", base_dir=str(tmp_path))
    assert s_a["axes"]["motor_iq"]["bot_hit_rate"] == 0.25
    assert s_a["axes"]["motor_iq"]["wall_clearance_m"] == 12.0
    assert s_a["axes"]["adaptive_memory"]["cache_growth"] > 0.0
    assert s_a["axes"]["strategic_iq"]["commander_encounters"] == 2
    assert s_a["axes"]["gamemaster_iq"]["structural_entropy"] > 0.0

    cmp = compare_campaigns("run_15b", "run_05b", base_dir=str(tmp_path))
    assert cmp["seed_locked"] is True
    assert cmp["deltas"]["bot_hit_rate"] == 0.25
    assert len(list_campaigns(base_dir=str(tmp_path))) == 2


def test_benchmark_http_routes(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import brain.story.benchmark as bm_mod
    import server.app as app_mod
    import server.local_api as local_mod

    camp_root = tmp_path / "campaigns"
    _seed_campaign(camp_root, "cmp_http_a", seed=99, arch_model="stub_a", hit_ratio=0.4, cache_hits=2)
    _seed_campaign(camp_root, "cmp_http_b", seed=99, arch_model="stub_b", hit_ratio=0.2, cache_hits=1)
    monkeypatch.setattr(bm_mod, "CAMPAIGNS_DIR", str(camp_root))

    s = load_settings(str(tmp_path / "data"), bootstrap_policy=None)
    with TestClient(app_mod.create_app(s)) as client:
        key = open(os.path.join(s.data_dir, "admin.key"), encoding="utf-8").read().strip()
        monkeypatch.setattr(local_mod, "is_direct_local", lambda *_a: True)
        hdr = {"X-Local-Key": key}

        rc = client.get("/story/campaigns", headers=hdr)
        assert rc.status_code == 200 and len(rc.json()["campaigns"]) == 2
        rb = client.get("/story/benchmark/cmp_http_a", headers=hdr)
        assert rb.status_code == 200 and rb.json()["seed"] == 99
        rcmp = client.get("/story/compare?a=cmp_http_a&b=cmp_http_b", headers=hdr)
        assert rcmp.status_code == 200 and rcmp.json()["seed_locked"] is True
