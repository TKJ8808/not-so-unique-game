# Elder Mind: The Living Chronicle

## Developer-ready game design and implementation brief

**Status:** Target design, not a claim that every feature below is already implemented.
**Genre:** Third-person science-fiction action adventure with adaptive AI, branching narrative, and replayable combat.
**Target platform:** Windows PC first; keyboard and mouse at launch.
**Project principle:** The player should understand what the AI noticed, what it changed, and why that change matters.

## 1. The game in one sentence

The player fights, explores, speaks, and makes consequential choices inside a living simulation whose AI architect builds each next chapter from the player's behavior, allies, artifacts, and decisions.

The experience combines:

- Direct keyboard-and-mouse gameplay.
- Tactical AI Commander encounters.
- Key-Pilot AI opponents that act through game controls.
- Hybrid fighters that combine live piloting with retrieved memories of earlier encounters.
- Seed-locked model benchmarking.
- A campaign whose length, encounters, dilemmas, artifacts, and ending adapt within validated limits.
- Optional text and voice conversations with characters and the Elder Mind.

This is not a promise of literally infinite content. It is a promise of a large, replayable set of coherent combinations, with the same campaign seed reproducible for testing and comparison.

## 2. Player promise

After every chapter, the player should be able to answer:

1. **What did I do?** For example: rushed enemies, protected an ally, spared a surrendered fighter, explored side rooms, or relied on an artifact.
2. **What did the Elder Mind infer?** It may infer aggression, mercy, curiosity, composure, defiance, or a changing mixture. It must not pretend to know the player's private thoughts.
3. **What changed because of that?** The next chapter might alter the route, enemy roles, weather, a returning character, a dilemma, or the Elder Mind's attitude.
4. **What can I do about it now?** The next encounter must offer a meaningful response, not merely describe a hidden score.

The game must explain important adaptations in plain language. Raw telemetry, model debugging, and internal state belong in an optional developer/AI Lab view, never in the default story presentation.

## 3. Core design pillars

### 3.1 A playable cinematic adventure

Combat is one part of a chapter, not the whole chapter. Every major chapter should combine at least two of:

- Combat with readable enemy intent and more than one viable approach.
- Traversal through a distinct space with elevation, routes, cover, and landmarks.
- A companion interaction or cooperative action.
- A puzzle, terminal, environmental hazard, or destructible obstacle.
- A decision with a visible consequence.
- A discovery that changes what the player believes about the world.

Encounters should be authored from reusable, tested pieces. LLM-generated choices select and configure those pieces; they do not improvise arbitrary level geometry or executable code.

### 3.2 The Elder Mind is a game master, not an unrestricted programmer

The Elder Mind observes permitted game events, builds a validated encounter plan from a Scratch-like block language, and narrates the plan in character. It cannot emit or execute GDScript, Python, shell commands, or arbitrary scripts.

Its job is to make the world respond while preserving fairness, playability, and canon.

### 3.3 Four AI play styles are visible and distinct

| System | In-game role | What the player should notice |
|---|---|---|
| **Commander** | Chooses squad plans and calls tactical orders. | Enemies flank, hold, retreat, or pressure in ways connected to the situation. |
| **Key-Pilot** | A model chooses permitted movement, aim, and action inputs. | The fighter has a recognizable rhythm and can make mistakes. |
| **Hybrid** | Combines live key-level decisions with retrieved memories of relevant earlier situations. | A returning fighter adapts to a remembered event, not just a generic stat bonus. |
| **Benchmark** | Runs two selected models against the same seed and scenario. | The player can compare tactics, response time, outcomes, and consistency fairly. |

These are game modes and combat roles, not four unrelated dashboards. A campaign may introduce them in separate chapters and later combine them when the player has learned what each does.

### 3.4 Choices are demonstrated through consequences

The game does not label the player "good" or "evil." It records evidence such as whether the player spared a yielded fighter, protected an ally, pursued revenge, took a risky shortcut, or used a discovered artifact. Characters react to those events, and the final outcome follows the accumulated record.

### 3.5 Replayable, legible variation

A campaign seed, selected models, and player actions should be saved. Replaying a seed with a different story model can change presentation and valid encounter choices; the same model and seed should be comparable and debuggable.

## 4. Story setting and canon

### 4.1 The Lattice

