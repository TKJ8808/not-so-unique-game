# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-a6f2c2f96e18f8aa9fdb
"""Commander callouts when no language model writes them (playbook orders, browser bots).

Each plan has its own lines, and there are lines about the player's style once the commander
has read it. A line is not used again until every other line of its group has been used, and
never twice in a row, so a long session does not sound like a loop. Pure Python (the browser
build uses it too).
"""
from __future__ import annotations

import random

PLAN_LINES = {
    "AMBUSH_CHOKE": [
        "Hold the choke. Let them walk right into it.",
        "Every lane is covered. Nobody gets through clean.",
        "Stay quiet and wait for the shot.",
        "They have to come through here sooner or later.",
        "Patience. The narrow ground belongs to us.",
        "Eyes on the gap. Fire when they commit.",
    ],
    "PINCER_PUSH": [
        "Two groups, two sides. Close the jaws.",
        "Go wide on both flanks and squeeze.",
        "Make them choose which way to look.",
        "Push from both sides. Leave no way out.",
        "Box them in and take the middle.",
        "They can only watch one side at a time.",
    ],
    "SUPPRESS_ADVANCE": [
        "Keep their head down while we move up.",
        "Cover fire! Advance under it.",
        "Pin them in place, then close the gap.",
        "Lay it on thick and move on my mark.",
        "Short bursts, steady steps. Take the ground.",
        "Suppress that corner and walk them back.",
    ],
    "COLLAPSE_RUSH": [
        "Everyone in, right now!",
        "No more waiting. Collapse on them!",
        "All units, full push!",
        "Rush them before they reload!",
        "Close the distance and overwhelm them.",
        "Now! Hit them with everything!",
    ],
    "BAIT_AND_PUNISH": [
        "Show them a target. Punish the chase.",
        "Let them think they're winning.",
        "Bait out the push, then hit from cover.",
        "One of us draws fire, the rest make them pay.",
        "Lure them out of position.",
        "Look weak. Strike hard.",
    ],
    "ZONE_DENIAL": [
        "Lock down the pickups and starve them out.",
        "This ground is ours. Hold it.",
        "Nobody touches the supplies.",
        "Control the zones and make them come to us.",
        "Deny the health packs. Let them run dry.",
        "Hold the center. Make them pay to enter.",
    ],
    "SPREAD_HUNT": [
        "Spread out and find them.",
        "Sweep the area. Call it the second you see them.",
        "Wide net. They can't hide forever.",
        "Check every corner and report contact.",
        "Split up and hunt them down.",
        "Quiet sweep. Whoever spots them, holds them.",
    ],
    "PRESSURE_RELIEF": [
        "Fall back and regroup. We go again soon.",
        "Ease off. Let them think it's over.",
        "Pull back, patch up, reset.",
        "Give them room. We'll be back.",
        "Regroup on me and catch your breath.",
        "Back off for now. The next push is ours.",
    ],
}
STYLE_LINES = {
    "RUSHER": ["They love to charge in. Make them regret it.", "Here they come again, guns first.",
               "A rusher. Set the trap and wait.", "All speed, no patience. Use it."],
    "CAMPER": ["They're dug in. Flush them out.", "Still sitting in that corner? We see you.",
               "A camper. Work around their sightline.", "They won't come to us, so we go to them."],
    "FLANKER": ["Watch the sides, they like to sneak around.", "A flanker. Cover the back door.",
                "They'll try to come around. Be ready.", "Check your flanks. They never come straight."],
    "LONG_RANGE": ["They want distance. Take it away.", "A sniper. Use the cover and close in.",
                   "Stay out of their long lanes.", "Get close and they'll fold."],
    "PANICKER": ["They're rattled. Keep up the pressure.", "Look at them scramble. Don't let up.",
                 "Push hard while they're shaken.", "They spook easily. Make some noise."],
    "METHODICAL": ["Careful player. Break their rhythm.", "They plan every step. Surprise them.",
                   "Slow and steady, huh? Change the tempo.", "They're calculating. Don't be predictable."],
}
GENERIC = ["Stay sharp. Adjusting the plan.", "New orders. Move.", "Reset and go again.", "Keep it tight, squad."]


class Chatter:
    def __init__(self, seed: int | None = None, style_share: float = 0.35):
        self.rng = random.Random(seed)
        self.style_share = style_share
        self.used: dict[str, set] = {}
        self.last = ""

    def line(self, plan: str | None, archetype: str | None = None) -> str:
        if archetype in STYLE_LINES and self.rng.random() < self.style_share:
            key, bank = f"style:{archetype}", STYLE_LINES[archetype]
        else:
            key, bank = f"plan:{plan}", PLAN_LINES.get(plan or "", GENERIC)
        used = self.used.setdefault(key, set())
        fresh = [s for s in bank if s not in used and s != self.last]
        if not fresh:                      # every line of this group was used: start over
            used.clear()
            fresh = [s for s in bank if s != self.last] or list(bank)
        s = self.rng.choice(fresh)
        used.add(s)
        self.last = s
        return s
