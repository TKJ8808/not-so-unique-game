# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b06d17da5d591b2fb01e
"""The hybrid fighters' answer base (server/answer_base.py, client/answer_cache.HybridCache)."""
from client.answer_cache import HybridCache
from server import answer_base

FEATS = {"hp": 80, "ammo": 60, "free_ahead": 15, "enemy": "visible", "rel": 12.0, "dist": 20.0,
         "aiming": False, "incoming": False, "health_pick": False}


def test_clean_feats_rejects_malformed_input():
    assert answer_base.clean_feats(FEATS)["enemy"] == "visible"
    assert answer_base.clean_feats(None) is None
    assert answer_base.clean_feats(dict(FEATS, enemy="everywhere")) is None
    assert answer_base.clean_feats(dict(FEATS, hp="lots")) is None
    assert answer_base.clean_feats(dict(FEATS, rel="x"))["rel"] is None


def test_base_learns_and_serves_only_trusted_first_actions(tmp_path, monkeypatch):
    monkeypatch.setattr(answer_base, "DIR", str(tmp_path))
    monkeypatch.setattr(answer_base, "_bases", {})
    b = answer_base.get("gguf:test.gguf")
    assert b.head(answer_base.clean_feats(FEATS)) is None          # empty base: nothing to serve
    f = answer_base.clean_feats(FEATS)
    for _ in range(6):                                             # the model keeps aiming and shooting here
        b.learn(f, b.predict(f), ["R", "S", "S"])
    assert b.predict(f) == "AIM S"
    assert b.head(f) == "AIM S"                                    # its shadow checks agreed
    for _ in range(12):                                            # now the model does something else
        b.learn(f, b.predict(f), ["D", "D"])
    assert b.cache.type_rate(b.cache.key(f)["sig"]) < 0.5 or b.head(f) == "D"
    b.save()
    again = HybridCache.load(b.path)
    assert len(again.items) == len(b.cache.items) and again.by_sig == b.cache.by_sig


def test_async_learn_warms_l1_and_flushes_on_save(tmp_path, monkeypatch):
    monkeypatch.setattr(answer_base, "DIR", str(tmp_path))
    monkeypatch.setattr(answer_base, "_bases", {})
    b = answer_base.get("gguf:async.gguf")
    f = answer_base.clean_feats(FEATS)
    synced = []
    for _ in range(4):
        b.learn_async(f, b.predict(f), ["R", "S", "S"], on_sync=lambda s, h: synced.append((s, h)))
    b.save()
    sig, head = b.l1_head(f)
    assert sig == "h2|a2|visible|r1|d1"
    assert head == "AIM S"
    assert synced and synced[-1] == (sig, "AIM S")
    assert len(HybridCache.load(b.path).items) == 4


def test_chunk_serving_and_relaxed_fallback_without_self_loop(tmp_path, monkeypatch):
    monkeypatch.setattr(answer_base, "DIR", str(tmp_path))
    monkeypatch.setattr(answer_base, "_bases", {})
    b = answer_base.get("cloud:fb.test")
    f = answer_base.clean_feats(FEATS)
    for _ in range(5):
        b.learn(f, b.predict(f), ["R", "S", "S", "W"])
    sig, best = b.best_with_sig(f, fallback=False)
    assert sig == "h2|a2|visible|r1|d1"
    assert best and best.startswith("AIM S") and "W" in best        # high-confidence multi-action chunk
    assert b.head(f) == "AIM S"                                    # single-head API stays backward-compatible

    far = answer_base.clean_feats({**FEATS, "hp": 35, "dist": 28.0})
    assert b.best_with_sig(far, fallback=False)[1] is None         # strict L2 rejects unseen distant state
    _, fb_head = b.best_with_sig(far, fallback=True)
    assert fb_head and "AIM" in fb_head                            # relaxed KNN fallback rescues out-of-keys state
    before = len(b.cache.items)
    b.record_fallback(far, fb_head)
    assert len(b.cache.items) == before                            # fallback never writes synthetic samples into FAISS
    b.learn(far, None, ["L", "L"])                                 # real answer arrives later & shadows pending fallback
    assert len(b.cache.items) == before + 1
    assert b._pending_fb is None and b.cache.stats["shadow_checked"] >= 1
