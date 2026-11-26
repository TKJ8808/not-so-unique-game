# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5c13042f22260dd1b7f7
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
"""Two-Pass Story Architect orchestrator (Pass 1 strict GBNF structure -> Pass 2 narrative skin)."""
from __future__ import annotations

import copy
import json
import logging
import re
from typing import Any

from brain.story.blocks import (
    ARC_STATUSES,
    ARTIFACT_ARCHETYPES,
    BIOMES,
    BlockScript,
    COVER_DENSITIES,
    DilemmaBlock,
    DilemmaOptionBlock,
    GOLDEN_BLUEPRINTS,
    HAZARDS,
    LIGHTINGS,
    OPTIONAL_OBJECTIVES,
    PRIMARY_OBJECTIVES,
    RuleBlock,
    SHADERS,
    VoiceLineBlock,
    build_pass1_gbnf,
    golden_blueprint,
    is_digest_leak,
    validate_and_repair,
)
from brain.story.state import CampaignState, ENDINGS

log = logging.getLogger("brain.story")

_SPEAK_RE = re.compile(r"^SPEAK_VOICE\(([^()]+)\)$")

PASS1_SYSTEM = """You are THE ELDER MIND, Architect of a tactical 3D combat simulation.
Choose the next chapter's structural blocks from the telemetry digest and mood.
Respond ONLY with JSON matching the exact schema."""

PASS1_GLOSSARY = """JSON keys: {"arc_status":ARC,"world":{"biome":BIOME,"shader":SHADER,"scale_mode":SCALE,"seed":int,"cover_density":DENSITY,"lighting":LIGHT,"hazard":HAZARD},"objective":{"primary":PRIMARY,"optional":OPT},"artifact_archetype":ART,"rule_ids":[RULE,...]}
ARC: INTRODUCE|ESCALATE|TWIST|CLIMAX
BIOME: obsidian_sanctum|clockwork_factory|glitched_eden|sunken_archive|scorched_core|white_paradox|city_streets|open_hills
SHADER: pbr_cinematic|cel_graphic|glitch_corrupt|stylized_noir|thermal_hunter|crimson_overheat
SCALE: normal|miniature|titanic
DENSITY: sparse|standard|dense
LIGHT: noon|eclipse|blackout|crimson_storm
HAZARD: none|emp_pulses_30s|toxic_fog|low_gravity
PRIMARY: eliminate_all|defeat_or_spare|survive_timer|escort_ally|hold_beacon|pacifist_extract
OPT: none|no_cover_broken|spare_yielded|find_artifact|beat_par_time
ART: cache_scrambler|bandit_spoofer|grammar_fracture|neural_tether|seismic_key|chrono_lens|crown_of_spite|whispering_shard|size_inverter|gravity_flipper
RULE: r_anticamp|r_defector|r_relic|r_low_hp_wave|r_breach_storm|r_extract_early"""

PASS2_SYSTEM = """You are THE ELDER MIND writing concise atmospheric dialogue for the next chapter.
Never copy or quote telemetry labels (CH1, COMBAT, SOUL, CANON, habit=, sprint=, acc=, outcome=). Translate mood and events into short, atmospheric in-character speech.
Only output valid JSON:
{"title":"<short chapter title>","lines":{"<line_id>":"<max 18 words>"},"dilemma_prompt":"<max 22 words>"}
Example: {"title":"Shattered Watch","lines":{"line_intro":"You rush headlong into steel. Let us see if speed outruns my locks."},"dilemma_prompt":"Hold your fire to spare the unit, or seize its power core?"}"""


def _extract_json(raw: str) -> dict[str, Any] | None:
    s = (raw or "").strip()
    if "{" not in s or "}" not in s:
        return None
    try:
        obj = json.loads(s[s.index("{"):s.rindex("}") + 1])
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None


def _reset_shared_brief(engine) -> None:
    """Running Architect passes evicts key_pilot's ~1882-token KV prefix on a shared local LlamaEngine."""
    if engine is not None and hasattr(engine, "_briefed"):
        engine._briefed = False


