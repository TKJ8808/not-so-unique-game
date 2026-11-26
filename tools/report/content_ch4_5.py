# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-15d428f0df28f062a287
"""Chapters 4-5: system design and architecture, implementation."""
from __future__ import annotations

import os

from content_ch1_3 import FIG, P


def ch4(r):
    r.chapter("System Design and Architecture")
    r.h2("4.1 Architecture Overview")
    r.p("Elder Mind has three processes (Figure {fig:arch}). The **Godot client** renders the game, simulates "
        "physics at 60 ticks per second, moves every fighter and bot, and builds the situation reports the AIs "
        "read. The **AI service** is a FastAPI application served by uvicorn on 127.0.0.1:8000 [@fastapi]. Its "
        "public `/v1` routes carry the Commander protocol over a WebSocket [@rfc6455]. Its `/local` routes accept "
        "only direct loopback connections and run the players' chosen models for the fighters. The **Colyseus "
        "relay** forwards messages between LAN players [@colyseus]. The host PC simulates the match; the other "
        "PCs move their own fighters and send their position, aim and shots.")
    r.fig("arch", os.path.join(FIG, "fig_architecture.png"), "System architecture.", width=6.3)
    r.p("This split keeps the game responsive whatever the AI does. The client never waits for an answer: plans, "
        "orders and keys are applied when they arrive, and every mode has a defined behaviour while waiting. It also "
        "keeps API keys out of the game. Keys are stored in the operating system's credential store by the AI "
        "service and are used only for the player's own requests.")
    r.h2("4.2 Component Design of the Client")
    r.p("Figure {fig:components} shows the main Godot scripts. Three autoloads (`session.gd`, `lan.gd`, `sfx.gd`) live "
        "for the whole run. The scene flow is `intro.tscn`, then `menu.tscn`, then either `main.tscn` (Commander) or "
        "`arena.tscn` (Duel, Free-for-all, Teams, Watch). `fighter.gd` is the shared body: movement, rifle, dash, parry, "
        "crouch and power-ups. The same body is driven either by a human through Godot's input actions or by `fighter_ai.gd`, "
        "so an AI fighter has exactly the player's abilities.")
    r.fig("components", os.path.join(FIG, "fig_components.png"), "Component view of the Godot client.", width=6.3)
    r.h2("4.3 Data Design")
    r.p("The AI service stores data in SQLite with write-ahead logging (`data/brain.db`). Every statement is "
        "parameterised. Figure {fig:er} shows the five tables, and Appendix C lists every column. A *window* row "
        "is the unit of learning. It holds the context vector, the chosen plan and its propensity, all plan "
        "probabilities, the advantage and the reward, so that any later policy can be evaluated offline (Section 4.6.5). "
        "The learned policy is stored separately as versioned NumPy snapshots (`v00001.npz` plus `.json`, one per "
        "match end, the latest few kept), "
        "written atomically by writing a temporary file and renaming it.")
    r.fig("er", os.path.join(FIG, "fig_er.png"), "Entity-relationship diagram of brain.db.", width=6.0)
    r.h2("4.4 Protocol Design")
    r.p("Table {tab:protov1} lists the Commander protocol (version 1), and Table {tab:protofighter} the local fighter "
        "socket. All messages are JSON objects with a `type` field. Rates are chosen so that a 20 s window holds "
        "enough data for stable features without flooding the socket.")
    r.table("protov1", "Commander protocol v1 over WS /v1/ws.", ["Direction", "Message", "Content and rate"],
            [["client to server", "hello", "protocol 1, role desktop, client API key; optional player model key"],
             ["server to client", "welcome", "session accepted"],
             ["client to server", "match_start", "level 1-10, cover points (at most 4,000), contested zones (at most 64), "
              "bot roster"],
             ["server to client", "match_ack", "match id"],
             ["client to server", "state", "player and bot positions, health and velocity, 10 Hz"],
             ["client to server", "events", "input categories, shots, hits and damage, every 0.25 s (buffer of 400)"],
             ["server to client", "plan", "plan id, roles, propensity, policy version; once per 20 s window"],
             ["server to client", "orders", "per bot: action, role, target position, hold, engage range, TTL; source "
              "template or llm"],
             ["server to client", "broadcast", "a short in-character line from the commander"],
             ["client to server", "order_result", "navigation status per order (SUCCESS, ALREADY_AT_GOAL, failure)"],
             ["client to server", "match_end", "outcome"],
             ["server to client", "match_summary", "windows, windows used for the update, policy version"],
             ["server to client", "error", "reason; more than 50 invalid messages closes the socket with code 1008"]],
            widths=[1.2, 1.1, 4.0], fs=9.5, source="`brain/protocol.py`, `server/session.py`")
    r.table("protofighter", "Local fighter socket WS /local/fighter (loopback and admin key only).",
            ["Message (client to server)", "Reply (server to client)", "Purpose"],
            [["hello {key, fighters[id, profile, control, hybrid]}", "ready {fighters[id, ok, error, engine]}",
              "load one engine per AI profile"],
             ["think {id, report}", "tactic {tactic, reason, say, latency_s}", "tactics mode: one of 7 tactics"],
             ["keys {id, situation, feats?}", "key {answer, key, chord} ... keys_done {n, first_s, total_s}",
              "key mode: presses streamed as they are parsed"],
             ["cache {id, feats}", "cached {head}", "Hybrid: a trusted first action from the answer base"],
             ["brief {id}", "briefed {s}", "warm the fixed prompt prefix before the match"],
             ["cancel {id}", "(none)", "stop a stale answer"],
             ["(any)", "fail {id, error}", "the model failed; the game keeps playing"]],
            widths=[2.2, 2.4, 1.7], fs=9.5, source="`server/local_fighters.py`")
    r.h2("4.5 Data Flow")
    r.p("Figure {fig:dfd} traces one decision. Telemetry becomes features; features become the context; the "
        "context selects a plan; the plan becomes orders; the fight that follows produces the reward; and the "
        "reward updates the policy. The archetype label is computed in parallel. It is used only for explanation "
        "and the LLM prompt, never as an input to the policy.")
    r.fig("dfd", os.path.join(FIG, "fig_dfd.png"), "Level-1 data flow of the Commander.", width=6.3)
    r.h2("4.6 Algorithm Design")
    r.h3("4.6.1 Behaviour features")
    r.p("Each window yields 22 raw features: movement, aim, input rhythm, engagement and survival. They are listed "
        "in Table {tab:features}. Each is normalised with statistics from the simulator (Equation {eq:z}). "
        "Missing values become 0, and the behaviour part is smoothed across windows (Equation {eq:ema}).")
    r.table("features", "The 22 behaviour features (brain/features.py).", ["Group", "Features"],
            [["Movement", "move_fraction, speed_norm (by 12 m/s), heading_change_rate, strafe_ratio, jump_rate, dash_rate, "
              "stationary_streak"],
             ["Aim and fire", "accuracy = (hits + 0.9) / (shots + 3), fire_rate, reaction_time"],
             ["Input rhythm", "apm, iki_mean, iki_cv, burstiness (key intervals under 80 ms), input_entropy (divided "
              "by log2 11), off_task_rate"],
             ["Engagement", "engagement_distance (divided by 90 m), approach_rate, retreat_after_damage, cover_proximity"],
             ["Resources", "pickup_rate, hp_mean"]], widths=[1.3, 5.0], fs=9.5)
    r.eq("z", r"z_j=\mathrm{clip}\left(\frac{f_j-\mu_j}{\sigma_j},\,-3,\,3\right),\qquad z_j=0\ \mathrm{if}\ f_j\ \mathrm{is\ missing}")
    r.eq("ema", r"\bar{z}_t=\alpha\,z_t+(1-\alpha)\,\bar{z}_{t-1},\qquad \alpha=0.5")
    r.p("The context adds six battle values *c*: the fraction of bots alive, the mean bot health, the player's "
        "health, the fraction of time elapsed, the normalised level min(1, L/3), and an EMA of past advantage with "
        "weights 0.7/0.3. A constant 1 is appended as a bias term (Equation {eq:x}).")
    r.eq("x", r"\mathbf{x}=[\,\bar{\mathbf{z}}\,;\,\mathbf{c}\,;\,1\,]\in\mathbb{R}^{22+6+1=29}")
    r.h3("4.6.2 Archetype labelling")
    r.p("Six archetypes describe typical play: RUSHER, CAMPER, FLANKER, LONG_RANGE, PANICKER and METHODICAL. Each has "
        "a prototype vector. The label distribution is a softmax over weighted squared distances to the prototypes "
        "(Equation {eq:arch}), with temperature 4. A *pressure* score, a sigmoid of the mean of burstiness, "
        "off-task rate and iki_cv, scales the bots' aim noise by (0.5 + pressure).")
    r.eq("arch", r"P(k\mid\bar{\mathbf{z}})=\frac{\exp(-D_k/\tau)}{\sum_{m}\exp(-D_m/\tau)},\qquad "
                 r"D_k=\sum_j w_j\,(\bar{z}_j-\mu_{kj})^2,\ \tau=4")
    r.h3("4.6.3 LinUCB with priors, discounting and softmax selection")
    r.p("The Commander uses disjoint LinUCB [@li2010] with K = 8 arms (Table {tab:plans}) and d = 29. Each arm keeps a "
        "matrix and a vector initialised from designer priors (Equation {eq:init}). The prior sets the bias weight "
        "to 0.5 and adds 0.3 p / ||p||^2 for the archetype that the designer table maps to that plan. The score is the "
        "linear estimate plus a confidence width (Equation {eq:ucb}). The plan is drawn from a softmax over the "
        "scores (Equation {eq:soft}), and its probability is logged as the propensity. After each window every "
        "arm is discounted [@russac2019]: its matrix toward the prior precision lambda I and its vector toward 0. "
        "The chosen arm is then updated with the reward (Equation {eq:upd}). The defaults are alpha = 0.5, lambda = 1, gamma = 0.995 and tau = 0.1.")
    r.eq("init", r"A_a=\lambda I_d,\qquad \mathbf{b}_a=\lambda\,\boldsymbol{\theta}^{\mathrm{prior}}_a,\qquad "
                 r"\hat{\boldsymbol{\theta}}_a=A_a^{-1}\mathbf{b}_a")
    r.eq("ucb", r"u_a(\mathbf{x})=\hat{\boldsymbol{\theta}}_a^{\top}\mathbf{x}+\alpha\sqrt{\mathbf{x}^{\top}A_a^{-1}\mathbf{x}}")
    r.eq("soft", r"\pi(a\mid\mathbf{x})=\frac{\exp(u_a/\tau)}{\sum_{b=1}^{K}\exp(u_b/\tau)}")
    r.eq("upd", r"\forall b:\ A_b\leftarrow\gamma A_b+(1-\gamma)\lambda I,\ \mathbf{b}_b\leftarrow\gamma\,\mathbf{b}_b;"
                r"\qquad A_a\leftarrow A_a+\mathbf{x}\mathbf{x}^{\top},\ \mathbf{b}_a\leftarrow\mathbf{b}_a+r\,\mathbf{x}")
    r.p("Because b is discounted toward 0 rather than toward lambda times the prior, the designer prior's "
        "influence fades over a long run, while A stays well conditioned. The prior therefore acts as a warm start, "
        "not as a permanent bias.")
    r.table("plans", "The eight counter plans (brain/plans.py).", ["Plan", "Formation", "Aim noise", "Fire multiplier",
                                                                   "Designer's intended counter for"],
            [["AMBUSH_CHOKE", "LINE", "0.028", "1.0", "RUSHER"], ["PINCER_PUSH", "PINCER", "0.030", "1.0", "CAMPER"],
             ["SUPPRESS_ADVANCE", "LINE", "0.032", "1.3", "LONG_RANGE"], ["COLLAPSE_RUSH", "CONVERGE", "0.034", "1.2",
                                                                         "METHODICAL"],
             ["BAIT_AND_PUNISH", "PINCER", "0.028", "1.0", "FLANKER"], ["ZONE_DENIAL", "DEFENSIVE_CLUSTER", "0.030", "1.0", "-"],
             ["SPREAD_HUNT", "DISPERSED", "0.032", "1.0", "-"], ["PRESSURE_RELIEF", "RETREATING_LINE", "0.060", "0.45",
                                                                  "PANICKER"]],
            widths=[1.6, 1.6, 0.8, 1.0, 1.4], fs=9.5)
    r.h3("4.6.4 Reward: the HP-race advantage band")
    r.p("A first version of the reward measured damage share. It was biased: an even fight scored about 0.75, because "
        "the bots' combined health pool is about four times the player's. Version 2 compares the fraction of each "
        "side's pool that the other side removed (Equation {eq:adv}). The reward is 1 inside the band [0.40, 0.50] "
        "and falls linearly to 0 at a distance of 0.4 (Equations {eq:dist} and {eq:rew}). Windows with no combat "
        "get 0.5. Asymmetric and Gaussian variants (sigma = 0.15) were also tested. **Discrepancy noted:** the "
        "docstring of `brain/reward.py` still shows the version-1 formula.")
    r.eq("adv", r"p=\frac{D_{\mathrm{dealt}}}{H_{\mathrm{bots}}},\qquad q=\frac{D_{\mathrm{taken}}}{H_{\mathrm{player}}},"
                r"\qquad a=\frac{p}{p+q}\ \ (a=0.5\ \mathrm{if}\ p+q=0)")
    r.eq("dist", r"d(a)=\max(0,\ 0.40-a,\ a-0.50)")
    r.eq("rew", r"r(a)=\max\left(0,\ 1-\frac{d(a)}{0.4}\right)")
    r.h3("4.6.5 Off-policy evaluation and retrieval")
    r.p("Because propensities are logged, a candidate policy can be scored on logged windows without being played "
        "[@swaminathan2015] (Equation {eq:ips}). For the LLM prompt, past windows similar to the current one are "
        "retrieved. Cosine-similarity ranks and reward ranks are fused with reciprocal rank fusion [@cormack2009] "
        "(Equation {eq:rrf}), with c = 60, the top 4 kept from a pool of 20.")
    r.eq("ips", r"\hat{V}_{\mathrm{IPS}}=\frac{1}{n}\sum_{i=1}^{n}w_i r_i,\qquad \hat{V}_{\mathrm{SNIPS}}="
                r"\frac{\sum_i w_i r_i}{\sum_i w_i},\qquad w_i=\frac{\pi_e(a_i\mid\mathbf{x}_i)}{p_i}")
    r.eq("rrf", r"\mathrm{RRF}(d)=\sum_{r\in\{\mathrm{cos},\,\mathrm{reward}\}}\frac{1}{c+\mathrm{rank}_r(d)},\qquad c=60")
    r.h3("4.6.6 LLM commander")
    r.p("The policy chooses the plan, and the LLM only writes orders inside it. The prompt lists the archetype and "
        "its evidence, the plan and its rationale, and each living bot's id, role, health, distance and allowed "
        "actions. It also includes up to three matching doctrine rules (from a playbook of 28) and similar past "
        "situations. A JSON schema is "
        "built for each request: `prefixItems` fixes every bot_id with `const`, and each action is limited to that "
        "bot's role. Llama.cpp turns the schema into a grammar, so the model cannot produce an unknown bot or an "
        "action outside its role. A validator checks the roster again, and one repair attempt is allowed. The "
        "scheduler keeps only the latest request per match and drops requests older than 8 s.")
    r.h3("4.6.7 LLM fighters, aim and delay compensation")
    r.p("In tactics mode the model returns `{tactic, reason, say}`, choosing one of seven tactics every 2.5 s. In "
        "key mode it returns up to six presses, such as `R R M S S Q+S`, under a GBNF grammar [@llamacpp]. Each key "
        "is pressed as soon as it is parsed. The situation includes aim hints, written as the turn keys that face "
        "the enemy. In Godot the hint leads a moving enemy by the expected answer delay (Equation {eq:lead}). The "
        "scripted playbook fighters aim with an error that grows with distance d and falls with skill s "
        "(Equation {eq:aim}); a new error is drawn every 0.25-0.4 s.")
    r.eq("lead", r"t_{\mathrm{lead}}=\min\left(0.8\ \mathrm{s},\ \bar{t}_{\mathrm{first}}+0.15\ \mathrm{s}\right)")
    r.eq("aim", r"\sigma_{\mathrm{aim}}=d\,\tan\theta_s+0.12\,(1.6-s)\ [\mathrm{m}],\qquad "
                r"\theta_s=1.4^{\circ}\,(1.8-1.2\,s),\qquad s\in[0,1]")
    r.h3("4.6.8 Hybrid control")
    r.p("Section 7.6 shows that no single latency strategy works in every case. The Hybrid mode therefore orders "
        "the sources of control as in Figure {fig:hybrid}. A cached first action may play only for a situation "
        "type that the model has been agreeing with. Every live answer is first compared with what the cache "
        "would have said for the same situation (a *shadow check*). Each type's agreement rate is shrunk toward "
        "the overall rate (Equation {eq:trust}), with k = 4, and the type is trusted when the result is at least "
        "0.5. A human-like aim error is added to the hints (Equation {eq:noise}). No shot is allowed within "
        "about 0.22 s of an enemy coming into view, and the field of view is 120 degrees.")
    r.fig("hybrid", os.path.join(FIG, "fig_hybrid.png"), "Order of control sources in the Hybrid mode.", width=6.2)
    r.eq("trust", r"\rho_s=\frac{a_s+k\,\bar{g}}{n_s+k},\qquad \mathrm{type}\ s\ \mathrm{trusted\ when}\ \rho_s\geq 0.5")
    r.eq("noise", r"\Delta\sim\mathcal{N}\left(0,\ (1.5+0.04\,\omega)^2\right)\ [^{\circ}],\qquad "
                  r"\omega=\frac{|\mathbf{v}_{\mathrm{rel}}\times\hat{\mathbf{u}}|}{\max(d,\ 1\,\mathrm{m})}\ "
                  r"[^{\circ}/\mathrm{s}]")
    r.h2("4.7 Interaction Design")
    r.p("Figure {fig:seqcmd} shows one Commander window, and Figure {fig:seqhyb} one Hybrid key-mode exchange. "
        "Figure {fig:campaign} shows the campaign flow. Level L has min(8, 4 + L/2) aliens with 80 + 10(L - 1) health "
        "each, and their aim and fire rate rise across the ten levels (Section 5.2). Figure {fig:lan} shows the LAN "
        "deployment.")
    r.fig("seqcmd", os.path.join(FIG, "fig_seq_commander.png"), "Sequence of one Commander decision window.", width=6.3)
    r.fig("seqhyb", os.path.join(FIG, "fig_seq_hybrid.png"), "Sequence of a Hybrid key-mode request and a cache "
                                                             "fallback.", width=6.3)
    r.fig("campaign", os.path.join(FIG, "fig_campaign.png"), "Activity diagram of the 10-level Commander campaign.",
          width=6.0)
    r.fig("lan", os.path.join(FIG, "fig_lan.png"), "LAN deployment through the Colyseus relay.", width=5.6)
    r.h2("4.8 Security Design")
    r.bullets(["**Rate and size limits:** a token bucket allows 20 messages per second (burst 40) per socket; "
               "messages are limited to 64 KB; more than 50 invalid messages closes the socket with code 1008.",
               "**Authentication:** session tokens are HMAC-SHA256 values compared in constant time (`compare_digest`), "
               "valid for 30 days, issued at most 10 times per IP per hour; admin routes need loopback and `X-Admin-Key`.",
               "**Local routes:** `/local/*` reject any request that carries proxy headers (`is_direct_local`).",
               "**No code execution from data:** doctrine conditions are parsed by a safe AST evaluator. It "
               "replaced an earlier `eval()`.",
               "**Keys:** players' API keys live in the OS keyring and are never written to logs or files.",
               "**Learning integrity:** a plausibility gate rejects windows with APM above 1500, near-perfectly regular "
               "key intervals (iki_cv < 0.03 with 30 or more keys) or speed above 40 m/s. One player may contribute at "
               "most 240 updates per day, and at most 25% of all updates once the daily total exceeds 200.",
               "**Known gap:** the LAN relay has no authentication. It is meant for trusted local networks only."])
    r.h2("4.9 Design Trade-offs")
    r.table("tradeoffs", "Main design decisions and the alternatives rejected.", ["Decision", "Alternative", "Reason"],
            [["Contextual bandit over 8 plans", "Deep RL policy over raw actions", "Few decisions per match, the need to "
              "explain each one, and logged propensities for offline evaluation."],
             ["LLM writes orders inside the chosen plan", "LLM chooses the plan", "Keeps learning measurable; the LLM "
              "is optional and replaceable."],
             ["Per-request grammar", "Generic JSON grammar or free text", "60/60 valid answers against 0.55 and 0.483 "
              "(Section 7.4)."],
             ["Local model by default", "Cloud API", "First key about 0.10 s against 1.24 s or more, plus "
              "rate limits and stalls."],
             ["Host-authoritative LAN through a relay", "Dedicated server", "No server to run; the host already "
              "simulates the AIs."],
             ["Hybrid with shadow-checked first actions", "Full-answer signature cache", "The cache agreed with the "
              "model in only 14-53% of live checks, and two situations with one signature got the same full answer "
              "only 25-29% of the time (Sections 7.6 and 7.7)."],
             ["No key pooling across players", "Shared key pool", "Breaks the provider terms [@googleterms]."]],
            widths=[1.9, 1.7, 2.7], fs=9.5)


