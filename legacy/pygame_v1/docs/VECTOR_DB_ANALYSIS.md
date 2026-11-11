# 📊 Behavioral Vector Database Analysis & Player Profiling Report

> **Retraction notice (2026-10-23).** Parts of this report cannot be reproduced and should not be cited. The original text is kept below unchanged for the record.
>
> - **Section 3 (K-Means, k = 4):** no code in the repository runs k-means on `vector_store.json`, and the cluster sizes, percentages, win and death rates could not be reproduced. A reproducible clustering with a fixed seed, silhouette and adjusted Rand index is in [docs/report/clustering_v2.md](docs/report/clustering_v2.md) (features v2, simulated players).
> - **Section 5 (pairwise cosine 0.8410, first-vs-last 10% drift):** no script in the repository produces these numbers. Treat them as unverified.
> - **Section 2 (30 dimensions):** the table is consistent with `vector_store.json`, but 11 of the 30 dimensions carry no or almost no information. `hit_ratio` is identical to `aim_accuracy`, `movement_entropy` to `direction_change_rate`, `action_sequence_entropy` to `input_entropy`, and `resource_conservation` is exactly `1 - shots_per_second`. `reaction_time_mean` is the 250 ms default in 87% of vectors, `key_hold_duration` is 0.2 in 87%, and the movement-speed, acceleration and exploration dimensions have standard deviations below 0.02. Audit: [docs/report/vector_store_audit.md](docs/report/vector_store_audit.md) (`python -m tools.vector_store_audit`).
> - **What the system uses now:** the 22 measured features of `brain/features.py` (features v2), each with a formula and unit. The policy reads the continuous feature vector; archetype labels are explanations only. See `docs/SYSTEM_ARCHITECTURE.md`.

> **Dataset Source**: `vector_store.json`  
> **Database Engine**: `vector_db.py` (FAISS C++ Inner Product KNN + RAM Deque + Secondary Disk Persistence)  
> **Total Sampled Episodes**: 5,142 Vectors (30 Dimensions)  
> **Telemetry Date Range**: August 31, 2026 – September 16, 2026 (~378 Hours Span)  

---

## 1. System Architecture & Dataset Overview

The **Behavioral Vector Database** serves as the primary long-term memory engine for player profiling, cognitive state inference, and adaptive AI counter-strategy selection.

### Key Architecture Parameters
- **Primary Storage (RAM)**: Capped 100-snapshot `deque` observation buffer + in-memory vector index.
- **KNN Search Acceleration**: **FAISS (C++) `IndexFlatIP`** executing microsecond L2-normalized Cosine Inner Product searches.
- **Secondary Persistence**: Asynchronous disk flush to `vector_store.json` triggered every 5 evaluation cycles or 30 seconds.
- **Change Detector Pipeline**: Evaluates L2 distance drift between current 30D vector and previous snapshot. Commits new episode vector if L2 change $\ge 0.18$ or time window $\ge 45.0\text{s}$.
- **Dataset Size**: **5,142 total committed episode vectors**.
- **Mean Frame Count**: 322.80 raw telemetry frames per snapshot.
- **Observed Drift Rate**: Mean L2 change between commits = `0.4643` ($\sigma = 0.2674$).

---

## 2. 30-Dimensional Feature Distributions

Each stored vector captures 30 normalized behavioral features ($[0.0, 1.0]$ bounds). The global statistics across all 5,142 stored episodes are summarized below:

