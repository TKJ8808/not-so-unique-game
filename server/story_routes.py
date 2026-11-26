# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b7a58db638c1401f3909
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
"""FastAPI router for Elder Mind: Architect (/story/*), protected by local_guard."""
from __future__ import annotations

import logging
import os
import shutil
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from brain.story.architect import generate_epilogue, generate_next_chapter
from brain.story.benchmark import compare_campaigns, list_campaigns, score_campaign
from brain.story.state import (
    CAMPAIGNS_DIR,
    CampaignState,
    _safe_id,
    apply_chapter_outcome,
    resolve_ending,
    summarize_match_jsonl,
)
from brain.story.voice import prebake_blueprint_audio
from server.local_api import local_guard

log = logging.getLogger("brain.story")
router = APIRouter(prefix="/story", dependencies=[Depends(local_guard)])


class NewCampaignIn(BaseModel):
    seed: int = 10472
    capability_tier: str = Field("FULL_ARCHITECT", max_length=32)
    death_policy: str = Field("RETRY_WITH_MEMORY", max_length=32)
    combat_profile_id: str = Field("none", max_length=300)
    architect_profile_id: str = Field("none", max_length=300)


class NextChapterIn(BaseModel):
    campaign_id: str = Field(..., max_length=80)
    outcome: str = Field("win", max_length=32)
    match_log: str = Field("", max_length=500)
    dilemma_deltas: list[dict[str, float]] = Field(default_factory=list)
    parley_line: str = Field("", max_length=200)


class ArtifactHookIn(BaseModel):
    campaign_id: str = Field(..., max_length=80)
    hook: str = Field(..., max_length=64)
    duration_s: float = 10.0


def _architect_engine(profile_id: str):
    if not profile_id or profile_id == "none":
        return None
    from client import ai_profiles as aip
    p = next((x for x in aip.discover() if x.id == profile_id), None)
    if p is None or p.kind == "none":
        return None
    return aip.engine_for(p)


def _archive_match_log(campaign_id: str, chapter_index: int, match_log: str) -> str:
    if not match_log or not os.path.isfile(match_log):
        return ""
    cdir = os.path.join(CAMPAIGNS_DIR, _safe_id(campaign_id), "chapters")
    os.makedirs(cdir, exist_ok=True)
    dst = os.path.join(cdir, f"ch_{chapter_index}_{os.path.basename(match_log)}")
    try:
        shutil.copy2(match_log, dst)
        return dst
    except OSError:
        return match_log


@router.post("/new")
def story_new(body: NewCampaignIn) -> dict[str, Any]:
    st = CampaignState.create_new(
        seed=body.seed,
        capability_tier=body.capability_tier,
        death_policy=body.death_policy,
        combat_profile_id=body.combat_profile_id,
        architect_profile_id=body.architect_profile_id,
    )
    eng = None
    try:
        eng = _architect_engine(st.architect_profile_id)
    except Exception as exc:  # noqa: BLE001
        log.warning("Architect engine unavailable, using fallback: %s", exc)
    bs, trace = generate_next_chapter(st, engine=eng)
    bp_dict = bs.model_dump(by_alias=True)
    prebake_blueprint_audio(bp_dict, os.path.join(CAMPAIGNS_DIR, _safe_id(st.campaign_id)))
    st.last_blueprint = bp_dict
    st.save()
    return {
        "campaign_id": st.campaign_id,
        "state": {
            "chapter_index": st.chapter_index,
            "ai_mood": st.ai_mood,
            "soul": st.soul,
            "capability_tier": st.capability_tier,
            "death_policy": st.death_policy,
        },
        "blueprint": bp_dict,
        "inspector": trace,
    }


@router.get("/state/{campaign_id}")
def story_state(campaign_id: str) -> dict[str, Any]:
    try:
        st = CampaignState.load(campaign_id)
    except OSError:
        raise HTTPException(404, "campaign not found")
    return {
        "campaign_id": st.campaign_id,
        "chapter_index": st.chapter_index,
        "ai_mood": st.ai_mood,
        "soul": st.soul,
        "dead_tags": st.dead_tags,
        "allied_tags": st.allied_tags,
        "nemesis_tags": st.nemesis_tags,
        "artifacts_owned": st.artifacts_owned,
        "ending_id": st.ending_id,
        "finished": st.finished,
        "last_blueprint": st.last_blueprint,
    }


