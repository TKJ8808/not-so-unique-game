# Findings: three AI-fighter architectures compared (run r1)

The tables and charts are in [report.md](report.md). They are generated from `data/arch_compare/r1/` by `python -m tools.experiments.arch_report --run r1`.

## What was compared

**Arms.** Each arm is one way of running the AI fighter.
- **Base:** the game as it is today. The playbook stands in when the model's keys run out.
- **Panel plan:** no playbook (the fighter stands still while waiting), fair perception, and a 0.22 s reaction floor.
- **Kiro plan:** the panel plan, plus three changes:
  - glide: the fighter keeps the model's last move for up to 1 s;
  - aim led by the expected answer delay;
  - three staggered requests in flight for cloud models.
- **User plan:** the Kiro plan, plus a per-model answer base. It is built offline from the model's own play, served while the live answer is on its way, checked against that answer and updated.

**Setup.**
- Duels in the Python arena (`sim/fighters.py`), played in real time: the game does not wait for the model.
- The opponent is the built-in playbook at skill 0.6. It stands in for a human player, and no people took part.
- Matches end at 5 kills or 60 s (45 s for Gemini). Seeds 101–104 are the same for every arm.

**Models.**
- Full matches: local Qwen2.5 0.5B, 1.5B and 3B (Q4, RTX 4060), and Gemini 3.1 Flash-Lite on the saved key.
- Latency and validity probes only: three free OpenRouter models. The free tier allows 20 requests per minute and 50 per day, which cannot cover a real-time match.

**Code.**
- `client/key_pilot_lab.py` and `client/answer_cache.py` implement the arms.
- `tools/experiments/arch_compare.py` runs the matches; `tools/experiments/slot_bench.py` runs the multi-fighter benchmark.
- The game's own `client/key_pilot.py` and the Godot game were not changed.

## Results

1. **Local models deliver the goal in every arm.**
   - First key in 0.10 s (0.5B and 1.5B) and 0.15 s (3B), measured at the game's 20 Hz tick. The slot bench measured 0.087–0.093 s exactly for one fighter.
   - The model drove 97–99% of game steps on average (lowest single match 94%). The playbook drove about 0%, even in Base, because the keys rarely run out.
   - With a local model, the arm choice changes almost nothing in latency or in who decides. Hit rate and kills-minus-deaths differences between arms are smaller than the spread between seeds (n = 4).
2. **One engine per fighter is the largest measured gain** (Qwen 1.5B, `slot_bench.json`).

   | Fighters at once | Shared engine (today) p50 / p95 | One engine per fighter p50 / p95 |
   |---|---|---|
   | 2 | 0.09 / 1.57 s | 0.09 / 0.10 s |
   | 4 | 0.55 / 2.53 s | 0.10 / 0.14 s |

   This matters for Free-for-all and Teams. Duels have only one LLM fighter.
3. **Cloud (Gemini Flash-Lite) cannot reach low latency.**
   - Today the API was congested (HTTP 503s) and the free tier rate-limited at about one request per few seconds (HTTP 429).
   - First key: median per match 2.4–9.8 s, with stalls of up to 26 s. Earlier days measured 1.24 s.
   - **Base:** the playbook drove 92% of the time. That is why Base had the best kills-minus-deaths (−0.25) and enjoyment proxies: the playbook was playing, not the model.
   - **Without the playbook**, the fighter stood idle 60–86% of the time:

     | Arm | Live model | Cache | Glide | Idle |
     |---|---|---|---|---|
     | Panel plan | 14% | 0% | 0% | 86% |
     | Kiro plan | 24% | 0% | 13% | 63% |
     | User plan | 20% | 9% | 11% | 60% |

   - **More requests in flight raised the failure rate:** 41% of calls failed in the Kiro plan and 77% in the User plan, mostly HTTP 429. Staggering requests helps a paid key, but a free key runs into its rate limit.
4. **The answer cache rarely agreed with the live model.** Agreement means the live answer for the same situation signature matched the cached answer it checked.

   | Model | Same answer | Same first action |
   |---|---|---|
   | 0.5B | 2 of 10 (20%) | 4 of 10 |
   | 1.5B | 1 of 7 (14%) | 3 of 7 |
   | 3B | 8 of 15 (53%) | 8 of 15 |
   | Gemini | 0 of 1 | 1 of 1 |

   - **Coverage:** 400 offline answers gave 92–115 signatures, of which about 40 could be served. Gemini's 120 answers took 900 s to collect and gave 8 servable signatures.
   - Locally the cache was almost never needed. With Gemini it cut idle time by about 3 points against the Kiro plan, but it raised failed calls and disagreed with the model.
5. **Skill, not latency, limits enjoyment.**
   - Every local model lost almost every match to the playbook "player": kills minus deaths −3 to −5, AI hit rate 3–8%.
   - Only 0–17% of combat windows were competitive (player advantage 0.35–0.65).
   - The AI's reaction (enemy in view to first shot, median) was 0.45–1.76 s, slower than a person in every arm. The reaction floor therefore almost never binds, and the AI is not superhuman at this skill level.
6. **OpenRouter free models** (probe, 10 real situations each):

   | Model | Valid answers | First key p50 / p95 | Aim hint followed |
   |---|---|---|---|
   | nvidia/nemotron-3.5-lightning | 10/10 | 0.76 / 1.36 s | 2 of 8 |
   | liquid/lfm-3-1.7b | 0/10 (no keys in the answers) | – | – |
   | google/gemma-4-26b-a4b-it | 0/10 (HTTP 429 from the provider) | – | – |

## Conclusion

- **For "the LLM plays every action, with almost no latency, no playbook":**
  - The local model with one engine per fighter (the Kiro plan, and equally the panel plan) is the only setup that works: about 0.1 s and about 98% model-driven.
  - The answer cache adds little and agrees with the model too rarely to stand in for it.
  - Cloud APIs, including fast free ones, stay above about 0.7 s, and the free tiers cannot sustain real-time key mode.
- **The next useful work is skill:** fine-tuning the local model, then fair perception so improved skill stays fair. The per-fighter engine change belongs in the Godot game.

## Limits

- Only 4 seeds per arm and model, so most differences between arms are within noise.
- The opponent is the playbook, not people. "Enjoyment" here means proxies from the match: closeness, competitive windows and activity.
- Gemini's results reflect a congested day and a free-tier rate limit.
- The Python arena is not the Godot game.
- First-key times in matches are measured at 20 Hz tick resolution.