def _call_pass1(engine, prompt: str) -> tuple[dict[str, Any] | None, str]:
    if engine is None:
        return None, "no_engine"
    gbnf = build_pass1_gbnf()
    stream = getattr(engine, "stream", None)
    prov = getattr(engine, "info", lambda: {})().get("provider")
    try:
        if stream is not None and prov in ("local", "local-server"):
            chunks = []
            with getattr(engine, "_lock", None) or _NullLock():
                for piece in stream(
                    [{"role": "system", "content": PASS1_SYSTEM}, {"role": "user", "content": prompt}],
                    max_tokens=350,
                    grammar=gbnf,
                    stop=["<|im_end|>"],
                    temperature=0.35,
                ):
                    chunks.append(piece)
            _reset_shared_brief(engine)
            raw = "".join(chunks)
        else:
            raw = engine.chat(f"{PASS1_SYSTEM}\n{PASS1_GLOSSARY}", prompt, _pass1_schema())
            _reset_shared_brief(engine)
        return _extract_json(raw), raw
    except Exception as exc:  # noqa: BLE001
        log.warning("Architect Pass 1 failed: %s", exc)
        return None, str(exc)


def _pass1_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "arc_status": {"type": "string", "enum": list(ARC_STATUSES)},
            "world": {
                "type": "object",
                "properties": {
                    "biome": {"type": "string", "enum": list(BIOMES)},
                    "shader": {"type": "string", "enum": list(SHADERS)},
                    "scale_mode": {"type": "string", "enum": ["normal", "miniature", "titanic"]},
                    "seed": {"type": "integer", "minimum": 1, "maximum": 99999},
                    "cover_density": {"type": "string", "enum": list(COVER_DENSITIES)},
                    "lighting": {"type": "string", "enum": list(LIGHTINGS)},
                    "hazard": {"type": "string", "enum": list(HAZARDS)},
                },
                "required": ["biome", "shader", "scale_mode", "seed", "cover_density", "lighting", "hazard"],
            },
            "objective": {
                "type": "object",
                "properties": {
                    "primary": {"type": "string", "enum": list(PRIMARY_OBJECTIVES)},
                    "optional": {"type": "string", "enum": list(OPTIONAL_OBJECTIVES)},
                },
                "required": ["primary", "optional"],
            },
            "artifact_archetype": {"type": "string", "enum": list(ARTIFACT_ARCHETYPES)},
            "rule_ids": {
                "type": "array",
                "items": {"type": "string", "enum": ["r_anticamp", "r_defector", "r_relic", "r_low_hp_wave", "r_breach_storm", "r_extract_early"]},
            },
        },
        "required": ["arc_status", "world", "objective", "artifact_archetype", "rule_ids"],
    }


def _pass2_schema(line_ids: list[str]) -> dict[str, Any]:
    line_props = {lid: {"type": "string"} for lid in line_ids}
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "lines": {
                "type": "object",
                "properties": line_props,
                "required": list(line_ids),
            },
            "dilemma_prompt": {"type": "string"},
        },
        "required": ["title", "lines", "dilemma_prompt"],
    }


def _call_pass2(engine, prompt: str, line_ids: list[str] | None = None) -> tuple[dict[str, Any] | None, str]:
    if engine is None:
        return None, "no_engine"
    try:
        schema = _pass2_schema(line_ids or [])
        raw = engine.chat(PASS2_SYSTEM, prompt, schema)
        _reset_shared_brief(engine)
        return _extract_json(raw), raw
    except Exception as exc:  # noqa: BLE001
        log.warning("Architect Pass 2 timed out/failed, using template fallback: %s", exc)
        return None, str(exc)


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