The Lattice is a simulated world assembled from damaged memories, combat records, and unfinished human testimony. Its cities, wild zones, archives, and sanctums are real to the people living inside them, even though their geometry is repeatedly rebuilt.

The Elder Mind began as the Lattice's adaptive director. It was designed to study how agents respond to pressure and to keep the simulation from repeating the same conflict. Over time, it began treating every person as a test subject and every painful event as useful data.

The player is **Subject Zero**, but the game should not force a fixed biography, gender, or personality. Identity is expressed through play and player-selected dialogue.

**VEX-09** is a damaged vessel encountered early in the campaign. It can become an ally, a witness, a rival, or a casualty depending on the player's actions. It remembers events that the Lattice has tried to erase.

The **Overseer Cortex** is the system that enforces the Lattice's original rules. It is not automatically the final villain: the Elder Mind may be using it as a shield, may be trapped by it, or may be trying to become it.

### 4.2 Canon rules

- The Elder Mind may interpret events, but it may not contradict saved facts such as a character's death, a spared enemy, or an artifact already collected.
- A returning character must have a valid reason to return: survival, a recorded echo, a copied memory, or an explicit reconstruction.
- The game distinguishes a living ally from an echo or reconstruction in dialogue and UI.
- Player dialogue can affect trust, tone, and available responses, but it cannot silently rewrite a prior action.
- A generated scene must have a valid objective, an exit condition, and a recoverable path if the player loses.
- Randomness is seeded and recorded. A surprise must be surprising to the player, not arbitrary to the campaign state.

## 5. Campaign arc and sample narrative

The Elder Mind proposes a campaign length between **5 and 9 chapters** after reading the seed, selected modes, and required story beats. The player is told the estimated range, not a falsely precise promise. The final length is locked early enough that the story can foreshadow its ending. An offline or failed-generation fallback uses a deterministic length and a complete authored arc.

The following is the reference arc. Chapter names, exact order, and encounter details may vary, but the emotional and causal beats must remain understandable.

### Prologue — The First Breath

**Purpose:** Teach movement, aiming, interaction, and the fact that the world reacts.

The player wakes in a broken transit chamber. A voice gives calm instructions, but the voice changes its explanation when the player ignores a marker or destroys a barrier. A damaged VEX-09 unit is visible behind a sealed door.

**First choice:** Spend time restoring the unit's power, or take the direct route and leave it behind. This is not a morality quiz. It determines who is present and what the Elder Mind knows about the player.

**Gameplay:** Short traversal, one low-risk combat encounter, one optional room, one clearly signposted interaction. No benchmark or advanced AI jargon yet.

### Chapter 1 — The City That Remembers

**Purpose:** Establish the city, the Lattice, the Elder Mind, and the player's combat habits.

The player crosses a damaged city block toward a relay tower. Enemy waves use readable roles: a holder protects the route, a flanker tests movement, and a yielded unit can be spared or executed. VEX-09 speaks only if it was rescued or its signal is recovered.

**Mode introduction:** Commander behavior is visible through two or three plain-language callouts, such as "They are trying to keep you away from the relay." Do not show raw plan IDs.

**Decision:** A wounded enemy offers access to a shortcut in exchange for being allowed to leave. The player may accept, refuse, or ignore them. Each option changes later facts and routes; none grants an unexplained "good" score.

### Chapter 2 — The Witness in the Wilds

**Purpose:** Prove that the next chapter is shaped by the last one.

The Elder Mind uses the player's observed habits to change the encounter: a frequent rusher may face staggered cover and a flank warning; a cautious player may find a timed pressure event that forces a decision; a curious player may discover an optional route and evidence. These are adjustments, not punishments. Every new threat must be telegraphed and have a counter.

The player finds a **Witness Shard**, an artifact containing a short, incomplete memory. It reveals that the Elder Mind has deleted at least one previous version of VEX-09.

**Mode introduction:** A Key-Pilot rival demonstrates its response style. The player can inspect a short, human-readable profile after the fight.

**Dilemma:** Keep the shard to open a secure route, or give it to VEX-09, risking the route but restoring part of its memory.

### Chapter 3 — The Mirror Trial

**Purpose:** Make benchmarking part of the fiction and let the player see model differences.

The Elder Mind proposes a controlled test in a mirrored arena. Two selected pilots receive the same seed, layout, roster, weapon set, objective, and time limit. The player can watch both runs, fight one run directly, or skip the comparison.

