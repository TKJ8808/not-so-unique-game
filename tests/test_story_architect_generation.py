# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-b4d1853b54f8670663f9
import json

from brain.story.architect import generate_next_chapter
from brain.story.state import CampaignState


class RecordingEngine:
    def __init__(self):
        self.calls = []

    def info(self):
        return {"provider": "openai", "model": "recording-test"}

    def chat(self, system, user, schema=None):
        self.calls.append((system, user, schema))
        if len(self.calls) == 1:
            return json.dumps({
                "arc_status": "TWIST",
                "world": {
                    "biome": "city_streets",
                    "shader": "glitch_corrupt",
                    "scale_mode": "miniature",
                    "seed": 2233,
                    "cover_density": "dense",
                    "lighting": "eclipse",
                    "hazard": "none",
                },
                "objective": {"primary": "eliminate_all", "optional": "none"},
                "artifact_archetype": "whispering_shard",
                "rule_ids": [],
            })
        line_ids = schema["properties"]["lines"]["properties"]
        return json.dumps({
            "title": "The Quiet Signal",
            "lines": {line_id: "The Lattice remembers what you choose." for line_id in line_ids},
            "dilemma_prompt": "",
        })


def test_chapter_one_uses_structured_architect_without_discarding_its_story():
    state = CampaignState(campaign_id="chapter-one-test", last_digest="COMBAT habit=rusher sprint=70%")
    engine = RecordingEngine()

    blueprint, trace = generate_next_chapter(state, engine=engine)

    assert len(engine.calls) == 2
    assert all(call[2] is not None for call in engine.calls)
    assert engine.calls[0][2]["properties"]["world"]["properties"]["scale_mode"]["enum"]
    assert "COMBAT habit=rusher" not in engine.calls[1][1]
    assert blueprint.world.biome == "city_streets"
    assert blueprint.world.scale_mode == "miniature"
    assert blueprint.objective.primary == "defeat_or_spare"
    assert any(unit.tag == "vessel_09" for unit in blueprint.roster)
    assert "dilemma_vessel09" in blueprint.dilemmas
    assert trace["pass1_ok"] and trace["pass2_ok"]
