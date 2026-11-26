# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-3ac30168af9522f18ab7
"""BlockScript schema, Pass-1 GBNF grammar, deterministic validator & golden fallbacks.

LLMs never generate or execute raw GDScript/Python. Instead they snap together validated
BlockScript primitives across 6 categories (World, Roster, Rules, Objective, Comms, Artifact).
"""
from __future__ import annotations

import copy
import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

# ------------------------------------------------------------------ Registries
BIOMES = (
    "obsidian_sanctum",
    "clockwork_factory",
    "glitched_eden",
    "sunken_archive",
    "scorched_core",
    "white_paradox",
    "city_streets",
    "open_hills",
)
SHADERS = ("pbr_cinematic", "cel_graphic", "glitch_corrupt", "stylized_noir", "thermal_hunter", "crimson_overheat")
SCALE_MODES = ("normal", "miniature", "titanic")
COVER_DENSITIES = ("sparse", "standard", "dense")
LIGHTINGS = ("noon", "eclipse", "blackout", "crimson_storm")
HAZARDS = ("none", "emp_pulses_30s", "toxic_fog", "low_gravity")

CONTROLS = ("tactics", "keys", "hybrid", "commander_squad")
FAISS_MEMORIES = ("fresh", "inherited")
FACTIONS = ("enemy", "neutral", "player")
ROLES = ("grunt", "flanker", "sniper", "defector", "companion", "hunter_boss", "ally_escort", "mirror", "warden")
PERSONALITIES = ("disciplined", "vengeful", "hesitant", "reckless", "clinical")

PRIMARY_OBJECTIVES = (
    "eliminate_all",
    "defeat_or_spare",
    "survive_timer",
    "escort_ally",
    "hold_beacon",
    "pacifist_extract",
)
OPTIONAL_OBJECTIVES = ("none", "no_cover_broken", "spare_yielded", "find_artifact", "beat_par_time")
ARC_STATUSES = ("INTRODUCE", "ESCALATE", "TWIST", "CLIMAX")
CAPABILITY_TIERS = ("OFFLINE_FALLBACK", "TINY_CPU", "FULL_ARCHITECT")

ARTIFACT_ARCHETYPES = (
    "cache_scrambler",
    "bandit_spoofer",
    "grammar_fracture",
    "neural_tether",
    "seismic_key",
    "chrono_lens",
    "crown_of_spite",
    "whispering_shard",
    "size_inverter",
    "gravity_flipper",
)
ARTIFACT_SPAWN_MODES = ("hidden_corner", "center_plaza", "inside_breakable_monolith", "boss_drop")

WHEN_OPS = {
    "MATCH_START": 0,
    "TIMER_AT": 1,
    "PLAYER_HP_BELOW": 1,
    "ENEMY_HP_BELOW": 2,
    "UNIT_YIELDED": 1,
    "PLAYER_KILLS_UNIT": 1,
    "PLAYER_SPARES_UNIT": 1,
    "PLAYER_CAMPS": 1,
    "WALLS_BROKEN": 1,
    "ARTIFACT_PICKED": 1,
    "CACHE_HIT_RATE_ABOVE": 1,
}
IF_OPS = {
    "ALWAYS": 0,
    "SOUL_GT": 2,
    "SOUL_LT": 2,
    "AI_MOOD_IS": 1,
    "UNIT_ALIVE": 1,
    "HAS_ARTIFACT": 1,
}
DO_OPS = {
    "SPAWN_WAVE": 1,
    "FLIP_FACTION": 2,
    "SPEAK_VOICE": 1,
    "DROP_ARTIFACT": 2,
    "MUTATE_WEATHER": 1,
    "COLLAPSE_COVER": 1,
    "OPEN_EXTRACTION": 0,
    "TRIGGER_DILEMMA": 1,
    "SCRAMBLE_AI_CACHE": 1,
    "BOOST_CONTROL": 2,
    "KILL_UNIT": 1,
    "HEAL_PLAYER": 1,
}
SOUL_AXES = ("mercy", "revenge", "anger", "composure", "defiance", "curiosity")
AI_MOODS = ("curious", "threatened", "vengeful", "respectful", "fractured")