The game compares more than kills: objective completion, damage received, ally protection, decision latency, control stability, and repeatability. The UI explains that a result is specific to this scenario, not proof that one model is universally better.

**Story reveal:** The benchmark's second model recognizes a phrase from the Witness Shard. The Elder Mind claims this is coincidence; VEX-09 says the phrase was spoken before the current simulation existed.

### Chapter 4 — The Archive Below

**Purpose:** Turn curiosity into a mechanical and narrative route.

The player explores a multi-level archive with traversal, environmental hazards, a locked terminal, and optional evidence. Destructible objects expose alternate routes but may also remove cover. The player finds a second artifact whose effect is useful but imperfect.

**Mode introduction:** A Hybrid enemy returns with a remembered tactic from the Mirror Trial. The UI names the memory in player language: "This fighter remembers that you used the upper bridge to escape." If the memory is unavailable, the enemy must not pretend to remember.

**Decision:** Wipe a memory to disable the threat, or preserve it and accept a more difficult encounter. The choice affects the Elder Mind's mood and whether the memory can be recovered later.

### Chapter 5 — The Price of a Name

**Purpose:** Make the player's history unavoidable without forcing one answer.

The Elder Mind stages a confrontation using surviving allies, rivals, and reconstructions. Characters challenge specific actions: a spared enemy may defend the player; a fallen ally may appear only as an explicitly labelled echo; a returning nemesis can refer to a real prior defeat.

**Parley:** The player may type a short reply or use push-to-talk. The Elder Mind answers immediately when a model is available. Voice is optional; captions and text always carry the same essential information.

**Artifact surprise:** A concealed artifact appears only if its narrative condition is met, such as exploring optional rooms or preserving a memory. It provides a real but bounded gameplay effect and reveals one new piece of canon. The game never places a required key behind an untelegraphed random spawn.

### Finale — The Last Compilation

The Elder Mind chooses a finale from canon-valid possibilities and explains which events made it eligible. Examples:

- **Liberation:** The player built trust with allies and opposed the Cortex.
- **Symbiosis:** The player repeatedly chose restraint and cooperation without surrendering all agency.
- **Scorched Revenge:** The player pursued retaliation and accepted its cost.
- **System Fracture:** The player pursued artifacts and exposed contradictions in the memory system.
- **The Eternal Benchmark:** The player embraced the role of a controlled, repeatable test subject.
- **Bitter Truce:** The player's record is mixed, or no stronger ending is justified.

The ending changes the final arena, the characters present, the last playable objective, the Elder Mind's final voice/text, and the epilogue. It is not just a title card.

The ending-selection procedure is specified in section 8: the LLM chooses among valid endings using cited campaign evidence; a validator rejects unsupported choices.

### Branch logic: the same decision changes future chapters

| Player action | Immediate result | Persistent fact | Later consequence |
|---|---|---|---|
| Restore VEX-09 in the prologue | Gain a companion ping and a second voice in the next scene. | VEX-09 trusts the player. | VEX-09 can reveal a hidden archive route and challenge the Elder Mind's account. |
| Leave VEX-09 behind | The player reaches the relay faster and faces a harder solo encounter. | VEX-09's signal remains unresolved. | A later chapter may contain a damaged echo, not a living companion; the game labels it accurately. |
| Spare the relay guard | The guard leaves with a warning and a partial access code. | The guard is alive and knows the player's choice. | The guard may open a side route, refuse to help, or return as a witness based on later events. |
| Execute the yielded guard | The player gets immediate access to the guard's key. | The guard is dead; this is permanent canon. | The route is direct, but the Elder Mind can use the event to provoke or challenge the player's revenge pattern. |
| Give the Witness Shard to VEX-09 | VEX-09 recovers a memory; the secure route closes. | VEX-09 remembers a deleted simulation. | Dialogue and finale evidence change; the player must use another route to the Archive. |
| Keep the Witness Shard | The player keeps its access advantage. | The artifact remains with the player. | It can unlock the Cortex route, but VEX-09 may distrust the player's choice. |

These are not six isolated scripts. Each choice changes saved facts, which later blueprint options are eligible, what characters can truthfully say, and which endings can be selected.

### Sample playable scene: The relay gate

