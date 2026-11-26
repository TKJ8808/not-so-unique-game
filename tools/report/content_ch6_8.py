# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-f0d69d7037d9ca26ca6d
"""Chapters 6-8: testing and validation, results and discussion, conclusion and future scope."""
from __future__ import annotations

import os

from content_ch1_3 import FIG, P

UI2 = ("data", "ui_v2")
UI3 = ("data", "ui_v3")
R1 = ("docs", "report", "arch_compare", "r1", "figures")
SIMF = ("docs", "report", "figures")


def ch6(r):
    r.chapter("Testing and Validation")
    r.h2("6.1 Test Strategy")
    r.p("Testing used four levels:")
    r.numbered(["unit and integration tests of the Python service, brain and tools;",
                "headless Godot scripts that compile every script and drive the menus and match flow;",
                "benchmarks of the LLM paths (validity and latency on game situations);",
                "controlled experiments in the simulator with pre-declared metrics and statistics."])
    r.p("A change was accepted only when the Python tests passed and the Godot compile check printed COMPILE_OK.")
    r.h2("6.2 Unit and Integration Tests")
    r.p("The final run gave **118 passed, 1 skipped** in about 20 s (pytest 8.3.3). The skipped test calls a real "
        "model and runs only when `RUN_LLM_TESTS=1`. Table {tab:tests} lists the 14 test files. Their 104 test "
        "functions expand to 119 cases through parametrisation.")
    r.table("tests", "Python test inventory (tests/).", ["File", "Tests", "What is checked"],
            [["test_server.py", "22", "protocol v1 handshake, plans and orders, rate limits, consent and deletion, admin "
              "key, CORS, player keys"],
             ["test_key_pilot.py", "17", "key grammar, stream parser, executor, chords, aim hints, stand-in"],
             ["test_brain.py", "16", "features, normalisation, archetypes, LinUCB, priors, reward, plausibility gate"],
             ["test_llm.py", "8", "commander prompt, per-request schema, validator, repair, scheduler"],
             ["test_local_api.py", "7", "loopback-only routes, local key, AI test, fighter socket, call log"],
             ["test_sim.py", "7", "simulator determinism, fighters, matches end, agents"],
             ["test_ai_keys.py", "6", "keyring storage, legacy key migration"],
             ["test_model_catalog.py", "6", "catalog, checksum-verified download, cancel, delete"],
             ["test_experiments.py", "5", "covering array, bootstrap, Holm correction, report"],
             ["test_rules.py", "5", "safe rule evaluator rejects unsafe expressions"],
             ["test_answer_base.py", "2", "situation validation; answer base learns, gates and saves"],
             ["test_authorship.py", "1", "every source file carries the authorship header"],
             ["test_backup.py", "1", "data backup and restore"],
             ["test_llm_real.py", "1 (skipped)", "a real model call (opt-in)"]],
            widths=[1.6, 0.8, 3.9], fs=9.5)
    r.h2("6.3 Game Client Tests")
    r.bullets(["**Compile check** (`godot/tools/check.ps1`): every GDScript compiles in the running game, with the "
               "autoloads loaded. Result: COMPILE_OK.",
               "**Commander exit test** (`test_commander_exit.gd`): 13 of 13 checks passed. The checks cover pause "
               "and resume (nothing moves while paused), the HUD, the loss and win reports, Next level, the final "
               "level and Back to menu. The headless engine prints warnings about leaked resources when it exits; "
               "they come from freeing the scene at shutdown and do not affect the checks (exit code 0).",
               "**Bot matches:** 60 s matches between playbook fighters, one on each map, produced 12 and 13 kills "
               "with no script errors. This shows that navigation, shooting and respawn work on both maps.",
               "**Visual checks:** scripted screenshot tours of the menus, both maps and the HUD (Chapter 7)."])
    r.h2("6.4 Simulation Experiments")
    r.p("The Commander policy was evaluated in the simulator against scripted players of the six archetypes, with "
        "skill drawn from [0.2, 0.9]. One *career* is a persistent policy facing 10 simulated players for 3 levels "
        "each (30 matches); in the fixed-plan sweep a career had 15 matches. Careers are the independent units for confidence intervals. The primary metric, "
        "*match flow*, is the product of engagement and the reward band applied to the whole-match advantage "
        "(Equation {eq:flow}). Engagement is min(1, V/0.5), where V is the combat volume. Because of this "
        "factor, avoiding fights scores close to 0.")
    r.eq("flow", r"\mathrm{flow}=\min\left(1,\frac{V}{0.5}\right)\cdot r(a_{\mathrm{match}}),\qquad V=\frac{D_{\mathrm{dealt}}}"
                 r"{H_{\mathrm{bots}}}+\frac{D_{\mathrm{taken}}}{H_{\mathrm{player}}}")
    r.p("The study ran in stages (Table {tab:stages}). A pairwise covering array [@cohen1997] screened 11 factors "
        "with 29 configurations instead of the 314,928 of the full grid. Successive halving kept the most "
        "promising cells, and a confirmation stage compared the finalists with baselines on 100 careers each. "
        "Seeds are disjoint between stages and shared within a stage, so comparisons are paired. Differences are "
        "reported with bootstrap 95% confidence intervals [@efron1993], and primary comparisons are "
        "Holm-corrected [@holm1979].")
    r.table("stages", "Simulation stages (docs/report/simulation_results.md).", ["Stage", "Careers", "Matches", "Purpose"],
            [["Fixed plan x archetype sweep", "1,152", "17,280", "each plan against each archetype and skill band"],
             ["Screening (covering array)", "2,040", "61,200", "main effects and interactions of 11 factors"],
             ["Policy x reward x movement grid", "960", "28,800", "the strongest factors in full"],
             ["Successive halving (2 rounds)", "2,160", "64,800", "narrow down the candidate cells"],
             ["Confirmation", "1,800", "54,000", "finalists against baselines, 100 careers each"],
             ["**Total**", "**8,112**", "**226,080**", "1,620,220 decision windows"]], widths=[2.0, 0.8, 0.9, 2.6], fs=9.5)
    r.h2("6.5 LLM Benchmarks")
    r.bullets(["**Commander:** 60 game states taken from simulated matches with random plans, run through three output modes: free text, a generic JSON grammar "
               "and the per-request roster grammar. Measured: the share of valid answers, latency and tokens per "
               "second.",
               "**Load test:** 6 simultaneous clients on one AI service, counting valid orders, latency and errors.",
               "**Fighter duels:** 32 duels between Qwen2.5-1.5B in tactics mode and the playbook.",
               "**Key mode:** 4 prompt formats, 3 models, 20-60 situations each. Measured: valid answers, how often "
               "the answer followed the aim hint, the time to the first key and the time to the whole answer."])
    r.h2("6.6 Latency Architecture Experiments")
    r.p("Five ways of covering the model's delay (arms) were compared with today's game, in real-time duels against "
        "the playbook standing in for a human player (Table {tab:arms}). The arms came from three sources: a design "
        "review (the panel plan), the AI coding assistant used in the project, Kiro (the Kiro plan), and team member "
        "Tarun Kumar Jain (the user plans). The names are kept as they appear in the logs and figures. All arms are implemented in "
        "`client/key_pilot_lab.py` and share the prompt, grammar, streaming and key executor of the game's key "
        "pilot. Seeds were paired across arms.")
    r.table("arms", "Arms of the latency-architecture experiments (client/key_pilot_lab.py).",
            ["Arm", "When the model's keys run out", "Other features"],
            [["Base (today's game)", "the scripted playbook drives after 0.3 s", "full-information situation text"],
             ["Panel plan (fairness first)", "the fighter stands still", "view cone, limited hearing, aim-hint "
              "noise, 0.22 s reaction floor, honest logging"],
             ["Kiro plan (latency first)", "the model's own last move for up to 1 s (glide), then still",
              "panel fairness, aim lead by the expected delay, staggered requests"],
             ["User plan (signature cache)", "a cached full answer for the situation signature, else glide",
              "Kiro plan features; the cache is checked against each live answer"],
             ["User plan v2 (kNN first action)", "the first action of the nearest cached situations, else glide",
              "cache built in batches; only the first action is served"],
             ["Hybrid", "glide; from 0.4 s a cached first action, only for trusted situation types; still "
              "after 1 s",
              "requests on a rate budget, spent first on events; panel fairness"]],
            widths=[1.6, 2.4, 2.3], fs=9)
    r.p("Each step was recorded by source: live model, cache, glide, idle, or playbook. Per arm and seed, the run logged the first-key "
        "latency, the age of the situation behind each key press, hit rate, kills minus deaths, reaction time, "
        "and enjoyment proxies (closeness, competitive windows). Arms were ranked by *soft voting*: for each "
        "criterion and model, seeds were resampled 4,000 times, the probability that each arm is best was "
        "counted, and these probabilities were averaged. Three further tools were used:")
    r.bullets(["`slot_bench.py`: one shared engine against one engine per fighter, with 1, 2 and 4 fighters;",
               "`batch_cache.py`: how many situation types a cache needs, and whether answers given in a batch match "
               "answers given one at a time;",
               "the run itself: 64 matches in run r1, plus 15 matches of 150 s in run r3."])
    r.h2("6.7 Validation Summary")
    r.table("validation", "Requirements validated and the evidence for each.", ["Requirement", "Evidence", "Status"],
            [["FR1-FR2 modes and maps", "screenshots, bot matches (12 and 13 kills in 60 s)", "Met"],
             ["FR4-FR5 features and policy", "test_brain.py; 8,112-career study", "Met (in simulation)"],
             ["FR6 commander orders", "60/60 valid; load test 76/76", "Met"],
             ["FR7 LLM fighters, Hybrid", "key bench; 79 real-time matches", "Met; fighter skill is low"],
             ["FR8 LAN", "two Godot instances on one PC: same score on both (42 s match)", "Met on one PC; two "
              "real PCs not yet tested"],
             ["FR9 consent and deletion", "test_server.py", "Met in the service; Godot screen missing"],
             ["NFR1 latency", "first key 0.10 s locally; 0.14 s p95 with 4 fighters (one engine each)", "Met locally"],
             ["NFR6 fairness", "AI reaction (enemy seen to first shot) 0.45-1.76 s with local models, slower than a "
              "person; 0.22 s floor and aim noise in Hybrid", "Met"],
             ["NFR7 reproducibility", "seeded runs; generated reports", "Met"]], widths=[1.8, 3.2, 1.3], fs=9.5)


