# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-083bb21817d4ea5781f8
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
"""4-Axis Benchmark Scorecard & Cross-LLM Chronicle Comparator."""
from __future__ import annotations

import json
import os
import statistics
from typing import Any

from brain.story.state import CAMPAIGNS_DIR, CampaignState, _safe_id


def _load_chronicle(campaign_id: str, base_dir: str | None = None) -> list[dict[str, Any]]:
    path = os.path.join(base_dir or CAMPAIGNS_DIR, _safe_id(campaign_id), "chronicle.jsonl")
    if not os.path.isfile(path):
        return []
    out: list[dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def _blueprint_features(bp: dict[str, Any]) -> set[str]:
    w = bp.get("world") or {}
    obj = bp.get("objective") or {}
    art = bp.get("surprise_artifact") or {}
    feats = {
        f"biome:{w.get('biome', '')}",
        f"shader:{w.get('shader', 'pbr_cinematic')}",
        f"light:{w.get('lighting', '')}",
        f"hazard:{w.get('hazard', '')}",
        f"obj:{obj.get('primary', '')}",
        f"art:{art.get('archetype', 'none')}",
    }
    for u in bp.get("roster") or []:
        feats.add(f"ctrl:{u.get('control', 'tactics')}")
    return feats


def _jaccard_entropy(chronicle: list[dict[str, Any]]) -> float:
    sets = [_blueprint_features(c.get("blueprint") or {}) for c in chronicle if c.get("blueprint")]
    if len(sets) < 2:
        return 0.0
    dists = []
    for i in range(1, len(sets)):
        a, b = sets[i - 1], sets[i]
        u = len(a | b)
        dists.append(1.0 - (len(a & b) / u) if u else 0.0)
    return round(sum(dists) / len(dists), 3)


def _trace_bot_metrics(match_log: str) -> dict[str, Any]:
    out = {"keys_p50_ms": None, "free_clear_mean": 0.0, "cache_hits": 0, "cache_asks": 0, "bot_hits": 0, "bot_shots": 0}
    if not match_log or not os.path.isfile(match_log):
        return out
    lat_ms: list[float] = []
    frees: list[float] = []
    with open(match_log, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            kind = rec.get("rec")
            if kind == "prompt":
                ev = rec.get("event")
                if ev == "keys_answer" and rec.get("first_s") is not None:
                    lat_ms.append(float(rec["first_s"]) * 1000.0)
                elif ev in ("cache_l1", "cache_l2"):
                    out["cache_asks"] += 1
                    if rec.get("played"):
                        out["cache_hits"] += 1
            elif kind == "move":
                for f in rec.get("fighters") or []:
                    ai = f.get("ai") or {}
                    if ai.get("control_mode") == "keys" and ai.get("free"):
                        frees.append(float(ai["free"][0]))
            elif kind == "end":
                for f in rec.get("fighters") or []:
                    if not f.get("human"):
                        out["bot_shots"] += int(f.get("shots") or 0)
                        out["bot_hits"] += int(f.get("hits") or 0)
    if lat_ms:
        out["keys_p50_ms"] = round(statistics.median(lat_ms), 1)
    if frees:
        out["free_clear_mean"] = round(sum(frees) / len(frees), 2)
    return out


def _telemetry_grounding(chronicle: list[dict[str, Any]]) -> float:
    """Fraction of chapters whose prebaked_comms contain atmospheric in-character lines grounded
    in active unit tags or world cues — penalising raw telemetry digest leaks."""
    if not chronicle:
        return 0.0
    hits = 0
    from brain.story.blocks import is_digest_leak
    for ch in chronicle:
        bp = ch.get("blueprint") or {}
        comms = bp.get("prebaked_comms") or {}
        texts = [str((v or {}).get("text", "")).strip() for v in comms.values() if isinstance(v, dict)]
        if not texts:
            continue
        # Penalise if ANY line leaks raw digest headers
        if any(is_digest_leak(t) for t in texts):
            continue
        blob = " ".join(t.lower() for t in texts)
        tokens = {str(u.get("tag", "")).lower() for u in (bp.get("roster") or []) if u.get("tag")}
        tokens |= {"chapter", "sector", "telemetry", "cover", "memory", "cache", "subject", "lattice"}
        if any(tok and tok in blob for tok in tokens):
            hits += 1
    return round(hits / len(chronicle), 3)


def score_campaign(campaign_id: str, base_dir: str | None = None) -> dict[str, Any]:
    root = base_dir or CAMPAIGNS_DIR
    st = CampaignState.load(campaign_id, base_dir=root)
    chronicle = _load_chronicle(campaign_id, base_dir=root)

    latencies: list[float] = []
    frees: list[float] = []
    bot_shots = 0
    bot_hits = 0
    cache_rates: list[float] = []
    cmd_wins = 0
    cmd_total = 0

    for ch in chronicle:
        m = ch.get("metrics") or {}
        bm = _trace_bot_metrics(str(ch.get("match_log") or ""))
        if bm["keys_p50_ms"] is not None:
            latencies.append(bm["keys_p50_ms"])
        if bm["free_clear_mean"] > 0.0:
            frees.append(bm["free_clear_mean"])
        bot_shots += bm["bot_shots"]
        bot_hits += bm["bot_hits"]
        c_asks = bm["cache_asks"] + int(m.get("cache_misses") or 0)
        c_hits = bm["cache_hits"] + int(m.get("cache_hits") or 0)
        cache_rates.append(round(c_hits / c_asks, 3) if c_asks > 0 else 0.0)
        controls = {str(u.get("control")) for u in ((ch.get("blueprint") or {}).get("roster") or [])}
        if "commander_squad" in controls:
            cmd_total += 1
            if m.get("outcome") != "win":
                cmd_wins += 1

    ch1_cache = cache_rates[0] if cache_rates else 0.0
    end_cache = cache_rates[-1] if cache_rates else 0.0
    wins_player = sum(1 for c in chronicle if (c.get("metrics") or {}).get("outcome") == "win")

    return {
        "campaign_id": st.campaign_id,
        "seed": st.seed,
        "capability_tier": st.capability_tier,
        "combat_profile": st.combat_profile_id,
        "architect_profile": st.architect_profile_id,
        "chapters_logged": len(chronicle),
        "ending_id": st.ending_id,
        "axes": {
            "motor_iq": {
                "bot_hit_rate": round(bot_hits / bot_shots, 3) if bot_shots > 0 else 0.0,
                "first_key_p50_ms": round(statistics.median(latencies), 1) if latencies else None,
                "wall_clearance_m": round(sum(frees) / len(frees), 2) if frees else 0.0,
            },
            "adaptive_memory": {
                "ch1_cache_rate": ch1_cache,
                "final_cache_rate": end_cache,
                "cache_growth": round(end_cache - ch1_cache, 3),
            },
            "strategic_iq": {
                "commander_encounters": cmd_total,
                "commander_win_rate": round(cmd_wins / cmd_total, 3) if cmd_total > 0 else 0.0,
                "player_win_rate": round(wins_player / len(chronicle), 3) if chronicle else 0.0,
            },
            "gamemaster_iq": {
                "structural_entropy": _jaccard_entropy(chronicle),
                "telemetry_grounding": _telemetry_grounding(chronicle),
                "final_mood": st.ai_mood,
            },
        },
        "soul": st.soul,
    }


def compare_campaigns(id_a: str, id_b: str, base_dir: str | None = None) -> dict[str, Any]:
    root = base_dir or CAMPAIGNS_DIR
    a = score_campaign(id_a, base_dir=root)
    b = score_campaign(id_b, base_dir=root)
    return {
        "seed_locked": a["seed"] == b["seed"],
        "a": a,
        "b": b,
        "deltas": {
            "bot_hit_rate": round(a["axes"]["motor_iq"]["bot_hit_rate"] - b["axes"]["motor_iq"]["bot_hit_rate"], 3),
            "cache_growth": round(a["axes"]["adaptive_memory"]["cache_growth"] - b["axes"]["adaptive_memory"]["cache_growth"], 3),
            "structural_entropy": round(a["axes"]["gamemaster_iq"]["structural_entropy"] - b["axes"]["gamemaster_iq"]["structural_entropy"], 3),
            "telemetry_grounding": round(a["axes"]["gamemaster_iq"]["telemetry_grounding"] - b["axes"]["gamemaster_iq"]["telemetry_grounding"], 3),
        },
    }


def list_campaigns(base_dir: str | None = None) -> list[dict[str, Any]]:
    root = base_dir or CAMPAIGNS_DIR
    if not os.path.isdir(root):
        return []
    items: list[dict[str, Any]] = []
    for name in sorted(os.listdir(root)):
        spath = os.path.join(root, name, "state.json")
        if not os.path.isfile(spath):
            continue
        try:
            st = CampaignState.load(name, base_dir=root)
            items.append({
                "campaign_id": st.campaign_id,
                "seed": st.seed,
                "chapter_index": st.chapter_index,
                "finished": st.finished,
                "ending_id": st.ending_id,
                "ai_mood": st.ai_mood,
                "combat_profile": st.combat_profile_id,
                "architect_profile": st.architect_profile_id,
                "created_at": st.created_at,
            })
        except Exception:  # noqa: BLE001
            continue
    items.sort(key=lambda r: float(r.get("created_at", 0.0)), reverse=True)
    return items