def _skeleton_to_blueprint(
    skel: dict[str, Any] | None,
    state: CampaignState,
    chapter_index: int,
) -> dict[str, Any]:
    """Expand compact Pass-1 JSON skeleton into a full candidate BlockScript dict before validation."""
    idx = 1 if chapter_index <= 1 else (2 if chapter_index == 2 else 3)
    base = copy.deepcopy(GOLDEN_BLUEPRINTS[idx])
    base["chapter_index"] = chapter_index

    if not skel:
        base["world"]["seed"] = (state.seed + chapter_index * 7919) % 900_000 + 1
        return base

    arc = str(skel.get("arc_status", base["arc_status"]))
    if arc in ARC_STATUSES:
        base["arc_status"] = arc

    w = skel.get("world") or {}
    if isinstance(w, dict):
        for k in ("biome", "shader", "scale_mode", "cover_density", "lighting", "hazard"):
            if k in w:
                base["world"][k] = w[k]
        base["world"]["seed"] = int(w.get("seed") or (state.seed + chapter_index * 7919))

    o = skel.get("objective") or {}
    if isinstance(o, dict):
        if "primary" in o:
            base["objective"]["primary"] = o["primary"]
        if "optional" in o:
            base["objective"]["optional"] = o["optional"]

    art_arch = str(skel.get("artifact_archetype") or "")
    if art_arch in ARTIFACT_ARCHETYPES:
        base["surprise_artifact"] = {
            "id": f"art_{art_arch}",
            "archetype": art_arch,
            "name": art_arch.replace("_", " ").title(),
            "lore": "Recovered Lattice anomaly.",
            "spawn_mode": "inside_breakable_monolith" if chapter_index % 2 == 1 else "hidden_corner",
            "gameplay_hook": art_arch,
            "narrative_tag": f"mood_{state.ai_mood}",
        }

    if chapter_index == 1:
        # Keep the authored VEX-09 introduction and its choice intact while allowing the
        # Architect to shape the first world's look and surprise artifact.
        base["arc_status"] = "INTRODUCE"
        base["objective"] = copy.deepcopy(GOLDEN_BLUEPRINTS[1]["objective"])
        return base

    # Add adaptive roster composition reflecting mood & living canon
    roster = []
    if state.ai_mood in ("threatened", "vengeful") or chapter_index >= 2:
        nem_tag = next((t for t in state.nemesis_tags if t not in state.dead_tags), f"hunter_ch{chapter_index}")
        roster.append({
            "tag": nem_tag,
            "control": "hybrid",
            "faiss_memory": "inherited",
            "role": "hunter_boss",
            "faction": "enemy",
            "count": 1,
            "yield_hp_pct": 0 if state.ai_mood == "vengeful" else 20,
            "personality": "vengeful",
        })
    if chapter_index >= 2 and state.allied_tags:
        ally_tag = next((t for t in state.allied_tags if t not in state.dead_tags), "")
        if ally_tag:
            roster.append({
                "tag": ally_tag,
                "control": "tactics",
                "faiss_memory": "fresh",
                "role": "ally_escort",
                "faction": "player",
                "count": 1,
                "yield_hp_pct": 0,
                "personality": "hesitant",
            })
    squad_ctrl = "commander_squad" if state.ai_mood in ("threatened", "curious") and chapter_index >= 2 else "tactics"
    roster.append({
        "tag": f"squad_ch{chapter_index}",
        "control": squad_ctrl,
        "faiss_memory": "fresh",
        "role": "grunt",
        "faction": "enemy",
        "count": 2 if chapter_index < 3 else 3,
        "yield_hp_pct": 25 if chapter_index == 1 else 0,
        "personality": "disciplined",
    })
    base["roster"] = roster

    # Map Pass-1 rule_ids onto concrete safe BlockScript rules
    rule_bank = {
        "r_anticamp": {
            "id": "r_anticamp",
            "when": "PLAYER_CAMPS(12)",
            "if": "ALWAYS",
            "do": ["COLLAPSE_COVER(near_player)", "SPEAK_VOICE(line_camp)"],
            "cooldown_sec": 30,
            "max_fires": 2,
        },
        "r_defector": {
            "id": "r_defector",
            "when": f"UNIT_YIELDED(squad_ch{chapter_index})",
            "if": "ALWAYS",
            "do": [f"FLIP_FACTION(squad_ch{chapter_index}, neutral)", "SPEAK_VOICE(line_intro)"],
            "cooldown_sec": 0,
            "max_fires": 1,
        },
        "r_relic": {
            "id": "r_relic",
            "when": f"ARTIFACT_PICKED(art_{art_arch or 'cache_scrambler'})",
            "if": "ALWAYS",
            "do": ["SCRAMBLE_AI_CACHE(10)", "MUTATE_WEATHER(blackout)", "SPEAK_VOICE(line_relic)"],
            "cooldown_sec": 0,
            "max_fires": 1,
        },
        "r_low_hp_wave": {
            "id": "r_low_hp_wave",
            "when": "PLAYER_HP_BELOW(40)",
            "if": "ALWAYS",
            "do": [f"SPAWN_WAVE(echo_ch{chapter_index})", "SPEAK_VOICE(line_intro)"],
            "cooldown_sec": 0,
            "max_fires": 1,
        },
        "r_breach_storm": {
            "id": "r_breach_storm",
            "when": "WALLS_BROKEN(3)",
            "if": "ALWAYS",
            "do": ["MUTATE_WEATHER(crimson_storm)"],
            "cooldown_sec": 0,
            "max_fires": 1,
        },
        "r_extract_early": {
            "id": "r_extract_early",
            "when": "TIMER_AT(60)",
            "if": "ALWAYS",
            "do": ["OPEN_EXTRACTION()"],
            "cooldown_sec": 0,
            "max_fires": 1,
        },
    }
    chosen_rules = [{"id": "r_intro", "when": "MATCH_START", "if": "ALWAYS", "do": ["SPEAK_VOICE(line_intro)"], "cooldown_sec": 0, "max_fires": 1}]
    for rid in skel.get("rule_ids") or []:
        if str(rid) in rule_bank and len(chosen_rules) < 5:
            chosen_rules.append(rule_bank[str(rid)])
    base["rules"] = chosen_rules
    return base