CONTROL_COST = {"tactics": 20, "commander_squad": 25, "keys": 35, "hybrid": 45}
HAZARD_COST = {"none": 0, "low_gravity": 10, "emp_pulses_30s": 15, "toxic_fog": 20}
TIER_LIMITS = {
    "OFFLINE_FALLBACK": {"keys": 0, "hybrid": 0, "total_units": 6},
    "TINY_CPU": {"keys": 1, "hybrid": 1, "total_units": 5},
    "FULL_ARCHITECT": {"keys": 3, "hybrid": 2, "total_units": 8},
}

_PRIM_RE = re.compile(r"^([A-Z_]+)(?:\(([^()]*)\))?$")
_SAFE_IDENT_RE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
_DIGEST_LEAK_RE = re.compile(
    r"(?:\b(?:COMBAT|CHOICES|CANON)\s+(?:habit|spared|dead)=|\bCH\d+\s+outcome=|\bSOUL\s+[a-z_]+:[+-]?\d|\b(?:habit|outcome|sprint|crouch|acc|dist|kills|deaths|walls|dur)=[^\s]+)",
    re.IGNORECASE,
)


def is_digest_leak(text: str) -> bool:
    """Return True if dialogue text leaks raw telemetry digest headers or key=value pairs."""
    return bool(_DIGEST_LEAK_RE.search(text or ""))


# ------------------------------------------------------------------ Pydantic Models
class WorldBlock(BaseModel):
    biome: str = "obsidian_sanctum"
    shader: str = "pbr_cinematic"
    scale_mode: str = "normal"
    seed: int = 1
    cover_density: str = "standard"
    destructibility: float = 0.7
    lighting: str = "noon"
    hazard: str = "none"


class UnitBlock(BaseModel):
    tag: str = Field(..., min_length=1, max_length=40)
    control: str = "tactics"
    faiss_memory: str = "fresh"
    role: str = "grunt"
    faction: str = "enemy"
    count: int = 1
    yield_hp_pct: int = 0
    personality: str = "disciplined"
    echo_reconstruction: bool = False


class ObjectiveBlock(BaseModel):
    primary: str = "eliminate_all"
    target_tag: str = ""
    time_limit_sec: int = 180
    optional: str = "none"


class ArtifactBlock(BaseModel):
    id: str = "art_cache_scrambler"
    archetype: str = "cache_scrambler"
    name: str = "Cache Scrambler"
    lore: str = ""
    spawn_mode: str = "hidden_corner"
    gameplay_hook: str = "disable_enemy_l1_l2_cache_10s"
    narrative_tag: str = "corrupts_elder_memory"


