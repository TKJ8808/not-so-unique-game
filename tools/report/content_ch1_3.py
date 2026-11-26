# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-96909f731aa0a5c3df00
"""Chapters 1-3: introduction, literature review, requirements and feasibility."""
from __future__ import annotations

import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIG = os.path.join(ROOT, "docs", "project_report", "figures")


def P(*rel):
    return os.path.join(ROOT, *rel)


def ch1(r):
    r.chapter("Introduction")
    r.h2("1.1 Background")
    r.p("Opponents in commercial action games are usually built from finite-state machines, behaviour trees or "
        "goal-oriented planners written by designers [@isla2005; @orkin2006]. These techniques make an opponent "
        "readable and dependable, but every player meets the same opponent. A player who learns the script beats "
        "it, and a beginner who does not is beaten every time. Game AI research addresses this in two ways "
        "[@yannakakis2018]. The first is *player modelling*: measuring how a player behaves. The second is "
        "*dynamic difficulty adjustment* (DDA): changing the challenge while the game is played, so the player stays "
        "between boredom and frustration [@hunicke2005; @csik1990]. Valve's AI Director in *Left 4 Dead* is a well-known "
        "commercial example that paces enemy waves to the team's state [@booth2009].")
    r.p("Large language models (LLMs) add a third possibility: an opponent that reads a description of the "
        "situation and decides in words or actions, without a hand-written rule for every case. LLM agents can "
        "reason and act in text environments [@yao2023], improve from verbal feedback [@shinn2023] and explore "
        "open-ended games such as Minecraft [@wang2023]. Recent systems play 3D games through keyboard and mouse "
        "[@lumine2025; @gametars2025]. In a fast shooter, however, a decision must arrive in well under a second, "
        "and a model that is slow, wrong or unavailable still has to leave a playable game.")
    r.h2("1.2 Motivation")
    r.p("The motivation is to find out how far an adaptive opponent can go on a single consumer PC (an RTX 4060 "
        "laptop GPU with 8 GB) without cloud services, and to measure the result honestly. Two questions drive "
        "the work:")
    r.numbered(["Can a small, inspectable learner keep fights close for different kinds of players by choosing "
                "*how* a squad attacks, rather than by secretly changing damage or health?",
                "Can an LLM play a real-time fighter itself, decision by decision, with latency close to human reaction "
                "time and without a scripted fallback doing the playing?"])
    r.h2("1.3 Problem Statement")
    r.p("Design, implement and evaluate a 3D arena shooter whose opponents (i) adapt their tactics to the observed "
        "behaviour of each player so that the fight stays in a target band of closeness, and (ii) can be played by "
        "any LLM the player chooses (local file, local server or cloud model with the player's own key). Each AI "
        "decision must be measured for latency, validity, and how often the model rather than a script was in "
        "control. The system must be secure by default, must keep each player's API keys private, and must "
        "collect data only with consent.")
    r.h2("1.4 Objectives")
    r.numbered(["Build a playable Godot 4 game with five modes (Duel, Commander campaign, Free-for-all, Teams, Watch "
                "AI vs AI), two maps and LAN multiplayer.",
                "Build an AI service that turns telemetry into 22 behaviour features, labels six player archetypes, "
                "and selects one of eight counter plans with a contextual bandit that learns from all players.",
                "Constrain LLM outputs with grammars and schemas so that every answer can be executed.",
                "Measure the system in a simulator with pre-registered statistics: paired seeds, bootstrap confidence "
                "intervals and Holm correction.",
                "Reduce LLM decision latency and compare alternative architectures for covering the remaining delay.",
                "Document security, privacy and authorship controls."])
    r.h2("1.5 Scope and Limitations")
    r.bullets(["**In scope:** the Godot client; the FastAPI AI service; the brain (features, archetypes, LinUCB, "
               "reward); the LLM commander and fighters; the headless Python simulator; LAN play through a Colyseus "
               "relay; the experiment and report tooling.",
               "**Evaluation population:** scripted simulated players with six archetypes and skill between 0.2 and "
               "0.9. **No human-subject data has been collected; approval from the university's ethics committee is pending.** Claims about real players "
               "are therefore stated as hypotheses.",
               "**Deployment:** desktop (Windows), with the AI service on the same PC or on one LAN host. The earlier "
               "Pygame client and browser build were superseded by the Godot client and are not evaluated here.",
               "**Not in scope:** commercial release, anti-cheat, matchmaking, or training large models."])
    r.h2("1.6 Contributions")
    r.bullets(["A complete, playable game with an adaptive commander and LLM fighters (Chapter 5).",
               "A reproducible simulation study of 8,112 careers (Chapter 7). The designer's intuitive counter table "
               "matched the measured best plan for 0 of 6 archetypes, and a contextual bandit beat that table.",
               "Per-request grammars that raised commander validity from 33/60 to 60/60 answers.",
               "A measured comparison of latency architectures for LLM fighters: a fairness-first plan, a "
               "latency-first plan, two versions of a per-model answer cache, and a hybrid of these. The comparison "
               "shows where each one fails.",
               "A keyed authorship-signature scheme applied to every source file (Section 5.10)."])
    r.h2("1.7 Organisation of the Report")
    r.p("Chapter 2 reviews related work and existing systems. Chapter 3 lists the requirements and the feasibility "
        "study. Chapter 4 presents the architecture, data model, protocols and algorithms, and Chapter 5 the "
        "implementation. Chapter 6 describes the testing and validation methods, and Chapter 7 the results. "
        "Chapter 8 concludes and gives future scope. The appendices hold the protocol and endpoint reference, the "
        "database schema, the test inventory, run instructions, a user manual and the authorship check.")