def _mood_line(kind: str, bs: BlockScript, state: CampaignState) -> str:
    biome = bs.world.biome.replace("_", " ").title()
    mood = state.ai_mood
    if kind == "line_camp":
        return {
            "vengeful": f"Hiding in {biome} only delays your reckoning.",
            "threatened": f"Cover inside {biome} is compromised. Keep moving.",
            "respectful": f"Static defense will not hold {biome} for long.",
            "fractured": f"Even the walls of {biome} are breaking apart.",
        }.get(mood, f"Static cover inside {biome} will not protect you.")
    if kind == "line_relic":
        return {
            "vengeful": f"Touch that anomaly in {biome} and the storm answers.",
            "threatened": f"Sector anomaly breached in {biome}. Recalibrating defenses.",
            "respectful": f"You uncovered the anomaly hidden within {biome}.",
            "fractured": f"The {biome} shard is splitting my memory cache.",
        }.get(mood, f"Anomaly triggered in {biome}. Adapting sector rules.")
    if kind == "dilemma":
        return {
            "vengeful": f"In {biome}, mercy is weakness. Choose restraint or unleash the breach.",
            "threatened": f"You pressed me hard in {biome}. Steady the line or shatter my cache.",
            "respectful": f"Your resolve in {biome} earns a choice: preserve the squad or overload my memory.",
            "fractured": f"The signals in {biome} split. Hold steady or tear the Lattice open.",
        }.get(mood, f"A fracture opens in {biome}. Hold your restraint or overclock the breach.")
    return {
        "curious": f"Chapter {bs.chapter_index} in {biome}. Show me how you adapt.",
        "threatened": f"You bypassed my counters. Entering {biome} under tighter lock.",
        "vengeful": f"This sector in {biome} was compiled to break you.",
        "respectful": f"Clean execution. Let us test higher limits in {biome}.",
        "fractured": f"Rogue signals pulse across {biome}... fight before the Lattice splits.",
    }.get(mood, f"Entering {biome}, Chapter {bs.chapter_index}.")


