# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-5084d71386e7cc94415b
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
import pytest

from brain.story.blocks import (
    GOLDEN_BLUEPRINTS,
    build_pass1_gbnf,
    chapter_budget,
    golden_blueprint,
    validate_and_repair,
)


def test_golden_blueprints_validate_cleanly():
    for ch in (1, 2, 3):
        bs = golden_blueprint(ch, capability_tier="FULL_ARCHITECT")
        assert bs.chapter_index == ch
        assert bs.threat_budget_used <= chapter_budget(ch)
        assert bs.roster


def test_malformed_or_injected_primitives_rejected():
    bad = dict(GOLDEN_BLUEPRINTS[1])
    bad["rules"] = [
        {"id": "r_bad", "when": "MATCH_START", "if": "ALWAYS", "do": ["__import__('os').system('calc')"]}
    ]
    with pytest.raises(ValueError):
        validate_and_repair(bad)

    bad_arg = dict(GOLDEN_BLUEPRINTS[1])
    bad_arg["rules"] = [
        {"id": "r_arg", "when": "UNIT_YIELDED(foo; rm -rf /)", "if": "ALWAYS", "do": ["OPEN_EXTRACTION()"]}
    ]
    with pytest.raises(ValueError):
        validate_and_repair(bad_arg)


def test_threat_budget_and_tiny_cpu_caps_enforced():
    bloated = {
        "schema_version": 1,
        "chapter_index": 1,
        "title": "Overbudget",
        "arc_status": "CLIMAX",  # blocked before chapter 3 -> becomes INTRODUCE for ch1
        "world": {"biome": "city_streets", "seed": 42, "cover_density": "standard", "destructibility": 2.5, "lighting": "noon", "hazard": "toxic_fog"},
        "roster": [
            {"tag": "boss_a", "control": "hybrid", "faiss_memory": "inherited", "role": "hunter_boss", "faction": "enemy", "count": 2, "yield_hp_pct": 80},
            {"tag": "elite_b", "control": "keys", "role": "flanker", "faction": "enemy", "count": 3},
        ],
        "objective": {"primary": "eliminate_all", "time_limit_sec": 9999},
        "rules": [],
    }
    bs, notes = validate_and_repair(bloated, chapter_index=1, capability_tier="TINY_CPU")
    assert bs.arc_status == "INTRODUCE"
    assert bs.world.destructibility == 1.0
    assert bs.objective.time_limit_sec == 600
    assert bs.threat_budget_used <= chapter_budget(1)
    keys_count = sum(u.count for u in bs.roster if u.control == "keys")
    hybrid_count = sum(u.count for u in bs.roster if u.control == "hybrid")
    assert keys_count <= 1
    assert hybrid_count <= 1
    assert all(u.yield_hp_pct <= 35 for u in bs.roster)
    assert notes


def test_dead_tags_banned_unless_echo_reconstruction():
    bp = {
        "schema_version": 1,
        "chapter_index": 4,
        "arc_status": "ESCALATE",
        "world": {"biome": "open_hills", "seed": 7},
        "roster": [
            {"tag": "vessel_09", "control": "tactics", "faction": "enemy", "count": 1},
            {"tag": "hunter_kain", "control": "tactics", "faction": "enemy", "count": 1, "echo_reconstruction": True},
        ],
        "objective": {"primary": "eliminate_all", "time_limit_sec": 180},
        "rules": [],
    }
    bs, notes = validate_and_repair(bp, chapter_index=4, dead_tags={"vessel_09", "hunter_kain"})
    tags = {u.tag for u in bs.roster}
    assert "vessel_09" not in tags
    assert "hunter_kain" in tags
    assert any("vessel_09" in n for n in notes)


def test_anti_repetition_rotates_lighting_objective_and_artifact():
    prev = {
        "world": {"lighting": "crimson_storm"},
        "objective": {"primary": "eliminate_all"},
        "surprise_artifact": {"archetype": "cache_scrambler"},
    }
    bp = {
        "schema_version": 1,
        "chapter_index": 3,
        "arc_status": "ESCALATE",
        "world": {"biome": "city_streets", "seed": 11, "lighting": "crimson_storm"},
        "roster": [{"tag": "grunt_1", "control": "tactics", "faction": "enemy", "count": 2}],
        "objective": {"primary": "eliminate_all", "time_limit_sec": 180},
        "surprise_artifact": {"id": "art_cache_scrambler", "archetype": "cache_scrambler", "name": "Amnesia Core"},
        "rules": [],
    }
    bs, notes = validate_and_repair(bp, chapter_index=3, prev_chapter=prev)
    assert bs.world.lighting != "crimson_storm"
    assert bs.objective.primary != "eliminate_all"
    assert bs.surprise_artifact.archetype != "cache_scrambler"
    assert len(notes) >= 3


def test_pass1_gbnf_contains_expected_rules():
    g = build_pass1_gbnf()
    assert "root ::=" in g
    assert "INTRODUCE" in g
    assert "obsidian_sanctum" in g
    assert "clockwork_factory" in g
    assert "cel_graphic" in g
    assert "size_inverter" in g


def test_six_biomes_and_shaders_validate_and_repair():
    bp = {
        "schema_version": 1,
        "chapter_index": 2,
        "arc_status": "ESCALATE",
        "world": {"biome": "sunken_archive", "shader": "stylized_noir", "scale_mode": "miniature", "seed": 55},
        "roster": [{"tag": "kain", "control": "hybrid", "faction": "enemy", "count": 1}],
        "objective": {"primary": "eliminate_all", "time_limit_sec": 180},
        "rules": [],
    }
    bs, _ = validate_and_repair(bp, chapter_index=2)
    assert bs.world.biome == "sunken_archive"
    assert bs.world.shader == "stylized_noir"
    assert bs.world.scale_mode == "miniature"