def ch5(r):
    r.chapter("Implementation")
    r.h2("5.1 Development Environment and Code Base")
    r.p("The project was developed on Windows with a Python 3.11.9 virtual environment and the Godot 4.7.2 editor. "
        "Table {tab:loc} gives the size of each part. Every source file starts with the author's signature "
        "header (Section 5.10).")
    r.table("loc", "Code size by part (non-blank lines, measured with .tools/loc.py).", ["Part", "Files", "Lines"],
            [["godot/scripts (client)", "29", "10,065"], ["godot/shaders", "4", "172"],
             ["godot/tools (tests, previews)", "23", "1,128"],
             ["brain (features, archetypes, policy, LLM)", "19", "2,487"], ["server (AI service)", "12", "2,136"],
             ["sim (simulator, training)", "12", "1,984"], ["client (Python pilots, profiles, answer caches)", "31", "9,011"],
             ["tools (experiments, benchmarks, authorship, report)", "56", "8,080"],
             ["tests (14 test files, conftest, package file)", "16", "1,419"], ["rag_system (doctrine playbook)", "4", "211"],
             ["server/colyseus (relay)", "1", "136"]], widths=[3.5, 0.8, 1.0], fs=10,
            source="measured with .tools/loc.py after the last code change")
    r.h2("5.2 Game Client")
    r.p("`project.godot` uses the Forward+ renderer, 60 physics ticks per second, a 1280 x 720 base resolution "
        "(full screen by default) and 2x MSAA. Table {tab:fighter} lists the fighter and bot constants, which are "
        "the same for humans and AIs.")
    r.table("fighter", "Fighter and bot constants (fighter.gd, bot.gd, fighter_ai.gd).", ["Item", "Value"],
            [["Movement", "walk 6, sprint 9, crouch 3 m/s; jump 4.8 m/s; dash 26 m/s for 0.15 s, cooldown 0.8 s"],
             ["Rifle", "fire interval 0.15 s, damage 20, range 120 m, magazine 30, reserve 90, reload 1.4 s"],
             ["Health and parry", "100 HP; parry window 0.3 s, cooldown 1.2 s, 70-degree arc"],
             ["Scope and body", "FOV 70 to 17.5 degrees (4x); standing height 1.8 m, crouched 1.1 m"],
             ["Power-ups and pickups", "shield 5 s; speed 1.5x for 6 s; triple shot 6 s; health +40; ammo +30; respawn 15 s"],
             ["Arena rules", "respawn 3 s; first to 5 kills or 180 s (configurable)"],
             ["AI perception", "110 m view, 220-degree cone (always visible within 4 m), hearing 15 m, radar every 6 s "
              "with up to 6 m of noise; Hybrid uses a 120-degree cone"],
             ["AI aim (skill s)", "Equation {eq:aim}; reaction (0.55 - 0.35s) seconds; turn (200 + 400s) degrees/s (0.34 s and "
              "440 degrees/s at the default s = 0.6); fires only below 2 degrees of aim error"],
             ["Commander bot", "speed 5 m/s, fire 0.8 s, damage 8, sight 60 m, shooting range 45 m"]],
            widths=[1.6, 4.7], fs=9.5)
    r.p("**Maps.** `world.gd` builds a 220 m world with a 70 m play radius and bakes a navigation mesh: cell size "
        "0.3 / 0.25, agent radius 0.6, maximum climb 0.5 m, maximum slope 40 degrees [@godotnav]. Tall boxes are "
        "carved out of the mesh as obstructions. *City streets* is built entirely in code by `city_builder.gd` "
        "(x from -40 to 40, z from -48 to 48). This replaced an imported street model whose walls were hollow. "
        "The city builds in about 1.5 s with 1,031 spawn spots and 215 cover points. *Open hills* builds in about "
        "1.0 s, with 122 cover points, 2,423 navigation polygons and grass at 1.9 tufts per square metre.")
    r.p("**Commander campaign.** `main.gd` has ten levels. Level L has min(8, 4 + L/2) aliens with 80 + 10(L - 1) "
        "health; their aim multiplier falls from 1.3 to 0.65 (steadier aim) and their fire multiplier rises from "
        "0.8 to 1.25. The next level starts after 8 s or on Enter, and the best level is saved in the preferences. "
        "Without the AI service the aliens attack on their own, and the HUD says so.")
    r.p("**Crouch.** `crouch_pose.gd` poses the Mixamo skeletons procedurally, because the character packs have no "
        "crouch animation. Figure {fig:crouch} shows the result.")
    r.h2("5.3 AI Service")
    r.p("`server/app.py` creates the FastAPI application. Table {tab:routes} lists the routes. A `Session` object "
        "per Commander connection owns a `MatchBrain`, merges LLM orders over template orders for the current "
        "window, and persists window records. CORS is enabled only for the public HTTP endpoints and only for "
        "allowed origins. The WebSocket checks the Origin header itself.")
    r.table("routes", "AI service routes.", ["Route", "Access", "Purpose"],
            [["GET /v1/health", "public", "liveness; reports protocol, author and fingerprint"],
             ["POST /v1/consent", "public, 10 per IP per hour", "anon_id + consent version, returns a 30-day HMAC token"],
             ["POST /v1/data/delete", "token", "delete this player's stored data"],
             ["WS /v1/ws", "client key", "Commander protocol v1 (Table {tab:protov1})"],
             ["/admin, /admin/status, /admin/logs, POST /admin/policy/{freeze, unfreeze, rollback}",
              "loopback + X-Admin-Key", "dashboard, status, logs; freeze, unfreeze or roll back the policy"],
             ["/local/ais, /local/ais/cloud, /local/ais/remove, /local/ais/test", "loopback + local key",
              "list and test AIs; keys go to the OS keyring"],
             ["/local/models, /local/catalog, /download, /cancel, /delete", "loopback + local key", "model files and "
              "checksum-verified downloads"],
             ["WS /local/fighter", "loopback + admin key", "LLM fighters (Table {tab:protofighter})"]],
            widths=[2.2, 1.5, 2.6], fs=9.5)
    r.h2("5.4 The Brain")
    r.p("`brain/features.py` accumulates samples into windows and computes the features. `brain/archetypes.py` "
        "labels them. `brain/match_brain.py` runs the window life cycle: template orders every 2 s, an LLM request "
        "every 8 s, and a plan every 20 s. Listing 5.1 shows the core of the LinUCB update.")
    r.code("""# brain/policy/linucb.py (excerpt)
def update(self, arm: int, x, r: float) -> None:
    x = np.asarray(x, dtype=float)
    with self._lock:
        if self.gamma < 1.0:                      # discount every arm toward lambda * I
            eye = np.eye(self.d)
            self.A = self.gamma * self.A + (1.0 - self.gamma) * self.lam * eye[None, :, :]
            self.b = self.gamma * self.b
        self.A[arm] += np.outer(x, x)
        self.b[arm] += r * x
        self.n_updates += 1""")
    r.p("Listing 5.1: the LinUCB update (Equation {eq:upd}).", style="Source Note")
    r.p("**Warm start.** `sim/train.py` ran 64 simulated careers with gamma = 1. The careers were merged as "
        "A = lambda I + sum(A_k - lambda I) and b = lambda theta + sum(b_k - lambda theta), and the result was "
        "saved as `policy_v001`. Snapshots are written atomically, and the policy can be frozen from the "
        "dashboard.")
    r.h2("5.5 LLM Commander")
    r.p("`brain/llm/commander.py` builds the prompt and the per-request schema, and validates the answer. "
        "`brain/llm/scheduler.py` keeps the latest request per match and lets at most four matches use the server's "
        "model. It runs one worker for a local model, four for a remote server and eight when players bring their "
        "own keys (`server/app.py`), so with the default local model requests run one at a time. "
        "`brain/llm/engine.py` wraps llama-cpp-python with a 4,096-token context, all layers on the "
        "GPU, flash attention on and temperature 0.2. Without flash attention the CUDA build produced garbage output "
        "for Qwen2. `brain/llm/providers.py` supports OpenAI-compatible servers and cloud presets, and lowers "
        "`reasoning_effort` step by step when a provider refuses a value.")
    r.h2("5.6 LLM Fighters")
    r.p("**Tactics mode** (`client/pilot.py`) sends a report with time left, score, the fighter's own health, ammo "
        "and cover, up to three enemies (visible, last seen, or unknown), pickups, and the damage dealt and taken "
        "in the last 5 s. The model chooses RUSH, FLANK, HOLD_COVER, SNIPE, ADVANCE, RETREAT or GRAB_PICKUP, with a "
        "reason of at most 70 characters and a line of at most 80 characters.")
    r.p("**Key mode** (`client/key_pilot.py`) uses a fixed prompt prefix (rules plus 12 few-shot examples) followed "
        "by the current situation; a whole request measured 1,925 prompt tokens in the key-mode benchmark. "
        "Llama.cpp keeps the shared prefix in its key-value cache, so each new request mainly processes the "
        "situation text. Answers are limited to 20 tokens. One stream parser (`KeyStreamParser` in "
        "`client/key_pilot.py`) reads the answer as it arrives. In the Godot game it runs inside the AI service "
        "(`server/local_fighters.py`), which sends each parsed press to `fighter_ai.gd` as a `key` message, so a key "
        "is pressed the moment its letter appears. The next request is sent before the current keys run out. A "
        "briefing request warms the cache before the match.")
    r.p("**Delay compensation.** Three measures help: the aim lead of Equation {eq:lead}; a glide that keeps the "
        "model's own last move for up to 1 s when there are 2 m of room; and a `reasoning_effort` ladder (none, "
        "minimal, low) for cloud models. The `--keys-v1` flag turns the first two off for comparison.")
    r.h2("5.7 Answer Base and Hybrid Mode")
    r.p("`client/answer_cache.py` holds three caches, each built on the previous one:")
    r.bullets(["`AnswerCache`: answer counts per coarse situation signature;",
               "`KnnCache`: nearest neighbours on a 13-value situation vector, serving only the first action;",
               "`HybridCache`: adds shadow checks and per-type trust."])
    r.p("`server/answer_base.py` keeps one base per AI profile under `data/answer_cache/`. It validates the "
        "situation numbers sent by the game and saves the base after each match. In Godot, choosing "
        "**Hybrid** in the menu enables the control order of Figure {fig:hybrid} in `fighter_ai.gd`, and the HUD "
        "card shows a HYBRID or CACHED badge with the cached share. Listing 5.2 shows how a cached first action is "
        "played.")
    r.code("""# godot/scripts/fighter_ai.gd (excerpt)
func on_cached(msg: Dictionary) -> void:
    var head := str(msg.get("head", ""))
    if head == "" or _current != null or not _queue.is_empty():
        return                       # a live answer arrived first: it always wins
    for tok in head.split(" ", false):
        var ks: Array = _hint_keys if tok == "AIM" else [tok.trim_prefix("+")]
        for k in ks:
            if KEYS.has(k):
                _queue.append({"keys": [k], "left": KEYS[k][1] * KEY_STEP_S, "started": false})
    if not _queue.is_empty():
        _answer = -2                 # the next live answer replaces these presses
        _from_cache = true""")
    r.p("Listing 5.2: playing a cached first action in Godot.", style="Source Note")
    r.h2("5.8 LAN Multiplayer")
    r.p("`server/colyseus/index.js` defines a `fight` room for up to 8 players. The player who hosts runs the "
        "simulation and the AIs (hits, kills, respawns, pickups), and sends snapshots at 20 Hz. Every other player "
        "moves their own fighter locally and sends its position, aim and shots about 30 times per second "
        "(`lan.gd`, `arena.gd`). Matches are discovered by a UDP probe on port 47811, or joined by typing an "
        "address. The relay carries messages over WebSocket (TCP port 2567). A check on one PC with two game "
        "instances (host, joining player and one AI, 42 s) ended with the same score on both instances. The "
        "earlier Pygame version used UDP with input replay and was tested under 5% simulated packet loss; that "
        "test does not apply to the Godot relay.")
    r.h2("5.9 Simulator and Experiment Tooling")
    r.p("`sim/` reproduces the game's rules headlessly at 20 Hz: the arena generator, player physics, weapons, "
        "scripted archetype agents, and bots running the counter plans. It covers both the Commander (`sim/engine.py`) "
        "and fighter duels (`sim/fighters.py`). `tools/experiments/` holds the experiment tools:")
    r.bullets(["the staged study: fixed sweep, screening, grid, successive halving and confirmation;",
               "`arch_compare.py`, `slot_bench.py` and `batch_cache.py` for the latency architectures;",
               "report generators that recompute every number from stored runs."])
    r.h2("5.10 Authorship and Provenance")
    r.p("The code, the name Elder Mind and the other assets are solely owned by Tarun Kumar "
        "Jain. Every source file (`.py`, `.gd`, `.gdshader`, `.js`, `.ps1`, and the `.tex`, `.sty` and `.bib` "
        "sources of this report) starts with two lines: a visible copyright notice naming the owner, "
        "and a signature computed as HMAC-SHA256 of the owner's name, a version tag (EM3) and the file's path, "
        "using a secret key. The key is kept in the OS keyring, never in the repository. `AUTHORS.md` records a "
        "public fingerprint of the key, which the git history dates. The game menu shows \"BY TARUN KUMAR "
        "JAIN\", the AI service reports the owner and a project fingerprint on `/v1/health`, and "
        "generated reports end with the notice. `tests/test_authorship.py` fails if any file lacks the current "
        "header. Appendix G describes the check.")
    r.h2("5.11 Problems Encountered and Fixed")
    r.table("bugs", "Notable problems found during implementation and their fixes.", ["Problem", "Cause", "Fix"],
            [["Doctrine rules used `eval()`", "unsafe code execution", "safe AST evaluator (`brain/rules.py`)"],
             ["Garbage LLM output on CUDA", "Qwen2 without flash attention", "`flash_attn=True`"],
             ["Commander orders invalid (33/60)", "generic grammar allowed wrong bots and actions", "per-request "
              "roster schema (60/60)"],
             ["An even fight scored about 0.75", "damage share against a 4x larger HP pool", "HP-race advantage "
              "(Equation {eq:adv})"],
             ["0-0 duels", "fighters shot into low cover", "clear-shot check; jump or step around"],
             ["Hollow city walls", "imported street model", "city rebuilt in code (`city_builder.gd`)"],
             ["Browser build froze", "CORS, pointer lock and a top-level import", "fixed (build later superseded)"],
             ["`engine_for` TypeError", "argument mismatch", "fixed and covered by a test"],
             ["Answer cache locked itself out", "gate closed, so no new checks", "shadow checks (HybridCache)"],
             ["12 claims about the old game unsupported", "earlier development-diary entries (Bayesian network, "
              "k-means states, morphing maps and others)", "listed and corrected after the code review of "
              "2026-10-22/23 (`docs/history/dev_diary.md`)"]],
            widths=[1.9, 2.0, 2.4], fs=9.5)