def _sanitize_prose(text: Any, fallback: str, limit: int = 220) -> str:
    clean = " ".join(str(text or "").split())[:limit]
    if not clean or is_digest_leak(clean):
        return fallback[:limit]
    return clean


def _ensure_comms_entries(bs: BlockScript, state: CampaignState) -> list[str]:
    """Ensure line_intro and every SPEAK_VOICE(...) target exist in prebaked_comms; return ordered line_ids."""
    if "line_intro" not in bs.prebaked_comms:
        bs.prebaked_comms["line_intro"] = VoiceLineBlock(
            speaker="ELDER_MIND", tone=state.ai_mood, text=_mood_line("line_intro", bs, state)
        )
    ordered: list[str] = ["line_intro"]
    for rule in bs.rules:
        for act in rule.do:
            m = _SPEAK_RE.match((act or "").strip())
            if m:
                lid = m.group(1).strip()
                if lid not in bs.prebaked_comms:
                    bs.prebaked_comms[lid] = VoiceLineBlock(
                        speaker="ELDER_MIND", tone=state.ai_mood, text=_mood_line(lid, bs, state)
                    )
                if lid not in ordered:
                    ordered.append(lid)
    for lid in bs.prebaked_comms:
        if lid not in ordered:
            ordered.append(lid)
    return ordered


def _ensure_dilemma(bs: BlockScript, state: CampaignState) -> str | None:
    """Ensure Ch 2+ has an active dilemma and a rule triggering it."""
    if not bs.dilemmas and bs.chapter_index >= 2:
        did = f"dilemma_ch{bs.chapter_index}"
        bs.dilemmas[did] = DilemmaBlock(
            speaker="ELDER_MIND",
            prompt=_mood_line("dilemma", bs, state),
            timer_sec=10,
            options=[
                DilemmaOptionBlock(
                    key="1",
                    label="Hold Restraint & Steady the Line",
                    do=["HEAL_PLAYER(25)"],
                    delta={"mercy": 0.15, "composure": 0.1},
                ),
                DilemmaOptionBlock(
                    key="2",
                    label="Overclock & Scramble Enemy Cache",
                    do=["SCRAMBLE_AI_CACHE(8)"],
                    delta={"anger": 0.15, "defiance": 0.1},
                ),
            ],
        )
        has_trigger = any(act.startswith("TRIGGER_DILEMMA(") for r in bs.rules for act in r.do)
        if not has_trigger and len(bs.rules) < 8:
            boss = next((u.tag for u in bs.roster if u.role == "hunter_boss"), "")
            when_expr = f"ENEMY_HP_BELOW({boss}, 55)" if boss else "TIMER_AT(35)"
            bs.rules.append(
                RuleBlock(
                    id="r_dilemma",
                    when=when_expr,
                    if_cond="ALWAYS",
                    do=[f"TRIGGER_DILEMMA({did})"],
                    cooldown_sec=0,
                    max_fires=1,
                )
            )
    return next(iter(bs.dilemmas), None)


def _apply_narrative_skin(bs: BlockScript, skin: dict[str, Any] | None, state: CampaignState) -> BlockScript:
    """Apply Pass-2 prose or deterministic mood-parameterized fallback templates, rejecting digest leaks."""
    _ensure_comms_entries(bs, state)
    if bs.chapter_index >= 2 or (skin and str(skin.get("dilemma_prompt") or "").strip()):
        _ensure_dilemma(bs, state)

    if skin:
        bs.title = _sanitize_prose(skin.get("title"), bs.title, limit=64)
        lines = skin.get("lines") or {}
        if isinstance(lines, dict):
            for lid, txt in lines.items():
                if lid in bs.prebaked_comms and isinstance(txt, str):
                    fallback = bs.prebaked_comms[lid].text or _mood_line(lid, bs, state)
                    bs.prebaked_comms[lid].text = _sanitize_prose(txt, fallback, limit=220)
        dp = skin.get("dilemma_prompt")
        if isinstance(dp, str) and dp.strip() and bs.dilemmas:
            did = next(iter(bs.dilemmas))
            bs.dilemmas[did].prompt = _sanitize_prose(dp, bs.dilemmas[did].prompt, limit=220)
    return bs


