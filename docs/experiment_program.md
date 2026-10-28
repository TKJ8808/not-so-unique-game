# Experiment Program

The simulation experiments: what was planned, what ran, and how it was analysed. Results are in `docs/report/simulation_results.md` (generated) and summarised in `docs/simulator.md`.

The full catalogue of candidate approaches (48 factors, 150 levels, in families from movement to LLM back-ends) is the approach registry in `docs/approach_pairing_and_failure_report.md` section 2, with priors per pair in sections 5–6. Only the factors implemented in code were run; the rest of the registry is untested.

## 1. What was run

| Factor | Levels |
|---|---|
| Policy | designer table, random, legacy (`meta_controller.py` port), LinUCB with no warm start, with designer priors, with simulation pretraining (`policy_v001`) |
| alpha (exploration) | 0.1, 0.5, 1.0, 2.0 |
| gamma (discount) | 1.0, 0.995, 0.99 |
| tau (softmax temperature) | 0.05, 0.1, 0.25 |
| lambda (prior strength) | 0.5, 1.0, 5.0 |
| Reward | linear, asymmetric, Gaussian flow band |
| Bot movement | straight (original), BFS (the game's), A* + string pulling + steering |
| Decision window | 10, 20, 30 s |
| Context | full, behaviour only, battlefield only |
| Feature smoothing (EMA alpha) | 0.3, 0.5, 1.0 |
| Idle-window reward | 0.5, 0.25 |

The full grid is 314,928 combinations. The staged design below covers every pair of levels with 29 configurations.

## 2. Stages

| Stage | Design | Careers | Seeds |
|---|---|---|---|
| fixed | Each of 8 plans fixed for a whole match, against each archetype and skill band; defines the measured-best ("oracle") table | 1,152 | 1,000,000+ |
| screen | 29-row pairwise covering array (all 584 level pairs) + 5 baselines, 60 careers each | 2,040 | 1+ |
| grid24 | Policy x reward x movement grid, 40 careers per cell | 960 | 100,000+ |
| halving round 1 | Best screening rows + baselines matched on movement and window, 60 careers each | 1,680 | 200,000+ |
| halving round 2 | Top 4 candidates, 120 careers each | 480 | 250,000+ |
| confirm | 3 finalists + matched baselines, 100 careers each, held-out seeds | 1,800 | 300,000+ |

A career is one persistent policy facing 10 simulated players for 3 levels each (30 matches). Careers are the independent units. Within a stage all cells share seeds, so comparisons are paired. Policy pretraining used seeds 500,000+.

## 3. Metrics

- **Primary: match flow** = engagement x flow band on the whole-match HP-race advantage. Engagement = min(1, combat volume / 0.5). Avoiding fights scores near 0.
- Secondary: matches in band, window flow, engaged flow, idle share, player win rate, counter-effectiveness (logged only), bot stuck fraction.
- Two earlier primary metrics were replaced before the main run (damage share; HP race without engagement). Why: `docs/simulator.md`, "Metric history".

## 4. Analysis

- 95% intervals over careers (t intervals); paired bootstrap (4,000 resamples) for differences.
- Holm correction over the primary-metric comparisons in the confirmation stage.
- **Gate 2:** a learned policy passes against a reference if the paired difference in match flow is positive with Holm-adjusted p < 0.05, against baselines that use the same movement and window.
- Off-policy estimates (IPS, SNIPS) of deployable policies from the random policy's logged decisions.

## 5. How to rerun

```powershell
.\.venv\Scripts\python.exe -m tools.experiments.program fixed      # or screen, grid24, halving, confirm
powershell -ExecutionPolicy Bypass -File tools\experiments\run_program.ps1   # everything, then the report
.\.venv\Scripts\python.exe -m tools.experiments.report             # regenerate the report from data/experiments.db
```

Stored careers are keyed by configuration hash and seed, so an interrupted run resumes where it stopped.