def ch2(r):
    r.chapter("Literature Review and Existing Systems")
    r.h2("2.1 Scripted Game AI")
    r.p("Halo 2 organised its combatant AI as a behaviour tree, a hierarchy of prioritised behaviours, to keep a large "
        "decision space understandable [@isla2005]. F.E.A.R. used goal-oriented action planning: a small finite-state "
        "machine (go to, animate, use smart object) driven by an A*-style planner over actions [@orkin2006]. Both "
        "produce convincing squads, but the counter-strategy each squad uses is fixed at design time. The "
        "Commander in this project keeps a designer-written layer of eight counter plans with role-based "
        "formations, and replaces the fixed mapping from situation to plan with a learned one.")
    r.h2("2.2 Dynamic Difficulty Adjustment and Flow")
    r.p("Csikszentmihalyi describes *flow* as the state in which challenge matches skill [@csik1990]. Hunicke argues "
        "for DDA that changes the game without the player noticing, and warns that players feel cheated by visible "
        "rubber-banding [@hunicke2005]. The Left 4 Dead AI Director estimates each survivor's intensity and builds up "
        "or relaxes enemy pressure accordingly [@booth2009]. This project follows the same goal but changes only "
        "*tactics*. Bot damage, health and the player's weapons are never altered during a match. The target is an "
        "advantage band of 0.40-0.50 rather than a hidden intensity score.")
    r.h2("2.3 Multi-Armed and Contextual Bandits")
    r.p("A multi-armed bandit repeatedly chooses among K actions and observes only the reward of the action chosen. "
        "UCB1 adds an exploration bonus to each action's mean reward and achieves logarithmic regret [@auer2002]. "
        "Contextual bandits condition the choice on a feature vector. LinUCB models the expected reward of each arm "
        "as a linear function of the context and adds a confidence-width bonus [@li2010]. Its regret was analysed by "
        "Chu et al. [@chu2011]. When the environment drifts, discounting old observations helps [@russac2019]. Because "
        "the chosen action's probability (its propensity) is logged, a new policy can be evaluated offline with "
        "inverse-propensity scoring (IPS) and its self-normalised form (SNIPS) [@swaminathan2015]. These properties "
        "fit the Commander well: few arms (8), a moderate context (29 values), one decision every 20 s, and the "
        "need to explain each choice.")
    r.h2("2.4 LLM Agents")
    r.p("ReAct interleaves reasoning traces with actions [@yao2023]. Reflexion stores verbal feedback about failures "
        "and uses it in later attempts [@shinn2023]. Voyager builds a library of code skills in Minecraft [@wang2023], "
        "and Generative Agents simulate believable characters with memory and reflection [@park2023]. In robotics, "
        "SayCan combines an LLM's proposals with learned value functions [@ahn2022], and Code as Policies has the LLM "
        "write executable control programs [@liang2023]. These systems decide at the scale of seconds to minutes. "
        "Lumine and Game-TARS show agents that act through keyboard and mouse in real time, using large vision-"
        "language models and extensive training [@lumine2025; @gametars2025]. This project studies a much smaller "
        "setting: a 0.5-3 B parameter model on a laptop GPU, given a text description of the situation.")
    r.h2("2.5 Latency in Networked and Agentic Systems")
    r.p("Networked games have long hidden latency with client prediction and lag compensation [@bernier2001]. For "
        "LLM agents, speculative actions run a fast predictor in parallel and commit its action only when the slow "
        "model agrees [@specact2025]. That is lossless only when wrong guesses can be undone, which a shooter cannot "
        "do. Providers also cache repeated prompt prefixes [@geminicache]. Llama.cpp reuses the key-value cache of a "
        "shared prompt prefix, and its GBNF grammars force outputs into a format [@llamacpp].")
    r.h2("2.6 Comparison of Existing Approaches")
    r.table("existing", "Existing approaches compared with this project.",
            ["Approach", "Adapts to player", "Decision time", "Explainable", "Runs on one PC", "Example"],
            [["Behaviour tree / FSM", "No", "< 1 ms", "Yes", "Yes", "Halo 2 [@isla2005]"],
             ["Goal-oriented planning", "Per situation", "ms", "Yes", "Yes", "F.E.A.R. [@orkin2006]"],
             ["Pacing director", "Team intensity", "ms", "Partly", "Yes", "Left 4 Dead [@booth2009]"],
             ["Deep RL agents", "Through training", "ms (after training)", "No", "Training: no", "[@yannakakis2018]"],
             ["LLM agents (text)", "Through prompt and memory", "seconds", "Partly (text)", "Small models only",
              "ReAct, Voyager [@yao2023; @wang2023]"],
             ["Real-time VLM game agents", "Through training", "about 0.2 s (large models)", "Partly", "No",
              "Lumine, Game-TARS [@lumine2025; @gametars2025]"],
             ["**This project**", "**Bandit over plans, learns from all players**", "**Plan per 20 s; keys ~0.1 s "
              "locally**", "**Yes (plan, propensity, archetype)**", "**Yes**", "Elder Mind"]],
            widths=[1.3, 1.2, 1.0, 0.9, 0.8, 1.2], fs=9)
    r.h2("2.7 Research Gap")
    r.p("Published LLM game agents either decide slowly in text worlds or rely on large models trained for weeks. "
        "Commercial adaptive systems change pacing but not the tactics each player meets. No surveyed system combines "
        "(a) a transparent bandit that learns which counter plan suits which player across many players, (b) an LLM "
        "constrained to carry out that plan, and (c) LLM fighters measured for how much of the time the model, rather "
        "than a script, is actually in control. This project addresses that gap on consumer hardware and reports "
        "both negative and positive results.")