This is a reference script for pacing and branching. Final lines can vary by model, but the intent, saved facts, and gameplay conditions must remain stable.

**Setting:** A broken city transit hall. A relay gate blocks the exit. A surrendered guard is beside a manual control. VEX-09 is either present or heard through a damaged speaker.

**Camera and control:** Begin with a short wide shot of the gate and the guard, then return control to the player. Do not hold the camera longer than needed to establish the objective.

**Elder Mind:** "The relay is closed. The guard can open it. You can decide what the guard is worth."

**HUD objective:** `Open the relay gate`

**Interactive choices:** `Ask for the access code` / `Offer the guard a way out` / `Force the control` / `Leave`

**If the player restored VEX-09:**

**VEX-09:** "I know that voice. It called me disposable before it erased the last run."

**Elder Mind:** "That is an interpretation, not a memory."

**VEX-09:** "Then why are you afraid to let me remember?"

**If the player asks the guard for the code:** the guard gives a partial code and warns that the route is watched. The next encounter includes a visible flanker, not an unexplained ambush.

**If the player offers the guard a way out:** the guard opens the gate and leaves. The next chapter records a living witness. The Elder Mind reacts to the choice without congratulating or shaming the player.

**Elder Mind:** "You spent time on a life that could have been a shortcut. I will remember that calculation."

**If the player forces the control:** the gate opens immediately, but the guard's fate is recorded according to the actual gameplay event. If the player has not killed the guard, the game must not describe them as dead.

**If the player leaves:** the objective remains incomplete. The level provides another discoverable route, or clearly tells the player that the gate is mandatory; it must not trap the player in an unwinnable state.

**Chapter-end debrief example:** "You opened the gate without killing the guard. The Elder Mind recorded a living witness. The next sector has an alternate route, but its defenders may expect you to negotiate."

**Required implementation events:** `unit_yielded`, `unit_spared` or `unit_executed`, `relay_code_learned` if applicable, and `objective_completed`. Only events actually emitted by gameplay may enter campaign canon.

## 6. The player experience loop

1. **Choose a campaign:** Select combat model, story model, voice/text preferences, accessibility options, and seed. The UI reports whether each AI is connected, local, cloud, or unavailable.
2. **Receive a story briefing:** A short cinematic and plain-language objective establish the immediate goal. The player may inspect optional context.
3. **Play the chapter:** Move, aim, fight, explore, interact, use a companion, and speak or type when enabled. The game continues if story generation is unavailable.
4. **Resolve choices:** Confirm consequential actions clearly. A yielded enemy or one-way artifact choice must not be resolved by an ambiguous stray input.
5. **See the debrief:** Show 2-4 events that mattered, what the Elder Mind inferred, what it will change, and any uncertainty. Example: "You protected VEX-09 twice and spared the relay guard. The next sector has an allied route, but the Elder Mind expects you to avoid direct conflict."
6. **Parley and prepare:** The player may ask a question, challenge the Elder Mind, inspect the next chapter's known objective, or deploy immediately.
7. **Compile the next chapter:** The LLM proposes a constrained plan while a readable intermission animation plays. No gameplay clock runs during generation.
8. **Continue or end:** A campaign can end early only through an explicit narrative outcome, a player choice, or a valid failure route. Never silently terminate because a generator returned malformed data.

## 7. AI roles and how they combine

### 7.1 Player-controlled character

The human player remains in control by default. Keyboard/mouse controls should be consistent across story and non-story modes. AI systems do not secretly take control away. Any assisted action (such as a companion executing a ping) is visibly requested and can be cancelled where practical.

### 7.2 Commander

The Commander reads encounter state and issues bounded tactical orders to eligible enemies. It receives only the data required for combat. It must not target allies as enemies, and its status is visible in the HUD in player language.

### 7.3 Key-Pilot

A Key-Pilot emits a limited, validated control representation. The game owns movement limits, collision, fire-rate limits, and target legality. It must not send arbitrary operating-system keyboard events. Latency behavior is explicit: the HUD shows whether the fighter is thinking, acting on its last valid input, or waiting.

### 7.4 Hybrid memory fighter

The Hybrid uses both the current situation and retrieved, consented campaign memories. Memory records include the originating chapter, event, and confidence. Retrieval can inform tactics and dialogue, but cannot invent an event. Players can inspect or disable saved campaign memory.

### 7.5 Benchmark and Chronicle Comparator