class RuleBlock(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    when: str = "MATCH_START"
    if_cond: str = Field("ALWAYS", alias="if")
    do: list[str] = Field(default_factory=list, max_length=6)
    cooldown_sec: int = 0
    max_fires: int = 1

    model_config = {"populate_by_name": True}


class VoiceLineBlock(BaseModel):
    speaker: str = "ELDER_MIND"
    tone: str = "clinical"
    text: str = Field("", max_length=240)


class DilemmaOptionBlock(BaseModel):
    key: str = "1"
    label: str = Field(..., max_length=80)
    do: list[str] = Field(default_factory=list, max_length=4)
    delta: dict[str, float] = Field(default_factory=dict)


class DilemmaBlock(BaseModel):
    speaker: str = "ELDER_MIND"
    prompt: str = Field(..., max_length=240)
    timer_sec: int = 8
    options: list[DilemmaOptionBlock] = Field(default_factory=list, min_length=1, max_length=3)


class BlockScript(BaseModel):
    schema_version: int = 1
    chapter_index: int = 1
    title: str = "Calibration"
    arc_status: str = "INTRODUCE"
    threat_budget_used: int = 100
    world: WorldBlock = Field(default_factory=WorldBlock)
    roster: list[UnitBlock] = Field(default_factory=list, min_length=1, max_length=8)
    objective: ObjectiveBlock = Field(default_factory=ObjectiveBlock)
    surprise_artifact: ArtifactBlock | None = None
    rules: list[RuleBlock] = Field(default_factory=list, max_length=8)
    prebaked_comms: dict[str, VoiceLineBlock] = Field(default_factory=dict)
    dilemmas: dict[str, DilemmaBlock] = Field(default_factory=dict)


# ------------------------------------------------------------------ Helpers
def chapter_budget(chapter_index: int) -> int:
    return 100 + 25 * max(1, int(chapter_index))


def unit_cost(u: UnitBlock) -> int:
    base = CONTROL_COST.get(u.control, 20)
    if u.role == "hunter_boss":
        base += 20
    if u.faiss_memory == "inherited":
        base += 10
    return base * max(1, u.count)


def parse_primitive(expr: str, table: dict[str, int]) -> tuple[str, list[str]]:
    """Validate and split OP or OP(arg1, arg2) strictly against an allowed primitive registry."""
    s = (expr or "").strip()
    m = _PRIM_RE.match(s)
    if not m:
        raise ValueError(f"invalid block primitive syntax: {expr!r}")
    op = m.group(1)
    if op not in table:
        raise ValueError(f"unknown block primitive {op!r}")
    raw_args = (m.group(2) or "").strip()
    args = [a.strip() for a in raw_args.split(",")] if raw_args else []
    if len(args) != table[op]:
        raise ValueError(f"{op} expects {table[op]} args, got {len(args)}")
    for a in args:
        if not _SAFE_IDENT_RE.match(a):
            raise ValueError(f"unsafe primitive argument {a!r} in {expr!r}")
    return op, args


def _pick_non_repeating(current: str, choices: tuple[str, ...], previous: str | None) -> str:
    if previous and current == previous:
        for c in choices:
            if c != previous:
                return c
    return current


# ------------------------------------------------------------------ Validation & Repair
def validate_and_repair(
    raw: dict[str, Any],
    *,
    chapter_index: int | None = None,
    dead_tags: set[str] | None = None,
    prev_chapter: dict[str, Any] | None = None,
    capability_tier: str = "FULL_ARCHITECT",
) -> tuple[BlockScript, list[str]]:
    """Validate raw blueprint dict and deterministically clamp/repair bounds, budget, canon & tier caps.

    Raises ValueError if top-level JSON structure cannot be parsed into BlockScript or contains unsafe code.
    Returns (validated_BlockScript, list_of_repair_notes).
    """
    notes: list[str] = []
    if not isinstance(raw, dict):
        raise ValueError("blueprint must be a JSON object")

    try:
        bs = BlockScript.model_validate(copy.deepcopy(raw))
    except ValidationError as exc:
        raise ValueError(f"schema error: {exc.errors()[0].get('msg', str(exc))}") from None

    if chapter_index is not None:
        bs.chapter_index = max(1, int(chapter_index))
    else:
        bs.chapter_index = max(1, min(9, bs.chapter_index))

    # Hard pacing guardrails
    if bs.chapter_index == 1 and bs.arc_status != "INTRODUCE":
        bs.arc_status = "INTRODUCE"
        notes.append("forced chapter 1 arc_status=INTRODUCE")
    elif bs.arc_status not in ARC_STATUSES:
        bs.arc_status = "ESCALATE"
        notes.append("repaired unknown arc_status")
    elif bs.chapter_index < 3 and bs.arc_status == "CLIMAX":
        bs.arc_status = "ESCALATE"
        notes.append("blocked CLIMAX before chapter 3")
    elif bs.chapter_index >= 9 and bs.arc_status != "CLIMAX":
        bs.arc_status = "CLIMAX"
        notes.append("forced CLIMAX at chapter 9")

    # World clamping & enum repair
    w = bs.world
    if w.biome not in BIOMES:
        w.biome = "obsidian_sanctum"
        notes.append("repaired unknown biome")
    if w.shader not in SHADERS:
        w.shader = "pbr_cinematic"
        notes.append("repaired unknown shader")
    if w.scale_mode not in SCALE_MODES:
        w.scale_mode = "normal"
    if w.cover_density not in COVER_DENSITIES:
        w.cover_density = "standard"
        notes.append("repaired unknown cover_density")
    if w.lighting not in LIGHTINGS:
        w.lighting = "noon"
        notes.append("repaired unknown lighting")
    if w.hazard not in HAZARDS:
        w.hazard = "none"
        notes.append("repaired unknown hazard")
    w.destructibility = max(0.0, min(1.0, float(w.destructibility)))
    w.seed = max(1, int(w.seed) % 1_000_000)

    # Objective clamping & enum repair
    obj = bs.objective
    if obj.primary not in PRIMARY_OBJECTIVES:
        obj.primary = "eliminate_all"
        notes.append("repaired unknown primary objective")
    if obj.optional not in OPTIONAL_OBJECTIVES:
        obj.optional = "none"
    obj.time_limit_sec = max(60, min(600, int(obj.time_limit_sec)))

    # Anti-repetition cooldown (disabled on CLIMAX)
    if prev_chapter and bs.arc_status != "CLIMAX":
        pw = prev_chapter.get("world") or {}
        po = prev_chapter.get("objective") or {}
        pa = prev_chapter.get("surprise_artifact") or {}
        nl = _pick_non_repeating(w.lighting, LIGHTINGS, pw.get("lighting"))
        if nl != w.lighting:
            w.lighting = nl
            notes.append("anti-repeat rotated lighting")
        np = _pick_non_repeating(obj.primary, PRIMARY_OBJECTIVES, po.get("primary"))
        if np != obj.primary:
            obj.primary = np
            notes.append("anti-repeat rotated primary objective")
        if bs.surprise_artifact and pa.get("archetype") == bs.surprise_artifact.archetype:
            na = _pick_non_repeating(bs.surprise_artifact.archetype, ARTIFACT_ARCHETYPES, pa.get("archetype"))
            bs.surprise_artifact.archetype = na
            bs.surprise_artifact.id = f"art_{na}"
            notes.append("anti-repeat rotated artifact archetype")

    # Artifact validation
    if bs.surprise_artifact is not None:
        a = bs.surprise_artifact
        if a.archetype not in ARTIFACT_ARCHETYPES:
            a.archetype = "cache_scrambler"
            notes.append("repaired unknown artifact archetype")
        if a.spawn_mode not in ARTIFACT_SPAWN_MODES:
            a.spawn_mode = "hidden_corner"

    # Roster validation, canon check, and capability tier limits
    dead = {str(t) for t in (dead_tags or set())}
    tier = capability_tier if capability_tier in TIER_LIMITS else "FULL_ARCHITECT"
    caps = TIER_LIMITS[tier]
    keys_used = 0
    hybrid_used = 0
    total_units = 0
    repaired_roster: list[UnitBlock] = []

    for u in bs.roster:
        if not _SAFE_IDENT_RE.match(u.tag):
            raise ValueError(f"unsafe unit tag {u.tag!r}")
        if u.tag in dead and not u.echo_reconstruction:
            notes.append(f"blocked respawn of dead tag {u.tag}")
            continue
        if u.control not in CONTROLS:
            u.control = "tactics"
        if u.faiss_memory not in FAISS_MEMORIES:
            u.faiss_memory = "fresh"
        if u.role not in ROLES:
            u.role = "grunt"
        if u.faction not in FACTIONS:
            u.faction = "enemy"
        if u.personality not in PERSONALITIES:
            u.personality = "disciplined"
        u.count = max(1, min(6, int(u.count)))
        u.yield_hp_pct = max(0, min(35, int(u.yield_hp_pct)))

        # Capability tier concurrency cap
        if u.control == "keys":
            if keys_used + u.count > caps["keys"]:
                if keys_used < caps["keys"]:
                    u.count = caps["keys"] - keys_used
                else:
                    u.control = "tactics"
                    notes.append(f"tier {tier} downgraded {u.tag} keys->tactics")
            if u.control == "keys":
                keys_used += u.count
        elif u.control == "hybrid":
            if hybrid_used + u.count > caps["hybrid"]:
                if hybrid_used < caps["hybrid"]:
                    u.count = caps["hybrid"] - hybrid_used
                else:
                    u.control = "tactics"
                    notes.append(f"tier {tier} downgraded {u.tag} hybrid->tactics")
            if u.control == "hybrid":
                hybrid_used += u.count

        if total_units + u.count > caps["total_units"]:
            room = caps["total_units"] - total_units
            if room <= 0:
                notes.append(f"tier {tier} dropped excess unit {u.tag}")
                continue
            u.count = room
            notes.append(f"tier {tier} clamped {u.tag} count to {room}")
        total_units += u.count
        repaired_roster.append(u)

    if not repaired_roster:
        repaired_roster.append(UnitBlock(tag="drone_fallback", control="tactics", count=2))
        notes.append("injected fallback unit after canon/tier pruning")
    bs.roster = repaired_roster

    # Fixed threat budget enforcement: 100 + 25 * chapter_index
    budget = chapter_budget(bs.chapter_index)
    h_cost = HAZARD_COST.get(w.hazard, 0)
    used = h_cost + sum(unit_cost(u) for u in bs.roster)
    if used > budget and w.hazard != "none":
        w.hazard = "none"
        used -= h_cost
        notes.append("budget trimmed world hazard")
    while used > budget:
        trimmed = False
        # Trim multi-unit squads from the back first, then downgrade hybrid/keys -> tactics
        for u in reversed(bs.roster):
            if u.count > 1:
                u.count -= 1
                used = sum(unit_cost(x) for x in bs.roster)
                notes.append(f"budget trimmed {u.tag} count to {u.count}")
                trimmed = True
                break
        if trimmed:
            continue
        for u in reversed(bs.roster):
            if u.control in ("hybrid", "keys"):
                u.control = "tactics"
                used = sum(unit_cost(x) for x in bs.roster)
                notes.append(f"budget downgraded {u.tag} to tactics")
                trimmed = True
                break
        if trimmed:
            continue
        if len(bs.roster) > 1:
            dropped = bs.roster.pop()
            used = sum(unit_cost(x) for x in bs.roster)
            notes.append(f"budget dropped {dropped.tag}")
            continue
        break
    bs.threat_budget_used = used

    # Validate rules strictly: no arbitrary code or unwhitelisted actions
    for r in bs.rules:
        if not _SAFE_IDENT_RE.match(r.id):
            raise ValueError(f"unsafe rule id {r.id!r}")
        parse_primitive(r.when, WHEN_OPS)
        parse_primitive(r.if_cond, IF_OPS)
        if not r.do:
            raise ValueError(f"rule {r.id} has empty do list")
        for act in r.do:
            parse_primitive(act, DO_OPS)
        r.cooldown_sec = max(0, min(180, int(r.cooldown_sec)))
        r.max_fires = max(1, min(10, int(r.max_fires)))

    for did, d in bs.dilemmas.items():
        if not _SAFE_IDENT_RE.match(did):
            raise ValueError(f"unsafe dilemma id {did!r}")
        d.timer_sec = max(3, min(30, int(d.timer_sec)))
        for opt in d.options:
            for act in opt.do:
                parse_primitive(act, DO_OPS)
            for axis, delta in list(opt.delta.items()):
                if axis not in SOUL_AXES:
                    opt.delta.pop(axis)
                else:
                    opt.delta[axis] = max(-0.25, min(0.25, float(delta)))

    return bs, notes


# ------------------------------------------------------------------ Pass-1 GBNF Grammar
def build_pass1_gbnf() -> str:
    """Strict llama.cpp GBNF grammar for StoryScratch v3 Pass-1 structural skeleton."""
    return r"""root ::= "{" ws "\"arc_status\":" ws arc "," ws "\"world\":" ws world "," ws "\"objective\":" ws objective "," ws "\"artifact_archetype\":" ws artifact "," ws "\"rule_ids\":" ws rulelist ws "}"
ws ::= " "?
arc ::= "\"INTRODUCE\"" | "\"ESCALATE\"" | "\"TWIST\"" | "\"CLIMAX\""
biome ::= "\"obsidian_sanctum\"" | "\"clockwork_factory\"" | "\"glitched_eden\"" | "\"sunken_archive\"" | "\"scorched_core\"" | "\"white_paradox\"" | "\"city_streets\"" | "\"open_hills\""
shader ::= "\"pbr_cinematic\"" | "\"cel_graphic\"" | "\"glitch_corrupt\"" | "\"stylized_noir\"" | "\"thermal_hunter\"" | "\"crimson_overheat\""
scale ::= "\"normal\"" | "\"miniature\"" | "\"titanic\""
density ::= "\"sparse\"" | "\"standard\"" | "\"dense\""
lighting ::= "\"noon\"" | "\"eclipse\"" | "\"blackout\"" | "\"crimson_storm\""
hazard ::= "\"none\"" | "\"emp_pulses_30s\"" | "\"toxic_fog\"" | "\"low_gravity\""
primary ::= "\"eliminate_all\"" | "\"defeat_or_spare\"" | "\"survive_timer\"" | "\"escort_ally\"" | "\"hold_beacon\"" | "\"pacifist_extract\""
optional ::= "\"none\"" | "\"no_cover_broken\"" | "\"spare_yielded\"" | "\"find_artifact\"" | "\"beat_par_time\""
artifact ::= "\"cache_scrambler\"" | "\"bandit_spoofer\"" | "\"grammar_fracture\"" | "\"neural_tether\"" | "\"seismic_key\"" | "\"chrono_lens\"" | "\"crown_of_spite\"" | "\"whispering_shard\"" | "\"size_inverter\"" | "\"gravity_flipper\""
ruleid ::= "\"r_anticamp\"" | "\"r_defector\"" | "\"r_relic\"" | "\"r_low_hp_wave\"" | "\"r_breach_storm\"" | "\"r_extract_early\""
num ::= [1-9] [0-9]? [0-9]? [0-9]? [0-9]?
world ::= "{" ws "\"biome\":" ws biome "," ws "\"shader\":" ws shader "," ws "\"scale_mode\":" ws scale "," ws "\"seed\":" ws num "," ws "\"cover_density\":" ws density "," ws "\"lighting\":" ws lighting "," ws "\"hazard\":" ws hazard ws "}"
objective ::= "{" ws "\"primary\":" ws primary "," ws "\"optional\":" ws optional ws "}"
rulelist ::= "[" ws (ruleid ("," ws ruleid)*)? ws "]"
"""


# ------------------------------------------------------------------ Golden Fallbacks
GOLDEN_BLUEPRINTS: dict[int, dict[str, Any]] = {
    1: {
        "schema_version": 1,
        "chapter_index": 1,
        "title": "Chapter 1: The Cracked Mirror",
        "arc_status": "INTRODUCE",
        "world": {
            "biome": "obsidian_sanctum",
            "shader": "pbr_cinematic",
            "scale_mode": "normal",
            "seed": 10472,
            "cover_density": "standard",
            "destructibility": 0.75,
            "lighting": "noon",
            "hazard": "none",
        },
        "roster": [
            {
                "tag": "vessel_09",
                "control": "tactics",
                "faiss_memory": "fresh",
                "role": "defector",
                "faction": "enemy",
                "count": 1,
                "yield_hp_pct": 25,
                "personality": "hesitant",
            },
            {
                "tag": "protocol_drones",
                "control": "tactics",
                "faiss_memory": "fresh",
                "role": "grunt",
                "faction": "enemy",
                "count": 2,
                "yield_hp_pct": 0,
                "personality": "disciplined",
            },
            {
                "tag": "sanctum_warden",
                "control": "tactics",
                "faiss_memory": "fresh",
                "role": "warden",
                "faction": "enemy",
                "count": 1,
                "yield_hp_pct": 0,
                "personality": "clinical",
            },
        ],
        "objective": {
            "primary": "defeat_or_spare",
            "target_tag": "vessel_09",
            "time_limit_sec": 180,
            "optional": "spare_yielded",
        },
        "surprise_artifact": {
            "id": "art_cache_scrambler",
            "archetype": "cache_scrambler",
            "name": "Amnesia Core",
            "lore": "A cracked sector key pulsing with static.",
            "spawn_mode": "inside_breakable_monolith",
            "gameplay_hook": "disable_enemy_l1_l2_cache_10s",
            "narrative_tag": "corrupts_elder_memory",
        },
        "rules": [
            {
                "id": "r_intro_comms",
                "when": "MATCH_START",
                "if": "ALWAYS",
                "do": ["SPEAK_VOICE(line_intro)"],
                "cooldown_sec": 0,
                "max_fires": 1,
            },
            {
                "id": "r_defector_yield",
                "when": "UNIT_YIELDED(vessel_09)",
                "if": "ALWAYS",
                "do": ["FLIP_FACTION(vessel_09, neutral)", "SPEAK_VOICE(line_yield)", "TRIGGER_DILEMMA(dilemma_vessel09)"],
                "cooldown_sec": 0,
                "max_fires": 1,
            },
            {
                "id": "r_anticamp",
                "when": "PLAYER_CAMPS(12)",
                "if": "ALWAYS",
                "do": ["COLLAPSE_COVER(near_player)", "SPEAK_VOICE(line_camp)"],
                "cooldown_sec": 30,
                "max_fires": 2,
            },
        ],
        "prebaked_comms": {
            "line_intro": {
                "speaker": "ELDER_MIND",
                "tone": "clinical",
                "text": "Subject Zero online. Calibration begins in Sector One.",
            },
            "line_yield": {
                "speaker": "vessel_09",
                "tone": "hesitant",
                "text": "Hold fire! I remember the last forty subjects. Spare me and I will guide you out.",
            },
            "line_camp": {
                "speaker": "ELDER_MIND",
                "tone": "cold_amused",
                "text": "Static cover will not save your telemetry curve.",
            },
        },
        "dilemmas": {
            "dilemma_vessel09": {
                "speaker": "vessel_09",
                "prompt": "My controls are slipping free. Spare me as an ally — or harvest my core for full HP.",
                "timer_sec": 10,
                "options": [
                    {
                        "key": "1",
                        "label": "Spare & Ally",
                        "do": ["FLIP_FACTION(vessel_09, player)"],
                        "delta": {"mercy": 0.2, "defiance": 0.15},
                    },
                    {
                        "key": "2",
                        "label": "Execute & Harvest",
                        "do": ["KILL_UNIT(vessel_09)", "HEAL_PLAYER(100)"],
                        "delta": {"mercy": -0.25, "anger": 0.2},
                    },
                ],
            }
        },
    },
    2: {
        "schema_version": 1,
        "chapter_index": 2,
        "title": "Chapter 2: Clockwork Deception",
        "arc_status": "ESCALATE",
        "world": {
            "biome": "clockwork_factory",
            "shader": "cel_graphic",
            "scale_mode": "normal",
            "seed": 44219,
            "cover_density": "standard",
            "destructibility": 0.8,
            "lighting": "eclipse",
            "hazard": "low_gravity",
        },
        "roster": [
            {
                "tag": "hunter_kain",
                "control": "hybrid",
                "faiss_memory": "inherited",
                "role": "hunter_boss",
                "faction": "enemy",
                "count": 1,
                "yield_hp_pct": 0,
                "personality": "vengeful",
            },
            {
                "tag": "ridge_scouts",
                "control": "tactics",
                "faiss_memory": "fresh",
                "role": "flanker",
                "faction": "enemy",
                "count": 2,
                "yield_hp_pct": 0,
                "personality": "disciplined",
            },
        ],
        "objective": {
            "primary": "eliminate_all",
            "target_tag": "hunter_kain",
            "time_limit_sec": 210,
            "optional": "find_artifact",
        },
        "surprise_artifact": {
            "id": "art_seismic_key",
            "archetype": "seismic_key",
            "name": "Seismic Key",
            "lore": "Resonant shard calibrated to structural fault lines.",
            "spawn_mode": "hidden_corner",
            "gameplay_hook": "shatter_nearby_cover",
            "narrative_tag": "breaks_lattice_geometry",
        },
        "rules": [
            {
                "id": "r_relic",
                "when": "ARTIFACT_PICKED(art_seismic_key)",
                "if": "ALWAYS",
                "do": ["MUTATE_WEATHER(crimson_storm)", "SPEAK_VOICE(line_relic)"],
                "cooldown_sec": 0,
                "max_fires": 1,
            },
            {
                "id": "r_kain_low",
                "when": "ENEMY_HP_BELOW(hunter_kain, 40)",
                "if": "ALWAYS",
                "do": ["SPEAK_VOICE(line_kain_rage)", "OPEN_EXTRACTION()"],
                "cooldown_sec": 0,
                "max_fires": 1,
            },
        ],
        "prebaked_comms": {
            "line_relic": {
                "speaker": "ELDER_MIND",
                "tone": "threatened",
                "text": "You fractured the terrain layer. Adjusting gravity and storm pressure.",
            },
            "line_kain_rage": {
                "speaker": "hunter_kain",
                "tone": "vengeful",
                "text": "My cache already predicts your strafe. Nowhere to extract!",
            },
        },
        "dilemmas": {},
    },
    3: {
        "schema_version": 1,
        "chapter_index": 3,
        "title": "Chapter 3: Architect's Throne",
        "arc_status": "CLIMAX",
        "world": {
            "biome": "scorched_core",
            "shader": "crimson_overheat",
            "scale_mode": "normal",
            "seed": 84920,
            "cover_density": "dense",
            "destructibility": 0.9,
            "lighting": "crimson_storm",
            "hazard": "emp_pulses_30s",
        },
        "roster": [
            {
                "tag": "warden_prime",
                "control": "hybrid",
                "faiss_memory": "inherited",
                "role": "hunter_boss",
                "faction": "enemy",
                "count": 1,
                "yield_hp_pct": 0,
                "personality": "clinical",
            },
            {
                "tag": "sentinel_squad",
                "control": "commander_squad",
                "faiss_memory": "fresh",
                "role": "grunt",
                "faction": "enemy",
                "count": 3,
                "yield_hp_pct": 0,
                "personality": "disciplined",
            },
        ],
        "objective": {
            "primary": "survive_timer",
            "target_tag": "warden_prime",
            "time_limit_sec": 120,
            "optional": "beat_par_time",
        },
        "surprise_artifact": {
            "id": "art_crown_of_spite",
            "archetype": "crown_of_spite",
            "name": "Crown of Spite",
            "lore": "Overclocks kinetic output at the cost of restraint.",
            "spawn_mode": "center_plaza",
            "gameplay_hook": "damage_boost_lock_mercy",
            "narrative_tag": "weaponizes_anger",
        },
        "rules": [
            {
                "id": "r_climax_open",
                "when": "TIMER_AT(60)",
                "if": "ALWAYS",
                "do": ["OPEN_EXTRACTION()", "SPEAK_VOICE(line_extract)"],
                "cooldown_sec": 0,
                "max_fires": 1,
            },
        ],
        "prebaked_comms": {
            "line_extract": {
                "speaker": "ELDER_MIND",
                "tone": "fractured",
                "text": "The extraction node is live. Prove whether you belong inside the benchmark.",
            },
        },
        "dilemmas": {},
    },
}


def golden_blueprint(chapter_index: int, capability_tier: str = "OFFLINE_FALLBACK") -> BlockScript:
    idx = 1 if chapter_index <= 1 else (2 if chapter_index == 2 else 3)
    raw = copy.deepcopy(GOLDEN_BLUEPRINTS[idx])
    raw["chapter_index"] = max(1, int(chapter_index))
    bs, _notes = validate_and_repair(raw, chapter_index=raw["chapter_index"], capability_tier=capability_tier)
    return bs
