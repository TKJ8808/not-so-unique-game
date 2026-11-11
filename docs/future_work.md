# Future Work

What the project measured, what it did not, and where the larger research plans are.

## 1. Simulation versus real players (to be filled in)

Every learning result so far comes from scripted simulated players (`sim/agents.py`). The next step is to repeat the key comparisons with people. This needs ethics approval first; data collection has not started.

| Question | Simulation result | Real players | Status |
|---|---|---|---|
| Does the archetype label match how a person plays? | Accuracy 0.87–1.00 per archetype (session EMA) | _not measured_ | Needs labelled sessions or self-reports |
| Do the 22 features separate players at all? | k-means ARI 0.60 at k = 6 (`docs/report/clustering_v2.md`) | _not measured_ | Rerun `python -m tools.cluster_v2 --source brain` on stored windows |
| Does the learned policy keep fights closer than the designer table? | +0.05 to +0.09 match flow (`docs/report/simulation_results.md`) | _not measured_ | A/B by match, same server, logged propensities |
| Does it beat random plan choice? | Only with A* movement (+0.027) | _not measured_ | Same A/B; needs many more matches than the simulator |
| Do players notice or enjoy the adaptation? | Not measurable in simulation | _not measured_ | Short questionnaire after a session |
| LLM orders vs template orders | Not compared in play | _not measured_ | Toggle `llm_enabled` per match and compare match flow |

Planned method: the browser build or the desktop client in `web` role (consent screen), the live server with the policy reset to `policy_v001`, and off-policy estimates from the logged propensities (`tools/experiments/stats.py`).

## 2. Open items from the simulation results

1. **The policy does not concentrate.** Within a 30-match career the learned plan choices stay close to uniform (entropy 0.98–1.00). Try lower exploration (alpha, tau), a warm start trained with the client's movement mode, and server-wide pooling over many players.
2. **Movement dominates difficulty.** BFS bots already keep the HP race near the band, so plan choice matters little there. A difficulty knob (bot aim, reaction time, count) as an extra action may matter more than plan choice.
3. **A* at 10 s windows** was not confirmed; repeat before changing the server's default window.
4. **Per-bot learning** (`legacy/pygame_v1/bot_ai/`) and formations (`legacy/pygame_v1/docs/ai_system/10_formation_system.md`) are not used.

## 3. Larger research plans (Task 0 documents)

| Document | What it covers |
|---|---|
| [llm_game_agent_report.md](llm_game_agent_report.md) | Feasibility and design of an LLM agent that plays games in general: perception, reasoning, memory, action, providers, cost, benchmarks, failure tables |
| [experiment_program.md](experiment_program.md) | The full experiment catalogue (families A–H) with priors, staged design and power analysis. Only the implemented subset was run |
| [approach_pairing_and_failure_report.md](approach_pairing_and_failure_report.md) | Every approach paired with every other, failure analysis (FMEA), AI concept map, and in section 10.1 the measured results that replaced the priors |