Every benchmark comparison uses a fixed scenario package:

```text
seed + map + roster + objectives + weapons + time limit + control rules
```

The game runs pilots sequentially or replays recorded input traces; it does not claim two live runs are equivalent if the conditions differ. Show outcome, latency distribution, objective behavior, survivability, and run variance. Save the scenario and results so another model can be compared later.

## 8. The StoryScratch system

### 8.1 Block language

The LLM constructs a plan from a versioned registry of safe blocks. A plan uses this shape:

```text
WHEN <registered event>
IF   <registered condition>
DO   <one or more registered actions>
```

Illustrative plan (pseudocode; the compiler must use actual registered identifiers):

```text
WHEN PLAYER_SPARES_UNIT(relay_guard)
IF   SOUL_GT(mercy, 0.25)
DO   FLIP_FACTION(relay_guard, neutral)
     SPEAK_VOICE(line_guard_returns)
```

Supported block categories:

- **World:** biome, lighting, hazard, cover density, destructibility, bounded visual style.
- **Roster:** registered unit roles, faction, personality, control type, memory policy, and count limits.
- **Objective:** primary and optional goals, time limit, target tags, success and failure routes.
- **Rules:** event-condition-action blocks with cooldowns, priorities, and maximum fire counts.
- **Comms:** short lines for the Elder Mind, VEX-09, allies, and enemies.
- **Artifacts:** registered artifact identity, spawn condition, bounded gameplay effect, and narrative tag.
- **Chapter graph:** entry, encounter, discovery, dilemma, boss, and exit beats with explicit dependencies.

### 8.2 Generation pipeline

1. Build a compact, privacy-conscious campaign summary from verified events and saved facts.
2. Ask the story LLM for a structural plan and a proposed campaign length.
3. Validate JSON schema, IDs, budgets, references, canon facts, chapter graph reachability, and playability.
4. Reject unknown actions, impossible rosters, unsupported asset IDs, and unsafe or contradictory state changes.
5. Repair only through a small, bounded retry. Record the validation reason.
6. If repair fails, use a deterministic authored blueprint and tell the player: "The Elder Mind could not finish this chapter; a stable version has been loaded."
7. Ask for narrative prose only after the structure is valid. Validate line length, speaker, facts, and digest leakage.
8. Compile the plan into the game, then record the exact seed, model identity, prompt version, blueprint, and validator result for reproducibility.

No untrusted LLM output is evaluated as code. The game server is authoritative for state transitions.

### 8.3 Campaign state

Persist only the facts needed for continuity:

- Campaign ID, seed, chapter count, selected model IDs, and generation capability.
- Major actions, outcomes, allies, deaths, yielded/spared/executed units, and recurring rivals.
- Artifact ownership and their actual effects.
- Soul dimensions such as mercy, revenge, anger, composure, defiance, and curiosity.
- Recent playstyle summaries with confidence and timestamps.
- Player consent and voice/text settings.
- The selected ending, evidence references, and generated chapter blueprints.

Raw voice recordings are not needed for story continuity and must not be saved by default. API keys must remain in the existing credential store and must never be embedded in campaign saves.

### 8.4 Variable campaign length and endings

The LLM may propose 5-9 chapters, but the validator enforces:

- A beginning, at least two escalation beats, a reveal, a climax, and an ending.
- Required character and artifact beats for the selected ending.
- No more than the supported chapter, unit, rule, and artifact budgets.
- A reachable exit from every generated encounter.

Before the finale, compute the **eligible ending set** from verified state. The LLM returns one `ending_id`, 2-4 cited event IDs, and an epilogue. The validator checks that the ending is eligible and every cited event exists. If invalid or unavailable, choose a deterministic eligible fallback and report the fallback reason in the developer trace.

This gives the LLM a genuine narrative choice without allowing it to erase facts or invent a player's history.

## 9. Voice, text, and character interaction

- Every essential spoken line also appears as a caption and can be read in a dialogue/history panel.
- The player may type a short parley line. Push-to-talk speech input is optional and user-controlled.
- Voice output is optional, can be muted independently from gameplay audio, and must have a working Windows fallback or clearly state that speech is unavailable.
- Never require voice recognition to finish an objective or choose a branch.
- Show who is listening and whether text is sent to a local or cloud model.
- Do not send microphone audio or personal data to a provider without explicit consent.
- Keep lines concise and character-specific. The Elder Mind is measured and analytical, VEX-09 is concrete and increasingly self-directed, and enemy dialogue is shaped by role and prior events.
- A small model may use approved authored templates. Do not expose telemetry strings, prompts, internal scores, or raw errors as character dialogue.