def ch3(r):
    r.chapter("Requirements Analysis and Feasibility Study")
    r.h2("3.1 Stakeholders")
    r.bullets(["**Player:** plays the modes, chooses AIs, and can refuse or withdraw consent.",
               "**Host player:** runs a LAN match on their PC for others.",
               "**AI model provider:** a local model file, a local server, or a cloud API used with the player's "
               "own key.",
               "**Researcher or administrator:** runs the AI service, the simulations and the dashboard."])
    r.h2("3.2 Functional Requirements")
    r.table("fr", "Functional requirements.", ["ID", "Requirement", "Implemented in"],
            [["FR1", "Offer five modes: Duel, Commander (10-level campaign), Free-for-all, Teams, Watch AI vs AI.",
              "`godot/scripts/menu.gd`, `main.gd`, `arena.gd`"],
             ["FR2", "Offer two maps (City streets, Open hills) with navigation meshes and cover points.",
              "`world.gd`, `city_builder.gd`"],
             ["FR3", "Let any AI play: playbook, local GGUF model, local server, or cloud model with the player's key.",
              "`client/ai_profiles.py`, `server/local_api.py`"],
             ["FR4", "Stream telemetry and compute 22 behaviour features per 20 s window.", "`brain/features.py`"],
             ["FR5", "Select one of 8 counter plans per window with a learning policy and log its propensity.",
              "`brain/policy/linucb.py`, `brain/match_brain.py`"],
             ["FR6", "Have an LLM write one valid order per living bot within the chosen plan.",
              "`brain/llm/commander.py`, `scheduler.py`"],
             ["FR7", "Let an LLM play a fighter by tactics or by key presses (streamed); offer a Hybrid mode.",
              "`client/pilot.py`, `client/key_pilot.py`, `fighter_ai.gd`"],
             ["FR8", "Host and join LAN matches with AIs on either side.", "`lan.gd`, `server/colyseus/index.js`"],
             ["FR9", "Record consent; let a player delete their stored data.", "`server/app.py` `/v1/consent`, "
              "`/v1/data/delete`"],
             ["FR10", "Provide a model catalog with checksum-verified downloads, and a Test button for each AI.",
              "`client/model_catalog.py`, `/local/catalog`"],
             ["FR11", "Run headless simulations and experiments that generate reports and charts.",
              "`sim/`, `tools/experiments/`"],
             ["FR12", "Mark every source file with the author's verifiable signature.", "`tools/authorship.py`"]],
            widths=[0.5, 3.6, 2.2], fs=9.5)
    r.h2("3.3 Non-Functional Requirements")
    r.table("nfr", "Non-functional requirements and how they are checked.", ["ID", "Requirement", "Measure / check"],
            [["NFR1 Performance", "Game at 60 physics ticks per second; Commander plan per 20 s window; fighter "
              "first key well under 1 s locally.", "Measured first key 0.10 s (Qwen2.5-1.5B, Section 7.5)"],
             ["NFR2 Validity", "Every LLM output can be executed or is safely rejected.", "Roster grammar 60/60 "
              "(Section 7.4)"],
             ["NFR3 Availability", "The game stays playable with no AI service or a failing model.", "Offline mode; "
              "fallbacks tested"],
             ["NFR4 Security", "Loopback-only local routes; rate limits; no secrets in code or logs.", "Tests in "
              "`tests/test_server.py`, `test_local_api.py`"],
             ["NFR5 Privacy", "Consent before any data is stored; anonymous IDs; hashed IPs; deletion.", "Consent "
              "endpoint, deletion endpoint"],
             ["NFR6 Fairness", "AI not superhuman: reaction floor, human-like aim error, fair perception.",
              "Hybrid mode (Section 5.7)"],
             ["NFR7 Reproducibility", "Experiments are seeded; every number in a report is regenerated from stored "
              "runs.", "`tools/experiments/report.py`, `arch_report.py`"],
             ["NFR8 Maintainability", "Tested modules; compile check for all Godot scripts.", "118 Python tests pass "
              "(1 opt-in test skipped); COMPILE_OK"],
             ["NFR9 Portability", "Windows desktop; Godot 4.7; Python 3.11; Node 20 or later.", "Section 3.4"]],
            widths=[1.3, 2.9, 2.1], fs=9.5)
    r.h2("3.4 Hardware and Software Requirements")
    r.table("hw", "Hardware used for development and measurement.", ["Component", "Specification"],
            [["GPU", "NVIDIA GeForce RTX 4060 Laptop GPU, 8 GB VRAM (used for llama.cpp offload)"],
             ["CPU", "13th Gen Intel Core i9-13900H, 20 logical processors (16 simulation workers used)"],
             ["Memory and storage", "16 GB RAM (15.6 GB usable); project drive 350 GB with 114 GB free; model files "
              "0.5-4.9 GB each"],
             ["Network", "Loopback for the AI service; LAN (Wi-Fi) for multiplayer; Internet only for cloud models"]],
            widths=[1.5, 4.8])
    r.table("sw", "Software stack and versions.", ["Layer", "Software (version)"],
            [["Game client", "Godot Engine 4.7.2 stable (Forward+ renderer), GDScript"],
             ["AI service", "Python 3.11.9; FastAPI 0.111.0; uvicorn 0.30.1; websockets 12.0; pydantic >= 2.7; "
              "httpx 0.28.1; keyring 25.7.0 [@fastapi]"],
             ["Learning and numerics", "NumPy < 2 (1.26.4 in the experiments)"],
             ["Local LLM inference", "llama-cpp-python 0.2.77 (CUDA 12.1 build); GGUF models: Qwen2.5 0.5B / 1.5B / 3B "
              "Instruct, Q4_K_M [@qwen2024]"],
             ["Multiplayer relay", "Colyseus ^0.18.10 on Node.js 20 or later [@colyseus]"],
             ["Testing", "pytest 8.3.3; Godot headless scripts (`godot/tools/`)"],
             ["Report tooling", "LaTeX (XeLaTeX and BibTeX through Tectonic 0.17.0; IEEEtran style); matplotlib "
              "3.11.2 for diagrams and charts; python-docx 1.2.0 for an optional Word copy"]],
            widths=[1.6, 4.7], fs=10)
    r.h2("3.5 Use Cases")
    r.p("Figure {fig:usecases} shows the actors and use cases. Table {tab:uc} describes the three main use cases.")
    r.fig("usecases", os.path.join(FIG, "fig_use_cases.png"), "Use-case diagram of Elder Mind.", width=6.0)
    r.table("uc", "Main use cases.", ["Use case", "Actor", "Main flow", "Alternative flows"],
            [["UC1 Play the Commander campaign", "Player", "Menu, then Commander. The game sends match_start; each "
              "20 s the service returns a plan and orders; at round end the report offers the next level.",
              "AI service offline: bots attack on their own and the HUD says so. Loss: Play again or Back to menu."],
             ["UC2 Duel an LLM fighter", "Player, AI model", "Menu, then Duel; pick an AI and a control mode (Calls "
              "tactics, Presses every key, Hybrid); the model streams keys; the HUD shows its latency.",
              "Model fails or is rate-limited: error on the card; back-off; Hybrid uses cached first actions."],
             ["UC3 Host a LAN fight", "Host player, players", "Host a fight; others discover it by UDP or type the "
              "address; the host simulates and sends snapshots at 20 Hz.", "Firewall blocks discovery: join by "
              "address. Relay not installed: run `npm install` in `server/colyseus` once."]],
            widths=[1.3, 0.9, 2.3, 1.8], fs=9)
    r.h2("3.6 Feasibility Study")
    r.h3("3.6.1 Technical feasibility")
    r.p("All parts run on one laptop. Godot handles rendering and physics, and bakes navigation meshes for the "
        "bots [@godotnav]. The Q4 1.5 B model uses about 2 GB of VRAM, and four copies ran together on the 8 GB "
        "GPU in the slot benchmark (Section 7.6). The headless simulator takes about 3.1 s of wall time per match "
        "on one core; with 16 worker processes the 226,080-match study was feasible on the laptop.")
    r.h3("3.6.2 Economic feasibility")
    r.p("All software is open source. The textures and models from Poly Haven are CC0 [@polyhaven]; the other "
        "assets (Kenney audio, DejaVu fonts, Mixamo characters) are used under their own free licences, and the "
        "Mixamo files are not redistributed. Local models cost nothing "
        "per call. Cloud models are optional and paid by the player's own key. The development cost is the "
        "team's time and an existing laptop.")
    r.h3("3.6.3 Operational feasibility")
    r.p("A single script (`godot\\play.ps1`) starts the AI service and the game. The game remains playable "
        "offline. LAN play needs one host PC running the relay.")
    r.h3("3.6.4 Legal and ethical feasibility")
    r.p("Pooling players' API keys was rejected: Section 2(d) of the Google APIs Terms of Service (API Limitations) "
        "forbids attempts to circumvent the request limits Google sets [@googleterms]. Google's Gemini terms also forbid using the service to develop competing models, so outputs "
        "from Gemini are never used to train local models [@geminiterms]. Gameplay data is stored only after consent, "
        "but the Godot client does not yet show a consent screen. Human-subject collection is therefore off until the university's "
        "ethics committee approves the study (Chapter 8).")
    r.h3("3.6.5 Schedule feasibility")
    r.p("The dates below come from the project's own reports and its git history. The original Pygame game's "
        "development diary has entries up to 2026-08-31 and 2026-09-20. The feasibility study is dated "
        "2026-10-22, the brain, server and simulator results 2026-10-23, and the menu, LLM fighters and LAN play "
        "2026-10-24. The Godot port and the latency work were committed on 11 and 12 November 2026, and the "
        "architecture experiments and this report followed. Work that needs ethics-committee approval or long training is listed as future scope.")