def ch7(r):
    r.chapter("Results and Discussion")
    r.h2("7.1 The Running System")
    r.p("Figures {fig:menu} to {fig:keycards} show the game as built. All screenshots were captured from the running "
        "Godot client by its scripted tour and screenshot options.")
    r.fig("menu", P(*UI2, "tour3_main.png"), "Main menu: five modes and the systems panel.", width=5.8)
    r.fig("setup", P(*UI2, "tour3_setup_duel.png"), "Duel setup: opponent, AI aim, kill target, control mode, time, "
                                                    "map and camera. The Hybrid control option was added later and is "
                                                    "not in this capture.", width=5.8)
    r.fig("picker", P(*UI2, "tour3_picker.png"), "AI picker: the built-in playbook, local model files and cloud models "
                                                 "(with the player's key), each with a Test button.", width=5.8)
    r.fig("mp", P(*UI2, "tour3_multiplayer.png"), "Multiplayer screen: host a fight or join one by address or "
                                                  "discovery.", width=5.8)
    r.fig("city", P(*UI3, "city_overview.png"), "City streets, built in code by city_builder.gd.", width=5.8)
    r.fig("plaza", P(*UI3, "city_plaza.png"), "City streets at street level: cover objects, signs and the central "
                                              "monument.", width=5.8)
    r.fig("wilds", P(*UI3, "wilds_overview.png"), "Open hills: paths, ruins and pickups inside the tree line.", width=5.8)
    r.fig("ffa", P(*UI2, "hud_ffa2.png"), "Free-for-all HUD: score bar, AI cards with each fighter's current tactic, "
                                          "kill feed and vitals. This capture predates the current Open hills look.",
          width=5.8)
    r.fig("scope", P(*UI2, "scope_a.png"), "4x scope view, with a triple-shot power-up active.", width=5.8)
    r.fig("cmdwin", P(*UI3, "commander_round_end_win.png"), "Commander round report and campaign track. The win was "
                                                            "forced by the automated exit test, so it shows 0 aliens down.",
          width=5.8)
    r.fig("cmdpause", P(*UI3, "commander_pause.png"), "Commander pause menu: the squad waits until the player resumes.",
          width=5.8)
    r.fig("crouch", P(*UI3, "crouch_side.png"), "Procedural crouch pose (crouch_pose.gd) on the soldier and the alien.",
          width=5.0)
    r.fig("keycards", P(".tools", "lat2.png"), "Key-mode cards in Watch mode: Qwen2.5-1.5B (first key 111 ms median, the "
                                               "model driving 100% of the time) against Gemini 3.1 Flash-Lite (708 ms, "
                                               "out of keys, 2%).", width=5.8)
    r.h2("7.2 Commander Policy in Simulation")
    r.p("**The designer's intuition was wrong.** In the fixed sweep, the plan that the designer intended for each "
        "archetype matched the measured best plan for **0 of 6** archetypes (Figure {fig:heat}). For example, "
        "ZONE_DENIAL was best against RUSHERs, not the intended AMBUSH_CHOKE. This alone justifies learning the "
        "mapping instead of writing it by hand.")
    r.fig("heat", P(*SIMF, "fixed_plan_heatmap.png"), "Match flow of each fixed plan against each archetype (fixed "
                                                      "sweep).", width=5.8, source="docs/report/simulation_results.md")
    r.p("The screening main effects (Figure {fig:effects}) show that bot movement mattered most. BFS path-following "
        "scored 0.736, A* 0.672 and straight-line movement 0.626 [@hart1968]. The no-prior LinUCB variant (0.714) "
        "scored highest among the policy variants, and the designer table lowest (0.612).")
    r.fig("effects", P(*SIMF, "screen_main_effects.png"), "Screening main effects on match flow, with 95% "
                                                          "confidence intervals.", width=6.3)
    r.table("gate2", "Confirmation stage: paired differences in match flow (Holm-adjusted p).",
            ["Learned policy (environment)", "vs designer", "vs random", "vs legacy", "vs oracle (95% CI)"],
            [["default LinUCB (A*, 20 s window)", "**+0.088** [0.074, 0.102] (p < 0.001)", "**+0.027** (p < 0.001)",
              "**+0.026** (p < 0.001)", "-0.053 [-0.065, -0.038]"],
             ["default LinUCB (BFS, 10 s)", "**+0.070** [0.055, 0.084] (p < 0.001)", "+0.015 (p 0.30, n.s.)",
              "+0.014 (n.s.)", "-0.004 [-0.016, +0.008]"],
             ["default LinUCB (BFS, 20 s)", "**+0.052** [0.039, 0.064] (p < 0.001)", "+0.011 (p 0.37, n.s.)",
              "**+0.019** (p 0.026)", "-0.014 [-0.026, -0.002]"],
             ["FINAL1 tuned (BFS, 10 s)", "**+0.064** [0.053, 0.075] (p < 0.001)", "+0.010 (n.s.)", "+0.009 (n.s.)",
              "-0.009 [-0.020, +0.002]"]],
            widths=[1.8, 1.5, 1.0, 0.9, 1.2], fs=9, source="docs/report/simulation_results.md, section 6; "
                                                           "95% bootstrap CIs in brackets")
    r.p("Table {tab:gate2} gives the confirmation results. Every learned policy beat the designer table clearly. "
        "Against a uniformly random policy, the default LinUCB won only in the A* environment (+0.027). In the BFS "
        "environments the difference was not significant. All learned policies stayed below the oracle, which "
        "knows each simulated player's true type and skill. The learning curves (Figure {fig:curves}) are flat "
        "within a career: most of the benefit comes from the warm start and the plan menu, not from fast "
        "per-player learning. The policies chose plans with normalised entropy 0.98-1.00, against 0.77 for the "
        "oracle. That is, they explore almost uniformly at the default temperature.")
    r.fig("curves", P(*SIMF, "learning_curves.png"), "Match flow by simulated player within a career (confirmation "
                                                     "stage).", width=6.0)
    r.table("ope", "Off-policy estimates from 17,285 windows logged by the random policy.", ["Target policy", "IPS", "SNIPS"],
            [["random (sanity check)", "0.386", "0.386"], ["designer table (predicted archetype)", "0.354", "0.368"],
             ["measured-best table (predicted archetype)", "0.365", "0.399"], ["pre-trained LinUCB, greedy (policy_v001)",
                                                                              "0.403", "0.398"]],
            widths=[3.6, 1.0, 1.0], fs=10)
    r.p("The off-policy estimates (Table {tab:ope}) agree with the live comparison. The pre-trained policy has the "
        "highest IPS estimate, and the designer table the lowest.")
    r.h2("7.3 Player Modelling")
    r.table("archacc", "Archetype label accuracy (session EMA, live matches).", ["True archetype", "Accuracy", "Windows"],
            [["RUSHER", "0.965", "55,923"], ["CAMPER", "0.983", "60,920"], ["FLANKER", "0.951", "94,883"],
             ["LONG_RANGE", "0.870", "88,883"], ["PANICKER", "0.997", "87,130"], ["METHODICAL", "0.932", "49,018"]],
            widths=[2.0, 1.0, 1.0], fs=10)
    r.p("The labels were 87-100% accurate against the scripted players (Table {tab:archacc}). Unsupervised "
        "clustering of the same features at k = 6 reached an adjusted Rand index (ARI) of 0.598 and a silhouette score "
        "of 0.304, so the archetypes are separable but overlap. These figures are optimistic, because scripted "
        "agents differ by construction. An audit of the old game's 30-dimensional vectors found 11 dimensions "
        "that carried no information. That finding led to the 22 defined features.")
    r.h2("7.4 LLM Commander")
    r.table("cmdllm", "Commander LLM results (Qwen2.5-1.5B Q4, RTX 4060).", ["Measurement", "Result"],
            [["Per-request roster grammar", "60/60 valid; p50 2.96 s, p95 4.47 s; 21 tokens/s; agreed with the template "
              "order 62% of the time"],
             ["Generic JSON grammar", "0.55 valid"], ["Free text", "0.483 valid, at 92 tokens/s"],
             ["Load test, 6 clients", "76/76 valid; p50 2.0 s, p95 4.1 s; LLM orders in 39% of windows; 0 errors"],
             ["Live brain.db (44 matches, 120 windows)", "LLM-order windows (86): mean reward 0.487, counter-effect 0.54 "
              "(29 windows with a measure); template windows (34): 0.441, 0.34 (12). Observational only; not "
              "randomised."]],
            widths=[2.2, 4.1], fs=9.5)
    r.p("Constraining the grammar to the actual roster made every answer executable (Table {tab:cmdllm}). "
        "Generation was slower, but it stays well inside the 8 s cadence. The LLM-order windows scored higher "
        "rewards in live play, but which windows got LLM orders was not randomised. The difference is therefore "
        "not a causal estimate.")
    r.h2("7.5 LLM Fighters")
    r.table("keybench", "Key-mode prompt formats and models (first key and whole answer are medians).",
            ["Format, model", "Valid", "Followed aim hint", "First key", "Whole answer"],
            [["now, Qwen2.5-1.5B (local)", "60/60", "13/30", "0.10 s", "0.30 s"],
             ["compact_packed, Qwen2.5-1.5B", "60/60", "11/30", "0.21 s", "0.44 s"],
             ["now, Gemini 3.1 Flash-Lite (cloud)", "20/20", "10/10", "1.24 s", "1.28 s"],
             ["tight_packed, Gemini 3.1 Flash-Lite", "20/20", "6/10", "4.28 s", "4.29 s"]],
            widths=[2.4, 0.8, 1.2, 0.9, 1.0], fs=9.5, source="docs/report/key_mode_latency.md")
    r.p("The local model answers in about 0.10 s, below typical human reaction time. Shorter, packed prompts were "
        "slower, not faster (Table {tab:keybench}). In tactics mode, Qwen2.5-1.5B won 12 of 32 duels against the "
        "playbook, which won 20 (p = 0.22). Kills were 114 against 137, and 743 of 744 answers were usable. In key "
        "mode the model is fast but weak. Adding the aim lead and glide raised its hit rate from 2.6% to 4.2%, "
        "and kills against the playbook changed from 0:39 to 2:42. The playbook itself hits about 42-48% of its "
        "shots. A probe of 42 Gemini requests saw no HTTP 429 even with 4 in flight, but it saw stalls of 5-22 s "
        "and no cached prompt tokens.")
    r.h2("7.6 Latency Architectures")
    r.p("Run r1 played 64 real-time matches: today's game (base) and three plans (panel, Kiro and User cache), "
        "each with Qwen2.5 0.5B, 1.5B and 3B and with Gemini 3.1 Flash-Lite. Figure {fig:control} shows which "
        "source drove the fighter. With local models the live model drove 97-99% of the time in every arm, and "
        "the first key arrived after 0.10-0.15 s (Figure {fig:latency}). With Gemini on the free key, the "
        "playbook drove 92% of the time in the base arm. Without the playbook, the fighter stood idle 60-86% of the time. "
        "When the user plan's cache was checked against the live answer, the two gave the same full answer in 2 of "
        "10 checks (20%) with "
        "Qwen2.5-0.5B, 1 of 7 (14%) with 1.5B and 8 of 15 (53%) with 3B.")
    r.fig("control", P(*R1, "control_share.png"), "Who drove the fighter, by model and arm (run r1).", width=6.3)
    r.fig("latency", P(*R1, "latency.png"), "Median time to the model's first key (run r1, log scale).", width=6.0)
    r.p("The largest measured gain did not come from any of the three plans. It came from giving each fighter its "
        "own engine (Figure {fig:slots}, Table {tab:slots}). With one shared engine, four fighters queued behind "
        "one lock.")
    r.fig("slots", P(*R1, "slot_bench.png"), "First-key latency with 1, 2 and 4 LLM fighters on one GPU.", width=5.2)
    r.table("slots", "Several fighters on one GPU (Qwen2.5-1.5B).", ["Fighters", "Shared engine p50 / p95",
                                                                     "One engine per fighter p50 / p95"],
            [["1", "0.087 / 0.096 s", "0.093 / 0.097 s"], ["2", "0.092 / 1.565 s", "0.090 / 0.095 s"],
             ["4", "0.551 / 2.526 s", "0.103 / 0.139 s"]], widths=[1.0, 2.4, 2.4], fs=10)
    r.p("Of the free OpenRouter models, only Nemotron 3.5 Lightning answered: 10/10 valid, first key 0.76 s. The "
        "free tier's limit of 20 requests per minute and 50 per day cannot support a real-time match "
        "[@openrouterlimits]. On the NVIDIA API key, most models were not available to the account (HTTP 404), "
        "and the rest timed out or took 30 s.")
    r.h2("7.7 Batch-built Answer Cache")
    r.p("The user's cache idea was tested in two steps. First, 41,748 situations from 240 simulated matches against "
        "eight opponent styles fell into only 875 situation signatures. The top 500 signatures covered 98% of "
        "situations, so millions of situations are not needed. Second, the model was asked about situations "
        "in batches and one at a time (Table {tab:batch}).")
    r.table("batch", "Batch answers against single answers (same / same first action).",
            ["Model", "Same situation twice", "Batch of 10 vs single", "Batch of 40 vs single", "Two situations, same signature"],
            [["Gemini 3.1 Flash-Lite", "100% / 100% (n=19)", "67% / 95% (n=39)", "59% / 87% (n=39)", "29% / 71% (n=17)"],
             ["Nemotron 3.5 Lightning", "80% / 80% (n=5)", "60% / 70% (n=10)", "not run", "-"],
             ["Qwen2.5-1.5B (local)", "73% / 80% (n=30)", "19% / 27% (n=59)", "exceeds the 4,096-token context", "25% / 42% (n=60)"]],
            widths=[1.4, 1.2, 1.2, 1.2, 1.3], fs=9, source="docs/report/arch_compare/r2/batch_findings.md")
    r.p("Batching cut the requests needed by a factor of 40 for Gemini. The last column of Table {tab:batch} "
        "sets the ceiling for any signature cache. The model gives a different full answer about 7 times in 10 "
        "to two situations that the cache treats as the same. This led to caching only the first action and "
        "matching by nearest neighbours.")
    r.h2("7.8 Hybrid")
    r.p("Run r3 held local Qwen2.5-3B to 14 requests per minute, imitating a rate-limited cloud key, and played "
        "150 s matches (3 seeds per arm). Figure {fig:hybres} and Table {tab:hybrid} compare all five approaches.")
    r.fig("hybres", os.path.join(FIG, "fig_hybrid_results.png"), "Who drove the fighter under a 14 requests/min limit "
                                                                 "(run r3).", width=5.6)
    r.table("hybrid", "Run r3 results (means over 3 seeds).", ["Arm", "Live", "Cache", "Glide", "Idle", "Active",
                                                              "Kills - deaths", "Soft vote"],
            [["Panel plan", "22%", "0%", "0%", "78%", "22%", "-12.0", "24.2%"],
             ["Kiro plan", "17%", "0%", "23%", "59%", "41%", "-11.0", "11.6%"],
             ["User plan (signature cache)", "19%", "6%", "19%", "57%", "43%", "-13.7", "2.8%"],
             ["User plan v2 (kNN first action)", "20%", "8%", "21%", "52%", "48%", "-12.7", "2.5%"],
             ["**Hybrid**", "**23%**", "14%", "34%", "**29%**", "**71%**", "-16.0", "**58.9%**"]],
            widths=[2.0, 0.6, 0.6, 0.6, 0.6, 0.6, 0.9, 0.8], fs=9, source="docs/report/arch_compare/r3/findings.md")
    r.p("The Hybrid halved idle time compared with the best single approach, from 52% to 29%. It also gave the "
        "model the most live play (23%) on the freshest situations: 103 of 111 requests were triggered by events. "
        "Its shadow checks agreed 65% of the time, and the number of trusted situation types grew from 8 to 41 "
        "over three matches instead of locking out. It did **not** fight better: its hit rate was 0% and kills "
        "minus deaths was the worst of the five arms. Being active mostly meant moving without landing shots.")
    r.h2("7.9 Discussion")
    r.h3("7.9.1 What worked")
    r.bullets(["Learning *which* counter plan to use beat the designer's intuition by a wide margin in simulation.",
               "Grammars derived from the live roster made a small model's orders 100% executable.",
               "Locally, an LLM can press keys in about 0.1 s, faster than a person, and with one engine per fighter "
               "this holds for four fighters at once.",
               "Under rate limits, mixing the strategies where each one fails gave the most model-driven and least "
               "idle play."])
    r.h3("7.9.2 What did not work")
    r.bullets(["The learned policy did not beat a random choice of plans in every environment, and it learned little "
               "within one career.",
               "Small LLMs in key mode aim poorly: they followed the aim hint only 8-13 times in 30.",
               "Free cloud tiers cannot sustain real-time key mode, and cached answers agree only partly with the "
               "live model."])
    r.h3("7.9.3 Threats to validity")
    r.bullets(["**Simulated players.** Every learning result is against scripted agents, which differ more "
               "from each other than people would. A human study is needed and is waiting for approval from the university's ethics committee.",
               "**Small samples** in the architecture runs: 3-4 seeds per arm. Most differences between arms are "
               "within noise, and soft-vote shares are not significance tests.",
               "**Python arena and Godot game.** The latency architectures were measured in the Python arena. The "
               "Hybrid is implemented in Godot but has not been measured there.",
               "**Provider variability.** Gemini was congested on the measurement day (HTTP 503 and 429)."])
    r.h3("7.9.4 Documentation and code discrepancies")
    r.p("Where documents and code disagreed, the code was taken as correct. The discrepancies are listed in "
        "Appendix F.")