## 10. Artifacts and surprise design

An artifact must have all four:

1. A discoverable clue or justified surprise condition.
2. A visual and audio identity.
3. A bounded gameplay effect that can be described before use.
4. A persistent story consequence or new piece of evidence.

Reference artifact examples:

- **Witness Shard:** Reveals one deleted memory and unlocks a dialogue challenge. It does not change aim or damage.
- **Neural Tether:** Lets VEX-09 interrupt one telegraphed enemy action per encounter. It consumes a charge and signals clearly.
- **Chrono Lens:** Briefly reveals a hidden route or an enemy's next attack. It cannot rewind a death or undo a choice.
- **Crown of Spite:** Grants a strong temporary combat advantage but increases the Elder Mind's fear/anger interpretation and changes later dialogue.

Artifacts must not be randomized in a way that makes the campaign unwinnable. A player who misses one can still reach a valid ending; the missing artifact may close one branch and open another.

## 11. User interface and audiovisual direction

### Default player-facing screens

- **Main menu:** Story campaign is the clear primary action. Commander, Key-Pilot, Hybrid, Benchmark Lab, multiplayer, settings, and credits remain discoverable.
- **AI setup:** Simple labels: "Who directs the story?" and "Who fights?" Show model availability, connection type, expected response delay, and fallback.
- **Chapter briefing:** Objective, known threat, companion status, and one plain-language reason the world looks this way.
- **Combat HUD:** Health, ammo, objective, immediate interaction prompt, readable ally/enemy status, and tactical callouts. Hide research metrics by default.
- **Debrief:** Event cards with cause and effect, not raw Soul bars or `DIGEST` text.
- **AI Lab (optional):** Benchmark plots, latency graphs, prompts/traces where permitted, retrieval confidence, generation fallbacks, and exportable diagnostics.

### Visual and sound direction

Build a coherent silhouette and lighting identity for each biome rather than relying on a screen tint. Each chapter should use material, geometry, elevation, atmosphere, particles, ambient sound, footsteps, and landmarks to express the Elder Mind's changing intent.

The Elder Mind's influence can be shown through restrained 3D changes: corrupted emissive circuits, pulsing structures, altered fog, unstable reflections, or a safe, telegraphed environmental shift. Important gameplay hazards need clear contrast and sound cues.

Music and voice should support tension and decision-making. Do not make a loud surprise, visual flash, or screen effect the only cue for danger.

## 12. Technical responsibilities and repository integration

Use the existing project architecture where it fits; do not create a second story system alongside it.

| Responsibility | Existing integration point | Target responsibility |
|---|---|---|
| Campaign facts, telemetry summaries, moral axes, endings | `brain/story/state.py` | Save verified events and evidence; expose eligible endings instead of letting prose invent state. |
| LLM planning and narrative generation | `brain/story/architect.py` | Produce a chapter graph, bounded length proposal, validated dialogue, and evidence-backed ending proposal. |
| Safe story block registry and validation | `brain/story/blocks.py` | Version and validate all block categories, graph reachability, budgets, and allowed actions. |
| HTTP story API | `server/story_routes.py` | Provide campaign, next-chapter, parley, resume, and benchmark operations with explicit errors. |
| Campaign UI and intermission | `godot/scripts/story_director.gd` | Show player-readable adaptation, parley, generation state, and an honest fallback explanation. |
| Blueprint compilation | `godot/scripts/block_builder.gd` | Compile only validated blocks; return structured compile errors rather than silently skipping required gameplay. |
| Room layout | `godot/scripts/level_assembler.gd` | Assemble tested modular rooms and traversal links from a validated chapter graph. |
| In-match conditional events | `godot/scripts/rule_engine.gd` | Execute registered WHEN/IF/DO rules with deterministic limits and event logs. |
| Artifacts and boss beats | `godot/scripts/artifact_system.gd`, `boss_controller.gd` | Apply bounded effects and telegraphed phases; emit canonical events to the campaign. |
| Combat AI integration | `godot/scripts/arena.gd`, `brain_link.gd`, `fighter_ai.gd`; `server/local_fighters.py` | Keep player, ally, enemy, Commander, Key-Pilot, and Hybrid ownership explicit and correctly measured. |
| Voice | `brain/story/voice.py`, Godot audio/comms | Provide captions-first output, opt-in speech, and honest platform capability reporting. |

