# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6a4b525146d51b084bf9
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
import os

from server import answer_base
from server.config import load_settings


def test_campaign_faiss_isolated_from_default_cache(tmp_path, monkeypatch):
    default_dir = tmp_path / "default_cache"
    camp_dir = tmp_path / "campaigns"
    monkeypatch.setattr(answer_base, "DIR", str(default_dir))
    monkeypatch.setattr(answer_base, "CAMPAIGNS_DIR", str(camp_dir))
    monkeypatch.setattr(answer_base, "_bases", {})

    base = answer_base.get("gguf:qwen2.5-0.5b", namespace="cmp_alpha")
    feats = answer_base.clean_feats({"hp": 80, "ammo": 25, "free_ahead": 10, "enemy": "visible", "rel": 2.0, "dist": 18.0})
    for _ in range(6):
        base.learn(feats, base.predict(feats), ["R", "S", "S"])
    base.save()

    expected = camp_dir / "cmp_alpha" / "faiss" / (answer_base.tag_of("gguf:qwen2.5-0.5b") + ".json")
    assert expected.is_file()
    assert not default_dir.exists()

    # Cache Scrambler suppresses L1/L2 hits cleanly
    assert base.best_with_sig(feats)[1] is not None
    n = answer_base.scramble_namespace("cmp_alpha", 10.0)
    assert n == 1
    assert base.l1_head(feats)[1] is None
    assert base.best_with_sig(feats)[1] is None

    # Expires cleanly
    base.scramble_until = 0.0
    assert base.best_with_sig(feats)[1] is not None


def test_artifact_hook_endpoint_scrambles_and_spoofs(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    import server.app as app_mod
    import server.local_api as local_mod

    monkeypatch.setattr(answer_base, "CAMPAIGNS_DIR", str(tmp_path / "campaigns"))
    monkeypatch.setattr(answer_base, "_bases", {})
    base = answer_base.get("gguf:qwen2.5-0.5b", namespace="cmp_hook")
    feats = {"hp": 90, "ammo": 20, "free_ahead": 12, "enemy": "visible", "rel": 0.0, "dist": 12.0}
    base.learn(feats, None, ["U", "S"])
    base.learn(feats, None, ["U", "S"])

    s = load_settings(str(tmp_path / "data"), bootstrap_policy=None)
    with TestClient(app_mod.create_app(s)) as client:
        key = open(os.path.join(s.data_dir, "admin.key"), encoding="utf-8").read().strip()
        monkeypatch.setattr(local_mod, "is_direct_local", lambda *_a: True)
        r = client.post(
            "/story/artifact_hook",
            json={"campaign_id": "cmp_hook", "hook": "cache_scrambler", "duration_s": 10.0},
            headers={"X-Local-Key": key},
        )
        assert r.status_code == 200
        assert r.json()["affected"] == 1
        assert base.is_scrambled()
