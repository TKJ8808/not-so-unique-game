# Brain Server: LLM-in-the-Loop and Load Test

**Date:** 2026-10-23
**Server:** `server/app.py` (v2) on `127.0.0.1:8000`, LLM enabled through `data/server_config.json`
**Model:** Qwen2.5-1.5B-Instruct Q4_K_M, llama-cpp-python 0.2.77 (CUDA 12.1 build), `n_gpu_layers=-1`, `flash_attn=True`, temperature 0.2
**GPU:** NVIDIA GeForce RTX 4060 Laptop GPU, 8 GB
**Other load:** 16 simulator worker processes were running the experiment program on the CPU at the same time.

## Setup

- **Clients:** `python -m tools.mock_client --clients 6 --matches 1 --realtime 1.0 --seed 41 --agent FLANKER`. Six headless simulated matches each played in real time against the live server (role `sim`, protocol v1).
- **Server limits:** at most 4 matches may use the LLM at once (`llm_max_active = 4`). Each LLM-active match asks for new orders every 8 s of game time (`llm_cadence_s`). Requests older than 8 s are dropped (`llm_max_age_s`).
- **Before it:** one single real-time match (`--agent CAMPER --seed 31`) ran first, so the LLM counters below cover 7 matches.

## Results

| Measure | Value |
|---|---|
| Matches (6 parallel clients) | 6, wall time 180 s, 0 protocol errors |
| Plans sent / order messages / LLM broadcasts (6-client run) | 40 / 373 / 49 |
| LLM requests submitted | 93 |
| Completed | 76 |
| Valid (passed `validate_output`) | 76 of 76 (100%) |
| Repaired / invalid | 0 / 0 |
| Replaced by a newer request for the same match | 10 |
| Dropped as stale (older than 8 s or roster changed) | 12 |
| Matches refused LLM because of the cap (got template orders only) | 2 |
| Latency per request, p50 / p95 | 2.0 s / 4.1 s |
| Share of recent decision windows whose orders came from the LLM | 0.39 |
| Engine errors | 0 |

## What this shows

- **Constrained output works.** With the per-request grammar (fixed bot IDs and order, role-limited actions), every completed answer was valid. `docs/report/llm_bench.md` compares this with a generic grammar (55% valid) and free decoding (48% valid).
- **Template orders cover every gap.** When a request is replaced, stale or refused by the cap, bots keep their template orders, so play never waits for the model. About 39% of windows ended with LLM-written orders in this mixed load. The rest ran on templates.
- **One GPU worker is the bottleneck.** Each answer takes about 2–4 s. Four LLM matches at an 8 s cadence ask for about 1.5 answers per second-of-capacity, more than one worker can serve. The latest-only queue keeps this from growing into a backlog.

## How to reproduce

```powershell
# data/server_config.json: {"llm_enabled": true, "llm_max_active": 4, "llm_cadence_s": 8.0, "llm_max_age_s": 8.0}
.\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
.\.venv\Scripts\python.exe -m tools.mock_client --clients 6 --matches 1 --realtime 1.0 --seed 41 --agent FLANKER
.\.venv\Scripts\python.exe -m tools.admin_status llm
```
