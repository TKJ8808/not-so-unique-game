# Neural Warfare — AI System Documentation

> **Status (2026-10-23):** this folder documents the original game's AI (September 2026). Each page now starts with a status note. For the current system read `docs/SYSTEM_ARCHITECTURE.md`, `docs/protocol_v1.md` and `docs/simulator.md`.

> Complete technical reference for every AI subsystem, its current state, identified flaws, and proposed enhancements.

## Document Index

| # | Document | Description |
|---|---|---|
| 1 | [01_human_vector.md](01_human_vector.md) | 30D Human Behavior Vector — how it's computed, what each dimension means, which are broken |
| 2 | [02_vector_db_faiss.md](02_vector_db_faiss.md) | VectorDB & FAISS — tiered memory, cosine similarity, change detection, storage pipeline |
| 3 | [03_rag_system.md](03_rag_system.md) | RAG Retrieval — TacticalDB, playbook rules, condition evaluation, Reciprocal Rank Fusion |
| 4 | [04_qwen_llm_commander.md](04_qwen_llm_commander.md) | Qwen LLM Commander — prompt construction, system prompt, response parsing, token budget |
| 5 | [05_predefined_ai.md](05_predefined_ai.md) | Predefined AI — RL agent, IRL agent, bot visibility, bot types, safety overrides |
| 6 | [06_order_parser.md](06_order_parser.md) | Order Parser — JSON extraction, keyword fallback, broadcast extraction |
| 7 | [07_pipeline_flow.md](07_pipeline_flow.md) | End-to-end pipeline — how all systems connect, data flow, timing |
| 8 | [08_flaws_and_fixes.md](08_flaws_and_fixes.md) | Complete flaw audit — every bug, root cause, and proposed fix with priority |
| 9 | [09_tactical_playbook_reference.md](09_tactical_playbook_reference.md) | All 20 existing + 8 proposed behavior-reactive tactical rules |
| 10 | [10_formation_system.md](10_formation_system.md) | Proposed formation system — triangle, circle, pincer, L-shape execution logic |

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        GAME LOOP (main.py)                         │
│                         60 FPS / 16.6ms                            │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────────────┐  │
│  │  Telemetry    │───►│ PlayerModel  │───►│  VectorDB + FAISS    │  │
│  │  Engine       │    │  30D Vector  │    │  Behavioral Memory   │  │
│  └──────────────┘    └──────┬───────┘    └──────────┬───────────┘  │
│                             │                        │              │
│                     ┌───────▼────────────────────────▼──────────┐  │
│                     │         RAG RETRIEVER                      │  │
│                     │  TacticalDB + Vector Search + RRF Fusion   │  │
│                     └───────────────────┬───────────────────────┘  │
│                                         │                          │
│                     ┌───────────────────▼───────────────────────┐  │
│                     │        CONTEXT BUILDER                     │  │
│                     │  Battlefield Report + RAG + Bot Status     │  │
│                     └───────────────────┬───────────────────────┘  │
│                                         │                          │
│                     ┌───────────────────▼───────────────────────┐  │
│                     │     QWEN 2.5-3B LLM (GPU, background)     │  │
│                     │     System Prompt + User Prompt → JSON      │  │
│                     └───────────────────┬───────────────────────┘  │
│                                         │                          │
│                     ┌───────────────────▼───────────────────────┐  │
│                     │         ORDER PARSER                        │  │
│                     │  JSON extraction → bot.llm_order per bot    │  │
│                     └───────────────────┬───────────────────────┘  │
│                                         │                          │
│  ┌──────────────────────────────────────▼───────────────────────┐  │
│  │              PREDEFINED AI (per bot, every frame)             │  │
│  │  LLM order → safety_override → movement/combat execution     │  │
│  │  Fallback: RL Q-table → action selection → safety_override    │  │
│  └──────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │              COMMANDER TRACE (logs/reports/)                  │  │
│  │  Records: human_vector, rag_interpretation, qwen_prompt,      │  │
│  │           qwen_response, predefined_ai_decision               │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

## File Map

```
game/
├── main.py                          # Game loop, LLM order dispatch (lines 375-423)
├── bot.py                           # Bot movement, predefined_ai.decide() call
├── player_model.py                  # 30D vector computation
├── vector_db.py                     # VectorDB + AsyncVectorDB + FAISS wrapper
├── commander_trace.py               # JSONL + Markdown trace logger
│
├── bot_ai/
│   ├── predefined_ai.py             # Decision router (LLM → RL → safety)
│   ├── rl_agent.py                  # Q-learning agent (480 states, 8 actions)
│   ├── irl_agent.py                 # Inverse RL (7 features, reward shaping)
│   ├── bot_visibility.py            # FOV cone + raycast + hearing
│   ├── bot_types.py                 # SCOUT/TANK/SNIPER/MEDIC/FLANKER configs
│   ├── command_interpreter.py       # Keyword → action mapper
│   └── reward_weights.json          # IRL theta weights (persistent)
│
├── llm_commander/
│   ├── qwen_engine.py               # Llama.cpp wrapper, background thread
│   ├── battlefield_report.py        # Game state → JSON aggregator
│   └── order_parser.py              # LLM text → CommanderOrders
│
├── rag_system/
│   ├── rag_retriever.py             # Vector + DB fusion via RRF
│   ├── tactical_db.py               # Rule condition evaluator
│   ├── context_builder.py           # Prompt assembly + token budget
│   └── tactical_playbook.json       # 20 tactical rules (T001–T020)
│
├── vector_engine/
│   ├── quantized_index.py           # FAISS IndexIVFPQ wrapper
│   └── storage_manager.py           # Disk persistence
│
├── models/
│   └── qwen2.5-3b-instruct-q4_k_m.gguf  # Quantized LLM weights
│
└── logs/
    ├── commander_trace.jsonl         # Raw JSONL event log
    └── reports/
        └── commander_report_YYYYMMDD_HHMMSS.md  # Human-readable trace
```

---

*Generated: 2026-09-21 | Neural Warfare AI Documentation v1.0*
