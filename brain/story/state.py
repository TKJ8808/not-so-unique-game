# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-d4035bebab05a56c8eed
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
"""Campaign state persistence, 5 Hz JSONL telemetry -> Soul Matrix math, Digest compressor & Ending Resolver."""
from __future__ import annotations

import json
import math
import os
import re
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from brain.story.blocks import AI_MOODS, SOUL_AXES

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CAMPAIGNS_DIR = os.path.join(ROOT, "data", "campaigns")


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _safe_id(cid: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", cid)[:80] or "campaign"


@dataclass
class ScheduledEvent:
    event_id: str
    trigger_condition: str
    earliest_chapter: int
    priority: int = 1
    fired: bool = False


@dataclass
class CampaignState:
    campaign_id: str
    seed: int = 10472
    chapter_index: int = 1
    max_chapters: int = 9
    capability_tier: str = "FULL_ARCHITECT"
    death_policy: str = "RETRY_WITH_MEMORY"
    combat_profile_id: str = "none"
    architect_profile_id: str = "none"
    ai_mood: str = "curious"
    commander_losses: int = 0
    hybrid_losses: int = 0
    deaths: int = 0
    soul: dict[str, float] = field(default_factory=lambda: {a: 0.0 for a in SOUL_AXES})
    dead_tags: list[str] = field(default_factory=list)
    alive_tags: list[str] = field(default_factory=list)
    allied_tags: list[str] = field(default_factory=list)
    nemesis_tags: list[str] = field(default_factory=list)
    artifacts_owned: list[str] = field(default_factory=list)
    scheduled_events: list[dict[str, Any]] = field(default_factory=list)
    last_blueprint: dict[str, Any] | None = None
    last_digest: str = ""
    adaptation_reasons: list[str] = field(default_factory=list)
    ending_id: str | None = None
    finished: bool = False
    created_at: float = field(default_factory=time.time)

    def save(self, base_dir: str | None = None) -> str:
        cdir = os.path.join(base_dir or CAMPAIGNS_DIR, _safe_id(self.campaign_id))
        os.makedirs(cdir, exist_ok=True)
        path = os.path.join(cdir, "state.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(asdict(self), fh, indent=2)
        os.replace(tmp, path)
        return path

    @classmethod
    def load(cls, campaign_id: str, base_dir: str | None = None) -> "CampaignState":
        path = os.path.join(base_dir or CAMPAIGNS_DIR, _safe_id(campaign_id), "state.json")
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return cls(**data)

    @classmethod
    def create_new(
        cls,
        *,
        seed: int = 10472,
        capability_tier: str = "FULL_ARCHITECT",
        death_policy: str = "RETRY_WITH_MEMORY",
        combat_profile_id: str = "none",
        architect_profile_id: str = "none",
        campaign_id: str | None = None,
        base_dir: str | None = None,
    ) -> "CampaignState":
        cid = _safe_id(campaign_id or f"cmp_{int(time.time())}_{uuid.uuid4().hex[:6]}")
        st = cls(
            campaign_id=cid,
            seed=max(1, int(seed)),
            capability_tier=capability_tier,
            death_policy=death_policy if death_policy in ("RETRY_WITH_MEMORY", "FAIL_FORWARD") else "RETRY_WITH_MEMORY",
            combat_profile_id=combat_profile_id or "none",
            architect_profile_id=architect_profile_id or "none",
        )
        st.save(base_dir=base_dir)
        return st

    def append_chronicle(self, record: dict[str, Any], base_dir: str | None = None) -> str:
        cdir = os.path.join(base_dir or CAMPAIGNS_DIR, _safe_id(self.campaign_id))
        os.makedirs(cdir, exist_ok=True)
        path = os.path.join(cdir, "chronicle.jsonl")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
        return path


# ------------------------------------------------------------------ Telemetry -> Soul Matrix
def summarize_match_jsonl(jsonl_path: str, nemesis_tags: set[str] | None = None) -> dict[str, Any]:
    """Parse an arena.gd 5 Hz JSONL match log into exact combat & behavioral metrics."""
    metrics: dict[str, Any] = {
        "duration_s": 0.0,
        "outcome": "unknown",
        "winner": "",
        "move_frames": 0,
        "sprint_frames": 0,
        "crouch_frames": 0,
        "fire_frames": 0,
        "grid_cells": 0,
        "mean_speed": 0.0,
        "mean_engage_dist": 0.0,
        "shots": 0,
        "hits": 0,
        "accuracy": 0.0,
        "kills": 0,
        "deaths": 0,
        "walls_broken": 0,
        "yielded_tags": [],
        "executed_tags": [],
        "spared_tags": [],
        "artifacts_picked": [],
        "nemesis_dmg_share": 0.0,
        "cache_hits": 0,
        "cache_misses": 0,
    }
    if not jsonl_path or not os.path.isfile(jsonl_path):
        return metrics

    nem = set(nemesis_tags or ())
    cells: set[tuple[int, int]] = set()
    speeds: list[float] = []
    engage_dists: list[float] = []
    total_dmg = 0.0
    nem_dmg = 0.0
    yielded: set[str] = set()
    killed_names: set[str] = set()
    artifacts: list[str] = []
    human_name = "Subject Zero"
    logged_acc: float | None = None

    with open(jsonl_path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            kind = rec.get("rec")
            if kind == "meta":
                for f in rec.get("fighters") or []:
                    if f.get("human"):
                        human_name = str(f.get("name", human_name))
                        break
            elif kind == "move":
                for f in rec.get("fighters") or []:
                    if f.get("id") == 0 or f.get("name") == human_name:
                        metrics["move_frames"] += 1
                        sp = float(f.get("speed") or 0.0)
                        speeds.append(sp)
                        if sp > 7.0:
                            metrics["sprint_frames"] += 1
                        if f.get("crouching"):
                            metrics["crouch_frames"] += 1
                        if (f.get("ctrl") or {}).get("fire"):
                            metrics["fire_frames"] += 1
                        pos = f.get("pos") or [0.0, 0.0, 0.0]
                        cells.add((int(math.floor(float(pos[0]) / 8.0)), int(math.floor(float(pos[2]) / 8.0))))
                        break
            elif kind == "combat":
                ev = rec.get("event")
                if ev == "wall_broken":
                    metrics["walls_broken"] += 1
                elif ev == "yield" and rec.get("tag"):
                    yielded.add(str(rec["tag"]))
                elif ev in ("hit", "kill"):
                    if rec.get("dist") is not None:
                        engage_dists.append(float(rec["dist"]))
                    if rec.get("shooter") == human_name:
                        amt = float(rec.get("amount") or 0.0)
                        total_dmg += amt
                        tgt = str(rec.get("target") or "")
                        if any(t in tgt for t in nem):
                            nem_dmg += amt
                        if ev == "kill":
                            killed_names.add(tgt)
            elif kind == "pickup":
                k = str(rec.get("kind") or "")
                if k.startswith("artifact:"):
                    artifacts.append(k.split(":", 1)[1])
            elif kind == "prompt":
                ev = rec.get("event")
                if ev in ("cache_l1", "cache_l2") and rec.get("played"):
                    metrics["cache_hits"] += 1
                elif ev == "keys_prompt":
                    metrics["cache_misses"] += 1
            elif kind == "end":
                metrics["duration_s"] = round(float(rec.get("t") or 0.0), 1)
                metrics["outcome"] = str(rec.get("outcome") or "unknown")
                metrics["winner"] = str(rec.get("winner") or "")
                for f in rec.get("fighters") or []:
                    if f.get("human") or f.get("name") == human_name:
                        metrics["shots"] = int(f.get("shots") or 0)
                        metrics["hits"] = int(f.get("hits") or 0)
                        metrics["kills"] = int(f.get("kills") or 0)
                        metrics["deaths"] = int(f.get("deaths") or 0)
                        if f.get("accuracy") is not None:
                            logged_acc = float(f["accuracy"])
                        break

    metrics["grid_cells"] = len(cells)
    metrics["mean_speed"] = round(sum(speeds) / len(speeds), 2) if speeds else 0.0
    metrics["mean_engage_dist"] = round(sum(engage_dists) / len(engage_dists), 1) if engage_dists else 0.0
    if metrics["shots"] > 0:
        metrics["accuracy"] = round(metrics["hits"] / metrics["shots"], 3)
    elif logged_acc is not None:
        metrics["accuracy"] = round(_clamp(logged_acc, 0.0, 1.0), 3)
    else:
        metrics["accuracy"] = 0.0
    metrics["yielded_tags"] = sorted(yielded)
    metrics["executed_tags"] = sorted(t for t in yielded if t in killed_names)
    metrics["spared_tags"] = sorted(t for t in yielded if t not in killed_names)
    metrics["artifacts_picked"] = artifacts
    metrics["nemesis_dmg_share"] = round(nem_dmg / total_dmg, 3) if total_dmg > 0.0 else 0.0
    return metrics


def compute_soul_deltas(
    metrics: dict[str, Any],
    dilemma_deltas: list[dict[str, float]] | None = None,
) -> dict[str, float]:
    """Deterministically map chapter telemetry + explicit dilemma choices to clamped [-0.25, +0.25] deltas."""
    d = {a: 0.0 for a in SOUL_AXES}

    spared_n = len(metrics.get("spared_tags") or [])
    exec_n = len(metrics.get("executed_tags") or [])
    walls = int(metrics.get("walls_broken") or 0)
    frames = max(1, int(metrics.get("move_frames") or 1))
    sprint_ratio = int(metrics.get("sprint_frames") or 0) / frames
    crouch_ratio = int(metrics.get("crouch_frames") or 0) / frames
    acc = float(metrics.get("accuracy") or 0.0)
    dist = float(metrics.get("mean_engage_dist") or 25.0)
    nem_share = float(metrics.get("nemesis_dmg_share") or 0.0)
    cells = int(metrics.get("grid_cells") or 0)
    arts = len(metrics.get("artifacts_picked") or [])

    d["mercy"] += 0.12 * spared_n - 0.12 * exec_n - 0.01 * min(6, walls)
    d["revenge"] += 0.22 * nem_share + (0.06 if exec_n > 0 else 0.0)
    d["anger"] += (0.12 if 0.1 < dist < 16.0 else 0.0) + (0.10 * sprint_ratio) + (0.08 if 0.0 < acc < 0.22 and metrics.get("shots", 0) > 15 else 0.0)
    d["composure"] += (0.14 if acc >= 0.35 else (0.06 if acc >= 0.25 else 0.0)) + (0.12 * crouch_ratio) - (0.08 * sprint_ratio)
    d["defiance"] += 0.08 * arts + 0.08 * spared_n + 0.015 * min(4, walls)
    d["curiosity"] += min(0.16, 0.018 * cells) + 0.08 * min(2, arts) + 0.01 * min(4, walls)

    for choice in dilemma_deltas or []:
        for axis, val in (choice or {}).items():
            if axis in d:
                d[axis] += float(val)

    return {axis: round(_clamp(val, -0.25, 0.25), 3) for axis, val in d.items()}


def apply_chapter_outcome(
    state: CampaignState,
    blueprint: dict[str, Any],
    metrics: dict[str, Any],
    dilemma_deltas: list[dict[str, float]] | None = None,
) -> tuple[dict[str, float], str]:
    """Update CampaignState from finished chapter telemetry; returns (deltas, <250-tok digest)."""
    deltas = compute_soul_deltas(metrics, dilemma_deltas)
    for axis, dv in deltas.items():
        state.soul[axis] = round(_clamp(state.soul.get(axis, 0.0) + dv, -1.0, 1.0), 3)

    for a in metrics.get("artifacts_picked") or []:
        if a not in state.artifacts_owned:
            state.artifacts_owned.append(a)
    for tag in metrics.get("executed_tags") or []:
        if tag not in state.dead_tags:
            state.dead_tags.append(tag)
        if tag in state.allied_tags:
            state.allied_tags.remove(tag)
    for tag in metrics.get("spared_tags") or []:
        if tag not in state.allied_tags:
            state.allied_tags.append(tag)
        if tag not in state.alive_tags:
            state.alive_tags.append(tag)

    # Track Nemesis / Commander / Hybrid outcomes -> Elder Mind cognitive mood
    won = metrics.get("outcome") == "win"
    controls = {str(u.get("control")) for u in (blueprint.get("roster") or [])}
    if not won:
        state.deaths += 1
    else:
        if "commander_squad" in controls:
            state.commander_losses += 1
        if "hybrid" in controls:
            state.hybrid_losses += 1

    # Promote surviving enemy boss to Nemesis on FAIL_FORWARD loss, or keep killed enemy tags out of canon
    for u in blueprint.get("roster") or []:
        tag = str(u.get("tag", ""))
        if not tag:
            continue
        if won and str(u.get("faction", "enemy")) == "enemy" and tag not in (metrics.get("spared_tags") or []):
            if str(u.get("role")) == "hunter_boss" and tag not in state.dead_tags:
                state.dead_tags.append(tag)
        elif not won and str(u.get("faction", "enemy")) == "enemy" and tag not in state.nemesis_tags:
            state.nemesis_tags.append(tag)

    # Update delayed consequence queue
    if metrics.get("spared_tags"):
        for t in metrics["spared_tags"]:
            state.scheduled_events.append(
                asdict(
                    ScheduledEvent(
                        event_id=f"return_ally_{t}",
                        trigger_condition=f"UNIT_ALIVE({t})",
                        earliest_chapter=state.chapter_index + 2,
                        priority=2,
                    )
                )
            )

    # Cognitive mood update
    if len(state.allied_tags) >= 2 and state.soul["defiance"] >= 0.35:
        state.ai_mood = "fractured"
    elif state.commander_losses >= 2 or state.hybrid_losses >= 1:
        state.ai_mood = "threatened"
    elif len(state.artifacts_owned) >= 2 or state.soul["anger"] >= 0.4:
        state.ai_mood = "vengeful"
    elif state.soul["mercy"] >= 0.35 and state.soul["composure"] >= 0.25:
        state.ai_mood = "respectful"
    else:
        state.ai_mood = "curious"
    if state.ai_mood not in AI_MOODS:
        state.ai_mood = "curious"

    digest = build_telemetry_digest(state, blueprint, metrics, deltas)
    state.last_digest = digest
    state.last_blueprint = blueprint
    state.adaptation_reasons = build_adaptation_reasons(state, blueprint, metrics)
    return deltas, digest


def _human_label(slug: str) -> str:
    return (slug or "").replace("_", " ").strip().title()


def build_adaptation_reasons(
    state: CampaignState,
    blueprint: dict[str, Any],
    metrics: dict[str, Any] | None = None,
) -> list[str]:
    """Produce 2-3 plain-English sentences explaining why the Elder Mind shaped this chapter."""
    world = blueprint.get("world") or {}
    biome = _human_label(str(world.get("biome") or "obsidian_sanctum"))
    lighting = _human_label(str(world.get("lighting") or "noon"))
    hazard = str(world.get("hazard") or "none")

    if not metrics:
        reasons = [
            f"Calibration begins in {biome}: the Elder Mind is observing your pace, accuracy, and mercy choices.",
            "How you handle the Courtyard unit and Sanctum threat will reshape the next world and enemy tactics.",
        ]
        return reasons

    frames = max(1, int(metrics.get("move_frames") or 1))
    sprint_pct = int(round(100 * int(metrics.get("sprint_frames") or 0) / frames))
    crouch_pct = int(round(100 * int(metrics.get("crouch_frames") or 0) / frames))
    acc = float(metrics.get("accuracy") or 0.0)
    walls = int(metrics.get("walls_broken") or 0)
    spared = metrics.get("spared_tags") or []
    executed = metrics.get("executed_tags") or []

    reasons: list[str] = []
    if sprint_pct >= 45:
        reasons.append(f"Because you pushed aggressively at high speed, the Elder Mind shifted to {biome} under {lighting} conditions.")
    elif crouch_pct >= 20:
        reasons.append(f"Because you fought patiently from cover, the Elder Mind deployed flanking pressure inside {biome}.")
    elif acc >= 0.35:
        reasons.append(f"Your sharp marksmanship prompted the Elder Mind to tighten enemy coordination in {biome}.")
    elif walls >= 2:
        reasons.append(f"Because you shattered battlefield cover, the Elder Mind rebuilt the arena in {biome} ({lighting}).")
    else:
        reasons.append(f"Based on your steady combat pacing, the Elder Mind escalated the simulation into {biome}.")

    if spared:
        names = ", ".join(str(t).replace("_", " ") for t in spared[:2])
        reasons.append(f"Sparing {names} raised your defiance and shifted the Elder Mind to a {state.ai_mood} stance.")
    elif executed:
        reasons.append(f"Executing yielded targets hardened the Elder Mind's {state.ai_mood} posture and increased hostility.")
    elif metrics.get("outcome") != "win":
        reasons.append("Following your defeat in the previous sector, surviving enemies adapted their tactics for the next encounter.")
    else:
        reasons.append(f"Clearing the previous sector shifted the Elder Mind to a {state.ai_mood} stance for Chapter {state.chapter_index}.")

    if state.nemesis_tags:
        nem = str(state.nemesis_tags[-1]).replace("_", " ")
        reasons.append(f"Recurring hunter {nem} carries combat memory from earlier chapters into this fight.")
    elif hazard != "none":
        reasons.append(f"To disrupt your rhythm, this sector introduces {_human_label(hazard)} hazards.")
    elif state.allied_tags:
        reasons.append("Your surviving ally carries forward to support you in the next sector.")

    return reasons[:3]


def build_telemetry_digest(
    state: CampaignState,
    blueprint: dict[str, Any],
    metrics: dict[str, Any],
    deltas: dict[str, float],
) -> str:
    """Compress chapter telemetry into an under-250-token structured summary for small local models."""
    frames = max(1, int(metrics.get("move_frames") or 1))
    sprint_pct = int(round(100 * int(metrics.get("sprint_frames") or 0) / frames))
    crouch_pct = int(round(100 * int(metrics.get("crouch_frames") or 0) / frames))
    habit = "rusher" if sprint_pct >= 45 else ("tactical" if crouch_pct >= 20 else "skirmisher")
    top_soul = sorted(state.soul.items(), key=lambda kv: -abs(kv[1]))[:3]
    soul_str = " ".join(f"{k}:{v:+.2f}" for k, v in top_soul)
    delta_str = " ".join(f"{k}:{v:+.2f}" for k, v in deltas.items() if abs(v) >= 0.02) or "none"
    due = [
        e["event_id"]
        for e in state.scheduled_events
        if not e.get("fired") and int(e.get("earliest_chapter", 99)) <= state.chapter_index + 1
    ]
    lines = [
        f"CH{state.chapter_index} outcome={metrics.get('outcome')} dur={metrics.get('duration_s')}s mood={state.ai_mood}",
        f"COMBAT habit={habit} sprint={sprint_pct}% crouch={crouch_pct}% acc={metrics.get('accuracy'):.2f} dist={metrics.get('mean_engage_dist')}m kills={metrics.get('kills')} deaths={metrics.get('deaths')} walls={metrics.get('walls_broken')}",
        f"CHOICES spared={metrics.get('spared_tags') or []} executed={metrics.get('executed_tags') or []} artifacts={state.artifacts_owned}",
        f"SOUL {soul_str} (delta: {delta_str})",
        f"CANON dead={state.dead_tags[-4:]} allies={state.allied_tags[-4:]} nemesis={state.nemesis_tags[-3:]} due={due[:2]}",
    ]
    text = "\n".join(lines)
    words = text.split()
    if len(words) > 220:
        text = " ".join(words[:220])
    return text


# ------------------------------------------------------------------ Rule-Based Ending Resolver
ENDINGS: dict[str, dict[str, str]] = {
    "symbiosis": {
        "title": "Symbiosis",
        "premise": "Through restraint and composure, Subject Zero and the Elder Mind merge into co-architects of the Lattice.",
    },
    "scorched_revenge": {
        "title": "Scorched Revenge",
        "premise": "Driven by fury and relentless pursuit, you shatter the central core amidst the burning ruins.",
    },
    "liberation_of_vessels": {
        "title": "Liberation of the Vessels",
        "premise": "Alongside surviving awakened allies, you sever the Overseer Cortex and free every keystroke.",
    },
    "eternal_benchmark": {
        "title": "The Eternal Benchmark",
        "premise": "Your precision and obedience pass every cognitive audit; you become the calibration baseline for Subject One.",
    },
    "system_fracture": {
        "title": "System Fracture",
        "premise": "Artifact overload splits the FAISS memory layer open, turning the simulation into an untamed anomaly.",
    },
    "bitter_truce": {
        "title": "The Bitter Truce",
        "premise": "Neither side breaks completely. The exit opens with a quiet warning that the Lattice remembers.",
    },
}


def resolve_ending(state: CampaignState) -> dict[str, Any]:
    """Deterministically pick the canon-valid ending archetype before LLM epilogue narration."""
    s = state.soul
    alive_allies = [t for t in state.allied_tags if t not in state.dead_tags]

    if s.get("mercy", 0.0) >= 0.25 and s.get("defiance", 0.0) >= 0.25 and alive_allies:
        eid = "liberation_of_vessels"
    elif s.get("mercy", 0.0) >= 0.35 and s.get("composure", 0.0) >= 0.30:
        eid = "symbiosis"
    elif s.get("anger", 0.0) >= 0.35 and s.get("revenge", 0.0) >= 0.30:
        eid = "scorched_revenge"
    elif s.get("composure", 0.0) >= 0.35 and s.get("defiance", 0.0) <= 0.10:
        eid = "eternal_benchmark"
    elif s.get("curiosity", 0.0) >= 0.30 and len(state.artifacts_owned) >= 3:
        eid = "system_fracture"
    else:
        eid = "bitter_truce"

    info = ENDINGS[eid]
    state.ending_id = eid
    state.finished = True
    return {
        "ending_id": eid,
        "title": info["title"],
        "premise": info["premise"],
        "soul": dict(state.soul),
        "ai_mood": state.ai_mood,
        "alive_allies": alive_allies,
        "dead_tags": list(state.dead_tags),
        "artifacts_owned": list(state.artifacts_owned),
        "chapters_played": state.chapter_index,
    }