@router.post("/next_chapter")
def story_next_chapter(body: NextChapterIn) -> dict[str, Any]:
    try:
        st = CampaignState.load(body.campaign_id)
    except OSError:
        raise HTTPException(404, "campaign not found")

    archived = _archive_match_log(st.campaign_id, st.chapter_index, body.match_log)
    metrics = summarize_match_jsonl(archived or body.match_log, nemesis_tags=set(st.nemesis_tags))
    if body.outcome and metrics.get("outcome") in ("unknown", "quit"):
        metrics["outcome"] = body.outcome

    prev_bp = st.last_blueprint or {}
    soul_before = dict(st.soul)
    deltas, digest = apply_chapter_outcome(st, prev_bp, metrics, body.dilemma_deltas)
    st.append_chronicle({
        "chapter_index": st.chapter_index,
        "outcome": metrics["outcome"],
        "metrics": metrics,
        "soul_before": soul_before,
        "soul_after": dict(st.soul),
        "soul_deltas": deltas,
        "ai_mood": st.ai_mood,
        "digest": digest,
        "blueprint": prev_bp,
        "match_log": archived or body.match_log,
    })

    eng = None
    try:
        eng = _architect_engine(st.architect_profile_id)
    except Exception as exc:  # noqa: BLE001
        log.warning("Architect engine unavailable: %s", exc)

    # Check if CLIMAX just completed
    if prev_bp.get("arc_status") == "CLIMAX" and metrics["outcome"] == "win":
        ending = resolve_ending(st)
        epilogue = generate_epilogue(st, ending, engine=eng)
        st.save()
        return {
            "campaign_id": st.campaign_id,
            "finished": True,
            "ending": {**ending, "epilogue": epilogue},
            "digest": digest,
            "soul": st.soul,
            "soul_deltas": deltas,
            "ai_mood": st.ai_mood,
        }

    # Handle RETRY_WITH_MEMORY vs FAIL_FORWARD
    if metrics["outcome"] != "win" and st.death_policy == "RETRY_WITH_MEMORY":
        st.save()
        retry_bp = dict(prev_bp)
        comms = dict(retry_bp.get("prebaked_comms") or {})
        comms["line_intro"] = {
            "speaker": "ELDER_MIND",
            "tone": "cold_amused",
            "text": f"Retry logged. Your defeat in Chapter {st.chapter_index} revealed a predictable flaw.",
        }
        retry_bp["prebaked_comms"] = comms
        return {
            "campaign_id": st.campaign_id,
            "finished": False,
            "retry": True,
            "chapter_index": st.chapter_index,
            "blueprint": retry_bp,
            "digest": digest,
            "soul": st.soul,
            "soul_deltas": deltas,
            "ai_mood": st.ai_mood,
            "inspector": {"pass1_ok": True, "pass2_ok": False, "mode": "retry_with_memory", "repairs": []},
        }

    st.chapter_index = min(st.max_chapters, st.chapter_index + 1)
    bs, trace = generate_next_chapter(st, engine=eng, parley_line=body.parley_line)
    bp_dict = bs.model_dump(by_alias=True)
    prebake_blueprint_audio(bp_dict, os.path.join(CAMPAIGNS_DIR, _safe_id(st.campaign_id)))
    st.last_blueprint = bp_dict
    st.save()
    return {
        "campaign_id": st.campaign_id,
        "finished": False,
        "retry": False,
        "chapter_index": st.chapter_index,
        "blueprint": bp_dict,
        "digest": digest,
        "soul": st.soul,
        "soul_deltas": deltas,
        "ai_mood": st.ai_mood,
        "inspector": trace,
    }


@router.post("/artifact_hook")
def story_artifact_hook(body: ArtifactHookIn, request: Request) -> dict[str, Any]:
    """Execute runtime AI-interference mutators (FAISS scramble, LinUCB spoof, GBNF temp fracture)."""
    dur = max(1.0, min(30.0, float(body.duration_s)))
    hook = body.hook.lower()
    affected = 0
    if "scramble" in hook or "cache" in hook:
        from server import answer_base
        affected = answer_base.scramble_namespace(body.campaign_id, dur)
    elif "bandit" in hook or "spoof" in hook:
        hub = getattr(request.app.state, "hub", None)
        if hub is not None:
            for sess in list(hub.sessions.values()):
                if getattr(sess, "brain", None) is not None:
                    sess.brain.spoof_until = time.monotonic() + dur
                    affected += 1
    elif "grammar" in hook or "fracture" in hook:
        from server import local_fighters
        local_fighters.set_temp_fracture(body.campaign_id, dur)
        affected = 1
    return {"ok": True, "hook": body.hook, "duration_s": dur, "affected": affected}


@router.get("/campaigns")
def story_campaigns() -> dict[str, Any]:
    return {"campaigns": list_campaigns()}


@router.get("/benchmark/{campaign_id}")
def story_benchmark(campaign_id: str) -> dict[str, Any]:
    try:
        return score_campaign(campaign_id)
    except OSError:
        raise HTTPException(404, "campaign not found")


@router.get("/compare")
def story_compare(a: str, b: str) -> dict[str, Any]:
    try:
        return compare_campaigns(a, b)
    except OSError:
        raise HTTPException(404, "campaign not found")