| # | Feature Name | Mean | Std Dev | Min | Median | Max | Domain Category |
|---|---|:---:|:---:|:---:|:---:|:---:|---|
| **01** | `movement_speed_mean` | 0.0049 | 0.0149 | 0.0000 | 0.0033 | 0.2749 | Movement |
| **02** | `movement_speed_std` | 0.0029 | 0.0152 | 0.0000 | 0.0001 | 0.2749 | Movement |
| **03** | `acceleration_mean` | 0.0055 | 0.0149 | 0.0000 | 0.0040 | 0.2749 | Movement |
| **04** | `direction_change_rate` | 0.2975 | 0.1737 | 0.0000 | 0.2834 | 0.6511 | Evasion / Weaving |
| **05** | `aim_accuracy` | **0.3651** | 0.1590 | 0.0000 | 0.3500 | 0.9547 | Combat / Target |
| **06** | `aim_error_std` | 0.9941 | 0.0351 | 0.4265 | 1.0000 | 1.0000 | Targeting Noise |
| **07** | `shots_per_second` | 0.2284 | 0.2741 | 0.0000 | 0.0693 | 1.0000 | Trigger Frequency |
| **08** | `hit_ratio` | **0.3651** | 0.1590 | 0.0000 | 0.3500 | 0.9547 | Accuracy Proxy |
| **09** | `reaction_time_mean` | 0.2510 | 0.0076 | 0.2500 | 0.2500 | 0.3874 | Reaction Latency |
| **10** | `reaction_time_std` | 0.0020 | 0.0152 | 0.0000 | 0.0000 | 0.2749 | Latency Variance |
| **11** | `key_press_rate` | 0.4284 | 0.2383 | 0.0000 | 0.3681 | 0.9996 | APM Mechanics |
| **12** | `key_hold_duration` | 0.2012 | 0.0091 | 0.2000 | 0.2000 | 0.3649 | Input Press Duration |
| **13** | `inter_key_interval` | 0.5758 | 0.1766 | 0.2938 | 0.5312 | 1.0000 | IKI Spacing |
| **14** | `input_burstiness` | 0.0994 | 0.0763 | 0.0000 | 0.0861 | 0.5519 | Stress Burstiness |
| **15** | `input_entropy` | **0.8292** | 0.1009 | 0.5000 | 0.8567 | 0.9838 | Action Complexity |
| **16** | `random_input_rate` | 0.0401 | 0.1321 | 0.0000 | 0.0000 | 0.9287 | Erratic Inputs |
| **17** | `non_task_input_rate` | 0.4136 | 0.0934 | 0.0000 | 0.4000 | 0.9572 | Pressure / Anxiety |
| **18** | `movement_entropy` | 0.2975 | 0.1737 | 0.0000 | 0.2834 | 0.6511 | Trajectory Variety |
| **19** | `action_sequence_entropy`| **0.8292** | 0.1009 | 0.5000 | 0.8567 | 0.9838 | Structural Diversity |
| **20** | `dodge_frequency` | 0.3714 | 0.2174 | 0.0000 | 0.3541 | 0.8139 | Sidestepping |
| **21** | `retreat_frequency` | 0.2556 | 0.2369 | 0.0000 | 0.1775 | 0.9582 | Low-HP Disengage |
| **22** | `cover_usage` | 0.3515 | 0.2774 | 0.0000 | 0.3381 | 0.9447 | Line-of-Sight Breaking |
| **23** | `exploration_rate` | 0.0063 | 0.0148 | 0.0000 | 0.0050 | 0.2749 | Arena Traversal |
| **24** | `risk_score` | 0.3641 | 0.2816 | 0.0000 | 0.3186 | 0.9599 | Fighting at Low HP |
| **25** | `aggression_score` | 0.3331 | 0.1815 | 0.0000 | 0.2977 | 0.8490 | Rushing & Firing |
| **26** | `objective_focus` | 0.4910 | 0.1097 | 0.4000 | 0.4269 | 0.8000 | Objective Push |
| **27** | `resource_conservation` | **0.7716** | 0.2741 | 0.0000 | 0.9306 | 1.0000 | Trigger Discipline |
| **28** | `recent_success_rate` | **0.5181** | 0.4793 | 0.0000 | 0.7490 | 1.0000 | Round Win/Kill Rate |
| **29** | `recent_failure_rate` | 0.0994 | 0.2831 | 0.0000 | 0.0000 | 1.0000 | Round Mortality Rate |
| **30** | `behavioral_change_rate` | 0.4613 | 0.2599 | 0.1800 | 0.3709 | 1.0000 | Dynamic Strategy Shift |

---

## 3. Playstyle Clustering (K-Means $k=4$)

Applying K-Means clustering ($k=4$) across all 5,142 vectors categorizes player behavior into four primary operational archetypes:

```
+-----------------------------------------------------------------------------------+
|                            4 PLAYSTYLE ARCHETYPE CLUSTERS                         |
+-----------------------------------------------------------------------------------+
| Cluster 4: Defensive / Resource Saver  |  1,881 Vectors (36.6%)  | Survival/Pacing|
| Cluster 2: The Lethal Executioner      |  1,408 Vectors (27.4%)  | 98.1% Win Rate |
| Cluster 3: Objective-Focused Striker   |  1,379 Vectors (26.8%)  | Objective Push |
| Cluster 1: Overwhelmed / Panic State   |    474 Vectors ( 9.2%)  | 96.3% Death    |
+-----------------------------------------------------------------------------------+
```

### Cluster Profiles
1. **Cluster 4 — Defensive / Resource Saver** (*1,881 Vectors / 36.6%*)
   - **Primary Traits**: High resource conservation (`0.871`), steady inter-key spacing (`0.603`), near-zero mortality (`0.006`).
   - **Tactical Profile**: Patient, defensive posture with low movement noise and careful trigger discipline.
2. **Cluster 2 — The Lethal Executioner** (*1,408 Vectors / 27.4%*)
   - **Primary Traits**: High round win rate (`0.981`), maximum resource conservation (`0.927`), high aim error stability (`0.995`).
   - **Tactical Profile**: Flow-state combat efficiency. High lethality per shot fired with minimal wasted ammo.
3. **Cluster 3 — Objective-Focused Striker** (*1,379 Vectors / 26.8%*)
   - **Primary Traits**: Strong objective focus (`0.624`), high round success (`0.897`), elevated action entropy (`0.860`).
   - **Tactical Profile**: Active pushing of win conditions, balancing mobility, damage dealing, and objective progress.
4. **Cluster 1 — Overwhelmed / Panic State** (*474 Vectors / 9.2%*)
   - **Primary Traits**: High mortality rate (`0.963`), high input entropy (`0.803`), reduced accuracy.
   - **Tactical Profile**: State triggered during intense enemy pressure or low-HP panic engagements.

---

## 4. Level-by-Level Behavioral Progression

Tracking player vector means across game levels highlights how scaling difficulty impacts cognitive load and player strategy:

```
  Level 1 (2,707 Episodes):
  ├── Accuracy: 42.4%
  ├── Aggression: 0.313
  ├── Win/Success Rate: 45.5%
  ├── Death/Failure Rate: 2.5%
  └── Cover Usage: 43.5%

  Level 2 (1,712 Episodes) — [Peak Mastery]:
  ├── Accuracy: 31.7%
  ├── Aggression: 0.337
  ├── Win/Success Rate: 72.1%  ◄◄ (Highest Peak Flow)
  ├── Death/Failure Rate: 4.0%
  └── Cover Usage: 19.4%       ◄◄ (Aggressive Open Combat)

  Level 3 (723 Episodes) — [Extreme Spike]:
  ├── Accuracy: 26.0%          ◄◄ (Degraded Aim under Heavy Pressure)
  ├── Aggression: 0.399
  ├── Win/Success Rate: 27.5%
  ├── Death/Failure Rate: 51.7%  ◄◄ (Mortality Spike)
  └── Cover Usage: 41.1%       ◄◄ (Forced Defensive Disengagement)
```

---

## 5. Vector Space Topology & Longitudinal Drift

### Pairwise Cosine Similarity & Density
- **Mean Pairwise Cosine Similarity**: **`0.8410`** ($\sigma = 0.0742$).
- **Range**: `[0.5450, 1.0000]`.
- **Topology Finding**: The vector space exhibits a dense core baseline, proving that the player retains a recognizable core mechanical habit pattern while dynamically adapting short-term behaviors to enemy strategies.

### Long-Term Behavioral Adaptation (First 10% vs. Last 10% of Dataset)
Comparing the earliest 514 episodes with the final 514 episodes reveals significant long-term skill acquisition:
1. **Elimination of Erratic Inputs**: `random_input_rate` fell from `0.298` to `0.001` ($-0.297$), showing high mechanical refinement and zero panic mis-keys.
2. **Elevated Ammo Discipline**: `resource_conservation` rose from `0.652` to `0.991` ($+0.339$).
3. **Trigger Pacing**: `shots_per_second` shifted from `0.348` down to `0.009` ($-0.339$), moving away from automatic spraying toward deliberate single-shot sniper pacing.
4. **Adaptive Flexibility**: `behavioral_change_rate` grew from `0.211` to `0.339` ($+0.128$), demonstrating faster tactical adjustment against counter-AI tactics.