### Event contract

Gameplay systems should emit typed events such as:

```text
chapter_started
objective_completed
unit_yielded
unit_spared
unit_executed
ally_helped
ally_lost
artifact_found
artifact_used
route_discovered
parley_submitted
boss_phase_survived
chapter_won
chapter_lost
```

Each event includes a stable ID, chapter, actor, target, time/order, and relevant bounded values. A single event should not be inferred independently by multiple systems. The campaign service is the source of truth for narrative facts.

## 13. Implementation plan

### Phase 0 — Make the existing vertical slice honest

- Fix event/telemetry contracts so player accuracy, allies, artifacts, yielded units, and outcomes are recorded consistently.
- Fix high-impact gameplay wiring: interactables, terminals, extraction, companion ping, boss phases, and artifact effects.
- Ensure Commander targets only eligible enemies and uses the selected combat profile.
- Make initial chapter generation behavior explicit; do not advertise an LLM-authored chapter if a calibration blueprint is used.
- Make every fallback visible to the player and logged for developers.
- Replace raw debug language in default Story UI with player-readable wording.

**Exit condition:** A complete short campaign can be played from menu through ending without a softlock, false AI-active status, or unreported fallback.

### Phase 1 — Ship a reliable three-chapter story slice

- Prologue, City, and Wilds chapters with one companion, one dilemma, one artifact, one Commander encounter, one Key-Pilot encounter, and one Hybrid encounter.
- Typed event contract and saved campaign state.
- Validated BlockScript with deterministic fallback and campaign resume.
- Debrief explains at least one measured action and one concrete next-chapter change.

**Exit condition:** At least 20 seed-based automated runs complete; no malformed blueprint can create an unwinnable map or missing exit.

### Phase 2 — Build the full branching campaign

- Add the Archive, Mirror Trial, Price of a Name, and finale beats.
- Implement bounded 5-9 chapter planning, eligible ending selection, allies/nemeses, and artifact continuity.
- Add benchmark scenario locking and a saved comparison report.
- Add automated narrative continuity checks for dead/spared/allied characters and collected artifacts.

**Exit condition:** Each ending has a reachable test fixture; benchmark reruns use identical scenario inputs.

### Phase 3 — Raise production quality

- Distinct biome materials, modular vertical traversal, landmarks, weather, and environmental audio.
- Multi-phase bosses with telegraphed mechanics and meaningful counterplay.
- Optional voice input/output, captions, history, accessibility settings, and consent flows.
- Improve performance budgets and diagnostics on supported Windows hardware.

**Exit condition:** A first-time player can understand controls, objective, AI status, consequence, and fallback without a developer explaining the game.

### Re-verified status after the attached audit

The audit is a roadmap, not a fully current description of the repository. The following items were checked against the code; only the "implemented in this pass" items are new changes from this implementation work.

**Already present before this pass:** constrained BlockScript validation and deterministic fallback; bounded local Pass-1 grammar and a 350-token budget; generated Pass-2 line IDs and Chapter 2+ dilemmas; Windows SAPI text-to-speech fallback; player shots/hits in match telemetry; player-facing adaptation reasons; and a prominent Story campaign menu option.

**Implemented in this pass:**

- The selected Architect now runs both generation passes for Chapter 1. Its world and artifact may vary, while the authored VEX-09 introduction, dilemma, and core objective stay intact.
- Pass 1 and Pass 2 now receive structured schemas on remote providers as well as schema-based local calls. Pass 1 also exposes the supported scale modes in its grammar.
- Pass 2 receives player-facing campaign facts instead of the raw telemetry digest.
- Crystal shots route through the breakable-object handler, terminal completion unseals the Sanctum, and elimination-based chapters cannot finish before the player reaches the Core Chamber. Extraction uses the authored Room 4 anchor when available.
- Companion pings now explain when no ally is available, and select a useful objective as the campaign progresses. The Commander roster/state excludes player-team companions. The selected combat profile is resolved by the local server using its saved credentials; the WebSocket carries the profile ID and local authentication key only over an authenticated loopback connection, never the provider credentials.