def ch8(r):
    r.chapter("Conclusion and Future Scope")
    r.h2("8.1 Conclusion")
    r.p("This project built Elder Mind, a playable 3D arena shooter whose opponents adapt and whose fighters can "
        "be played by large language models. The project also measured these AIs openly.")
    r.bullets(["**Commander.** A transparent contextual bandit, choosing among eight counter plans and acting "
               "through a grammar-constrained LLM, kept simulated fights closer than a designer's fixed table "
               "(+0.088 match flow, p < 0.001). The designer's table matched the measured best plan for none of "
               "the six archetypes.",
               "**Fighters.** The local fighter path reached the latency goal: about 0.10 s to the first key, and "
               "0.14 s at the 95th percentile with four fighters once each had its own engine.",
               "**Cloud models and rate limits.** For these the problem is time without keys, not speed. A hybrid of "
               "glide, shadow-checked cached first actions and event-driven requests cut idle time from 52% to 29%.",
               "**Skill.** The main limitation is no longer latency or validity but skill: small models press keys "
               "quickly and badly."])
    r.h2("8.2 Future Scope")
    r.numbered(["**Human study.** Add the consent screen to the Godot client, obtain the university ethics committee's approval, and measure real "
                "players' flow and enjoyment.",
                "**Fighter skill.** Fine-tune the local model on game rollouts, for example with group-relative policy "
                "optimisation [@shao2024] or preference pairs labelled by an offline critic. Use only open-weight teachers "
                "whose licences allow it, never Gemini outputs [@geminiterms].",
                "**Fair inputs before skill.** Add a view cone, hearing tied to noise, and aim-hint error to every key "
                "mode, not only Hybrid. Then train a baseline that imitates the playbook from the same text "
                "situations, for example with DAgger [@ross2011], to measure how much skill the inputs allow.",
                "**Serving.** Make one engine per fighter the default in the game, or use llama-server with parallel "
                "slots and send the grammar; upgrade llama-cpp-python from 0.2.77.",
                "**Hybrid in Godot.** Measure the Hybrid in the Godot game and on a paid cloud key. Stop glide and "
                "cached moves while an enemy is visible.",
                "**Continuous-control RL.** Soft actor-critic suits continuous aim and movement [@haarnoja2018; "
                "@christodoulou2019], but it would replace the LLM rather than help it, so it remains a separate "
                "direction.",
                "**Learning from all players.** Retrain the fighters from consented player data, with poisoning "
                "limits that apply at any volume and model releases that honour deletions."])
