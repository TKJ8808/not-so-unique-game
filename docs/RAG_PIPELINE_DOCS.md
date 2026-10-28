# Retrieval for the LLM Commander

**Corrected 2026-10-23.** The previous version of this page (kept in `docs/archive/RAG_PIPELINE_DOCS_2026-09.md`) described TF-IDF or BM25 keyword retrieval, a 30/50/20 context budget and a Bonferroni correction. None of these exist in the code. This page describes what the code does.

There are two implementations: the one the brain server uses now, and the original game's `rag_system/`.

## 1. Brain server (current)

Each LLM request (every 8 s per match, `brain/llm/scheduler.py`) gets a prompt built by `brain/llm/commander.py::build_prompt` from a `PromptContext`. Two parts of that prompt come from retrieval:

| Part | Source | How it is chosen |
|---|---|---|
| `DOCTRINE` (up to 3 rules) | `rag_system/tactical_playbook.json` | `matching_doctrine`: every playbook rule whose condition holds for the current game state, highest priority first. Conditions are evaluated by the safe AST evaluator `brain/rules.py` (no `eval`). |
| `SIMILAR PAST SITUATIONS` (up to 4) | Recent non-idle decision windows on this server (`server/session.py::History`, last 5,000) | Cosine similarity between the current 29-d context vector and stored ones (top 20), re-ranked by reciprocal rank fusion of the similarity rank and the reward rank, RRF score = Σ 1 / (60 + rank). Each item shows the plan that was played and the flow reward it earned. |

The rest of the prompt is the chosen plan, each bot's role and allowed actions, the template order for each bot, and the battlefield (player health and speed, bot positions). The answer is constrained by a per-request grammar (one order per living bot, allowed actions only), so retrieval can influence which valid orders are written but cannot produce invalid ones.

**What it does not do:** no keyword index, no text embeddings, no learned retriever. Retrieval quality has not been measured; the LLM benchmark (`docs/report/llm_bench.md`) measured order validity and latency only.

## 2. Original game (`rag_system/`)

| File | What it does |
|---|---|
| `tactical_db.py` | Loads the playbook; `query_by_phase` filters rules by phase; conditions now go through `brain/rules.py` (it used `eval()` before 2026-10-22, which allowed code execution from the playbook file) |
| `rag_retriever.py` | Fuses an optional vector search with the playbook matches by RRF (c = 60); records LLM-invented tactics in memory only |
| `context_builder.py` | Builds the prompt; the budget is a single cap of 1,500 tokens, estimated as 4 characters per token, with truncation at the end |

This path is used by the original game loop (`main.py`), not by the brain server.

## 3. Statistics used elsewhere

Multiple-comparison control in the experiment reports uses the Holm step-down correction (`tools/experiments/stats.py`), applied to the primary-metric comparisons of the confirmation stage. No Bonferroni or time-series correction is applied anywhere.