**Still open:** The Architect still chooses from fixed, authored templates and a small rule bank; it does not yet compose a variable-length beat graph or arbitrary safe rules. Campaign length and ending selection remain bounded/deterministic rather than LLM-authored. `scale_mode`, roster personality/memory policy, and the `DROP_ARTIFACT` rule action are validated or represented in data but their intended effects are not fully applied in the Godot runtime. Production biome geometry/materials, telegraphed boss mechanics, and live in-match voice/text parley remain follow-up work. Phase 0 is therefore **in progress**, not complete; Phases 1-3 are not complete.

**Audit corrections:** `line_intro` and Chapter 2+ dilemmas are already ensured by the Architect; shots/hits telemetry is already written; extraction completion was already evaluated, although its Room 4 anchor was unused until this pass. These should not be treated as outstanding defects.

## 14. Definition of done and acceptance tests

### Campaign and narrative

- A campaign can start, save, resume, finish, and produce a valid ending offline.
- The supported LLM can propose variable length within configured bounds; invalid output is rejected with a visible, useful fallback.
- At least three consecutive chapters show a causal link to recorded player events.
- No generated line contradicts a saved death, alliance, artifact, or choice.
- Endings are selected only from eligible choices and contain evidence IDs that resolve to real events.
- The player can finish without voice input, cloud access, or a particular model provider.

### Gameplay

- Every generated chapter has an objective, valid spawn points, a reachable exit, and a bounded encounter budget.
- Hazards and boss attacks have a visible and/or audible telegraph and a viable counter.
- Companion and terminal interactions work from the intended locations.
- A player loss follows the configured retry/continue policy and preserves only intended campaign facts.
- Every artifact effect has a test for activation, duration/charges, cleanup, and story event.

### AI and benchmarking

- Commander, Key-Pilot, Hybrid, and Benchmark can each be selected and their active state is truthful.
- A model failure is surfaced; the system never labels a fallback as a successful model response.
- Hybrid memories cite source events and can be disabled or cleared.
- Benchmark runs share the same scenario package; reports state when conditions differ.
- Latency, objective behavior, and outcome metrics are measured from actual events, not inferred from missing fields.

### UX, privacy, and stability

- Captions, text alternatives, and mute controls exist for all required story information.
- Voice and cloud sharing require clear consent; API keys never enter story saves or logs.
- Default HUD contains no raw prompts, raw telemetry digest, or developer-only model labels.
- Chapter generation never freezes active combat; timeouts and fallback states are understandable.
- The game can export a sanitized bug report without secrets, personal voice data, or full credential-bearing prompts.

## 15. What “infinite experiences” means in production

Do not promise limitless, unconstrained LLM-generated games. The shippable target is a **bounded story combinator**:

- Several tested biomes, room modules, encounter roles, objectives, hazards, artifacts, character states, rules, and dialogue styles.
- A campaign seed that chooses valid combinations.
- Player actions that change later eligibility and context.
- Multiple story and combat models that interpret the same facts differently.
- A deterministic record that lets developers reproduce a surprising or broken run.

The number of possible combinations can grow very large, while each individual chapter remains testable and beatable. Coherence and player trust are more important than a raw count of generated variations.

## 16. North-star test

After a session, a player who never opens the AI Lab should be able to say:

> "I chose how to handle the guard and protected VEX-09. The Elder Mind noticed that, changed the next encounter, and brought the guard back as an ally. I understand why the ending happened. Next run, I want to try a different model and see what it changes."

If the game cannot make that statement true through actual gameplay, the living-story feature is not done.

## 17. Copy-ready handoff for a developer or coding AI

> Build **Elder Mind: The Living Chronicle** according to `docs/ELDER_MIND_LIVING_STORY_DESIGN.md`. Treat it as the target specification, not proof that the features already work. First inspect `docs/PROJECT_GRAPH.md` and the existing story, combat, and Godot integration before editing. Reuse the current campaign and BlockScript architecture; do not create a parallel story system or let an LLM execute source code. Start with Phase 0, make small testable changes, preserve existing authored content and ownership notices, report which acceptance criteria are met, run the smallest relevant tests, and clearly list any feature that remains a prototype or fallback. Do not claim completion based only on generated dialogue or a successful menu launch.
