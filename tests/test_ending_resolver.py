# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-253d16ff2b8d2dd5040d
# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain.
from brain.story.state import CampaignState, resolve_ending


def _state_with(soul=None, allies=None, dead=None, artifacts=None) -> CampaignState:
    st = CampaignState(campaign_id="test_end")
    st.chapter_index = 4
    if soul:
        st.soul.update(soul)
    st.allied_tags = list(allies or [])
    st.dead_tags = list(dead or [])
    st.artifacts_owned = list(artifacts or [])
    return st


def test_all_six_endings_and_canon_integrity():
    # 1. Symbiosis
    e1 = resolve_ending(_state_with(soul={"mercy": 0.4, "composure": 0.35}))
    assert e1["ending_id"] == "symbiosis"

    # 2. Scorched Revenge
    e2 = resolve_ending(_state_with(soul={"anger": 0.45, "revenge": 0.4}))
    assert e2["ending_id"] == "scorched_revenge"

    # 3. Liberation of the Vessels (requires non-dead ally)
    e3 = resolve_ending(_state_with(soul={"mercy": 0.3, "defiance": 0.3}, allies=["vessel_09"]))
    assert e3["ending_id"] == "liberation_of_vessels"
    assert "vessel_09" in e3["alive_allies"]

    # Dead ally must NOT unlock liberation_of_vessels or appear alive
    e3_dead = resolve_ending(_state_with(soul={"mercy": 0.3, "defiance": 0.3}, allies=["vessel_09"], dead=["vessel_09"]))
    assert e3_dead["ending_id"] != "liberation_of_vessels"
    assert "vessel_09" not in e3_dead["alive_allies"]

    # 4. Eternal Benchmark
    e4 = resolve_ending(_state_with(soul={"composure": 0.5, "defiance": -0.1}))
    assert e4["ending_id"] == "eternal_benchmark"

    # 5. System Fracture (Curiosity + 3 artifacts)
    e5 = resolve_ending(_state_with(soul={"curiosity": 0.4}, artifacts=["a1", "a2", "a3"]))
    assert e5["ending_id"] == "system_fracture"

    # 6. Bitter Truce (Fallback)
    e6 = resolve_ending(_state_with())
    assert e6["ending_id"] == "bitter_truce"