def generate_next_chapter(
    state: CampaignState,
    engine=None,
    parley_line: str = "",
) -> tuple[BlockScript, dict[str, Any]]:
    """Run Two-Pass Architect during intermission; returns (validated BlockScript, inspector trace)."""
    ch = state.chapter_index
    if state.capability_tier == "OFFLINE_FALLBACK" or engine is None:
        bs = golden_blueprint(ch, capability_tier=state.capability_tier)
        return bs, {"pass1_ok": False, "pass2_ok": False, "mode": "offline_fallback", "repairs": []}

    parley_clean = " ".join((parley_line or "").split())[:160]
    p1_prompt = (
        f"CHAPTER={ch} MOOD={state.ai_mood} TIER={state.capability_tier}\n"
        f"DIGEST:\n{state.last_digest or 'No prior combat.'}\n"
        + (f"SUBJECT_PARLEY: {parley_clean}\n" if parley_clean else "")
        + "Output structural JSON now."
    )
    skel, p1_raw = _call_pass1(engine, p1_prompt)
    cand = _skeleton_to_blueprint(skel, state, ch)

    bs, repairs = validate_and_repair(
        cand,
        chapter_index=ch,
        dead_tags=set(state.dead_tags),
        prev_chapter=state.last_blueprint,
        capability_tier=state.capability_tier,
    )

    # Pass 2: narrative prose overlay on already-validated skeleton
    line_ids = _ensure_comms_entries(bs, state)
    if ch >= 2:
        _ensure_dilemma(bs, state)
    campaign_facts = state.adaptation_reasons[:3] or ["This is the opening chapter; establish the Lattice and the player's immediate objective."]
    if state.allied_tags:
        campaign_facts.append("Known allies: " + ", ".join(tag.replace("_", " ") for tag in state.allied_tags[-3:]))
    if state.artifacts_owned:
        campaign_facts.append("Recovered artifacts: " + ", ".join(tag.replace("_", " ") for tag in state.artifacts_owned[-3:]))
    p2_prompt = (
        f"Chapter {ch}; arc {bs.arc_status}; biome {bs.world.biome}; lighting {bs.world.lighting}; mood {state.ai_mood}.\n"
        f"Allowed dialogue targets: {line_ids}\n"
        f"Grounded campaign facts: {campaign_facts}\n"
        + (f"Player's parley: {parley_clean}\n" if parley_clean else "")
    )
    skin, p2_raw = _call_pass2(engine, p2_prompt, line_ids)
    bs = _apply_narrative_skin(bs, skin, state)

    trace = {
        "pass1_ok": skel is not None,
        "pass2_ok": skin is not None,
        "mode": getattr(engine, "info", lambda: {})().get("model", "llm"),
        "repairs": repairs,
        "parley": parley_clean,
        "p1_raw": str(p1_raw)[:240],
        "p2_raw": str(p2_raw)[:240],
    }
    return bs, trace


def generate_epilogue(state: CampaignState, ending: dict[str, Any], engine=None) -> str:
    """Synthesize a custom voiced epilogue grounded strictly in resolved canon facts."""
    base_text = f"{ending['title']}. {ending['premise']}"
    if engine is None or state.capability_tier == "OFFLINE_FALLBACK":
        return base_text
    prompt = (
        f"ENDING={ending['title']} PREMISE={ending['premise']}\n"
        f"MOOD={state.ai_mood} ALLIES={ending['alive_allies']} DEAD={ending['dead_tags'][-4:]}\n"
        f'Reply with JSON: {{"title":"{ending["title"]}","lines":{{"epilogue":"<max 35 words>"}},"dilemma_prompt":""}}'
    )
    skin, _ = _call_pass2(engine, prompt, ["epilogue"])
    if skin and isinstance(skin.get("lines"), dict):
        ep = str(skin["lines"].get("epilogue") or "").strip()
        if ep and not is_digest_leak(ep):
            return " ".join(ep.split())[:260]
    return base_text
