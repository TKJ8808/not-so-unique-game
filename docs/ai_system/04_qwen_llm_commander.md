# 04 — Qwen LLM Commander — Prompt, Inference & Response

> **Status (2026-10-23):** describes the original game's `llm_commander/` (Qwen 3B, free text). The brain server uses `brain/llm/`: Qwen2.5-1.5B Q4 on the GPU (`flash_attn=True`), a per-request roster grammar (60/60 valid orders, `docs/report/llm_bench.md`) and a latest-only scheduler with stale drop (`docs/report/server_load_test.md`).

## Overview

The **Qwen LLM Commander** serves as the high-level strategic mind of Neural Warfare's bot swarm. Operating as a background strategic director, it periodically analyzes the full game state — bot health, ammunition, player positions, resource caches, tactical rules, and the player's 30D behavioral embedding — to generate structured squad orders every 5 seconds.

Local inference is powered by [`QwenEngine`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L13-L126), a C++ accelerated Python wrapper around **`llama.cpp`** running the quantized **Qwen 2.5 3B Instruct** large language model. Because LLM generation takes 300–800 ms per cycle, inference executes asynchronously on a dedicated worker thread, allowing the main Pygame rendering and simulation loop to maintain a stable 60 FPS without frame drops.

However, the current implementation suffers from critical prompt engineering defects, schema omissions, and token starvation that prevent any LLM orders from reaching the bots. This document provides an exhaustive breakdown of the LLM pipeline, actual execution traces, root-cause failure analyses, and complete production fixes.

---

## Source Files & Architecture

| Component | File Path | Key Classes / Functions | Primary Responsibility |
|---|---|---|---|
| **LLM Inference Engine** | [`llm_commander/qwen_engine.py`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L1-L126) | [`QwenEngine`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L13) | Model loading, ChatML formatting, GPU offload, background thread queue |
| **Game Loop Dispatcher** | [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L378-L424) | `NeuralWarfare._run_game_step()` | 5-second dispatch cycle, RAG & state aggregation, order application |
| **Battlefield Reporter** | [`llm_commander/battlefield_report.py`](file:///c:/Users/jaint/Desktop/game/llm_commander/battlefield_report.py#L3-L63) | [`BattlefieldReporter`](file:///c:/Users/jaint/Desktop/game/llm_commander/battlefield_report.py#L3) | Aggregates game entities into JSON-serializable telemetry |
| **Context Builder** | [`rag_system/context_builder.py`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L4-L77) | [`ContextBuilder`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L4) | Context assembly, token budgeting, prompt string formatting |
| **Order Parser** | [`llm_commander/order_parser.py`](file:///c:/Users/jaint/Desktop/game/llm_commander/order_parser.py#L11-L97) | [`OrderParser`](file:///c:/Users/jaint/Desktop/game/llm_commander/order_parser.py#L11), [`CommanderOrders`](file:///c:/Users/jaint/Desktop/game/llm_commander/order_parser.py#L6-L9) | Regex JSON extraction, keyword heuristic fallback, broadcast slicing |
| **Decision Trace** | [`commander_trace.py`](file:///c:/Users/jaint/Desktop/game/commander_trace.py#L9-L59) | [`CommanderTrace`](file:///c:/Users/jaint/Desktop/game/commander_trace.py#L9) | Append-only JSONL logger (`logs/commander_trace.jsonl`) & Markdown reporter |

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                               MAIN GAME LOOP (main.py)                                 │
│                                   60 FPS / 16.6ms                                      │
├────────────────────────────────────────────────────────────────────────────────────────┤
│                                                                                        │
│  [Every 5.0 Seconds]                                                                   │
│  1. BattlefieldReporter.generate_report()  ──┐                                         │
│  2. player_model.get_vector() (30D floats) ──┼──► ContextBuilder.build_prompt()        │
│  3. rag_retriever.retrieve()               ──┘         │                               │
│                                                        ▼                               │
│                                           qwen_engine.submit_request()                 │
│                                                        │                               │
├────────────────────────────────────────────────────────┼───────────────────────────────┤
│                                                        │ Request tuple                 │
│                                                        ▼                               │
│                                              ┌───────────────────┐                     │
│                                              │  _request_queue   │                     │
│                                              └─────────┬─────────┘                     │
│                                                        │                               │
│  BACKGROUND THREAD (Worker Loop)                       ▼                               │
│  llama.cpp C++ Backend:                      ┌───────────────────┐                     │
│  - qwen2.5-3b-instruct-q4_k_m.gguf           │  qwen_engine      │                     │
│  - n_gpu_layers = -1 (All 36 layers on VRAM) │  .generate()      │                     │
│  - ChatML Prompt Formatter                   └─────────┬─────────┘                     │
│  - max_tokens = 128, temp = 0.3                        │                               │
│                                                        ▼                               │
│                                              _latest_response (with lock)              │
│                                                        │                               │
├────────────────────────────────────────────────────────┼───────────────────────────────┤
│                                                        ▼                               │
│  [Every Frame Poll]                                                                    │
│  resp = qwen_engine.get_latest_response() ◄────────────┘                               │
│  if resp:                                                                              │
│    orders = order_parser.parse(resp)                                                   │
│    for order in orders.bot_orders:                                                     │
│      bot.llm_order = order["action"]  ◄─── CRITICAL BUG: Fails when bot_id is None    │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 1. Model Loading & Initialization

[`QwenEngine`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L13-L52) encapsulates model loading and parameters.

```python
# llm_commander/qwen_engine.py (Lines 18-35)
def __init__(self, model_path: str = "models/qwen2.5-3b-instruct-q4_k_m.gguf", 
             n_ctx: int = 4096, n_threads: int = 6, n_gpu_layers: int = -1) -> None:
    self.use_fallback = not LLAMA_AVAILABLE
    self.llm = None
    
    if not self.use_fallback:
        try:
            if not os.path.isabs(model_path):
                model_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), model_path)
            
            if os.path.exists(model_path):
                self.llm = Llama(
                    model_path=model_path,
                    n_ctx=n_ctx,
                    n_threads=n_threads,
                    n_gpu_layers=n_gpu_layers,
                    verbose=False
                )
```

### Technical Specifications

| Parameter | Configured Value | Description & Rationale |
|---|---|---|
| **Model Weights** | `qwen2.5-3b-instruct-q4_k_m.gguf` | Qwen 2.5 series instruction-tuned 3.09 billion parameter model. Optimized for code, reasoning, and JSON generation. |
| **Quantization** | `Q4_K_M` (4-bit k-quant medium) | 4-bit quantization with medium tensor precision. Weights require **~1.93 GB** VRAM, retaining ~99.2% of FP16 perplexity. |
| **Context Window (`n_ctx`)** | `4096` tokens | Maximum sequence length for KV-cache allocation (~256 MB VRAM footprint). |
| **CPU Threads (`n_threads`)** | `6` threads | Hardware concurrency fallback for host-to-device memory transfers or CPU scheduling. |
| **GPU Offload (`n_gpu_layers`)** | `-1` | Instructs `llama.cpp` to offload **all 36 transformer layers** directly into GPU VRAM via CUDA or Metal. |
| **Total Memory Overhead** | **~2.4 GB VRAM** | 1.93 GB weights + 256 MB KV cache + CUDA runtime scratch buffers. Runs comfortably on modern gaming GPUs alongside Vulkan/DirectX. |

---

## 2. The ChatML Prompt Format

Qwen 2.5 models were trained using Alibaba Cloud's **ChatML** markup dialect. This format uses structural boundary tags to clearly demarcate the system persona, the user input, and the assistant generation target.

In [`qwen_engine.py` (Line 60)](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L60), the prompt is explicitly assembled:

```python
prompt = f"<|im_start|>system\n{system_prompt}<|im_end|>\n<|im_start|>user\n{user_message}<|im_end|>\n<|im_start|>assistant\n"
```

### Token Structure Breakdown

```
<|im_start|>system\n
{system_prompt}<|im_end|>\n
<|im_start|>user\n
{user_message}<|im_end|>\n
<|im_start|>assistant\n
[Model generates completion here until generating <|im_end|> or hitting max_tokens]
```

- `<|im_start|>`: Special token denoting the beginning of a conversation turn.
- `system`, `user`, `assistant`: Role identifiers.
- `<|im_end|>`: Special token marking the termination of a turn. It is passed into [`self.llm(..., stop=["<|im_end|>"])`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L68) to halt token generation immediately when the model finishes its message.

---

## 3. The System Prompt Problem: 5-Word Failure

In [`main.py` (Line 410)](file:///c:/Users/jaint/Desktop/game/main.py#L410), the request is submitted with this exact system prompt:

```python
self.llm_engine.submit_request(system_prompt="You are the AI Commander.", user_message=prompt)
```

### Why a 5-Word System Prompt Causes Pipeline Failure

The system prompt is the sole mechanism for establishing output syntax, behavioral boundaries, and operational constraints for an instruction-tuned model. Providing only `"You are the AI Commander."` produces four devastating side-effects:

1. **No Output Format Constraint:** The model is not instructed to produce JSON, YAML, or any parseable grammar.
2. **Roleplay Persona Trigger:** Instruction-tuned LLMs trained on conversational data interpret "You are the AI Commander" as an invitation to write narrative roleplay — issuing melodramatic speeches, tactical commentary, and military status updates.
3. **Absence of Output Schema:** The model has no knowledge that keys like `"bot_orders"`, `"bot_id"`, `"action"`, or `"commander_broadcast"` even exist.
4. **No Prohibition on Conversational Preamble:** Without an explicit negative constraint (`"Output JSON only. Do not include markdown commentary or preamble."`), conversational models default to conversational courtesy (`"Based on the battlefield report..."`).

---

## 4. Anatomy of the Full Prompt

The user message is constructed in [`ContextBuilder.build_prompt()`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L13-L38) and combines four separate data streams:

```
COMMANDER BRIEFING
==================
BATTLEFIELD REPORT:
{ ... 150+ lines of raw JSON ... }

UNIT STATUS:
[ ... 4 bot health/ammo dictionaries ... ]

TACTICAL DOCTRINE (RAG Context):
- [T003] RETREAT - Bot is heavily damaged. Fall back to cover and wait for reinforcement. (Formation: DEFENSIVE)

HISTORICAL OUTCOMES:
No historical matches found.

MISSION: Based on the current state and tactical doctrine, issue orders to your units.
```

### Real Prompt Capture from Trace Logs

Below is the verbatim prompt captured by [`CommanderTrace`](file:///c:/Users/jaint/Desktop/game/commander_trace.py#L30) in [`logs/commander_trace.jsonl`](file:///c:/Users/jaint/Desktop/game/logs/commander_trace.jsonl#L3):

```text
COMMANDER BRIEFING
==================
BATTLEFIELD REPORT:
{
  "phase": "ARMED_COMBAT",
  "time_remaining": 54.98699999999974,
  "score": {
    "player": 0,
    "ai": 0
  },
  "bots": [
    {
      "id": 0,
      "hp": 80,
      "ammo": 20,
      "position": [749.2158452752456, 0.0, 526.5205925525668],
      "state": "EXPLORE",
      "alive": true
    },
    {
      "id": 1,
      "hp": 80,
      "ammo": 20,
      "position": [317.75798159078977, 0.0, 51.01429250116652],
      "state": "EXPLORE",
      "alive": true
    },
    {
      "id": 2,
      "hp": 80,
      "ammo": 20,
      "position": [323.9829125941747, 0.0, 96.95904175496287],
      "state": "EXPLORE",
      "alive": true
    },
    {
      "id": 3,
      "hp": 80,
      "ammo": 20,
      "position": [671.2447388283007, 0.0, 136.4822670806987],
      "state": "EXPLORE",
      "alive": true
    }
  ],
  "players": [
    {
      "id": 0,
      "last_pos": [149.33271313459187, 0.0, 479.96660390894357],
      "health": 100,
      "ammo": 60,
      "threat": "unknown"
    }
  ],
  "resources": [
    {"id": 0, "type": "ammo_cache", "position": [674.47, 0.0, 197.08], "contested": false},
    {"id": 1, "type": "ammo_cache", "position": [605.90, 0.0, 89.42], "contested": false},
    {"id": 6, "type": "health_pack", "position": [763.00, 0.0, 155.47], "contested": false}
    ... [11 more resource nodes] ...
  ],
  "human_behavior_vector": [
    0.0012, 0.0094, 0.017, 0.0123, 0.5, 0.4904, 0.0004, 0.5, 0.2502, 0.0004,
    0.0504, 0.2002, 0.6648, 0.0004, 0.5, 0.0004, 0.3994, 0.0123, 0.5, 0.0132,
    0.0004, 0.1556, 0.0017, 0.0004, 0.0514, 0.4001, 0.9996, 0.0004, 0.0004, 0.1003
  ]
}

UNIT STATUS:
[
  {"id": 0, "hp": 80, "ammo": 20, "state": "EXPLORE"},
  {"id": 1, "hp": 80, "ammo": 20, "state": "EXPLORE"},
  {"id": 2, "hp": 80, "ammo": 20, "state": "EXPLORE"},
  {"id": 3, "hp": 80, "ammo": 20, "state": "EXPLORE"}
]

TACTICAL DOCTRINE (RAG Context):
- [T003] RETREAT - Bot is heavily damaged. Fall back to cover and wait for reinforcement. (Formation: DEFENSIVE)

HISTORICAL OUTCOMES:
No historical matches found.

MISSION: Based on the current state and tactical doctrine, issue orders to your units.
```

### Prompt Deficiencies

1. **Unformatted Coordinates:** Positions like `749.2158452752456` waste 8–10 tokens per coordinate where integer or single decimal (`749.2`) would suffice.
2. **Redundancy:** `UNIT STATUS` repeats the exact same `id`, `hp`, `ammo`, and `state` already contained within `BATTLEFIELD REPORT["bots"]`.
3. **No Schema Example:** Line 36 ends with `MISSION: Based on the current state and tactical doctrine, issue orders to your units.` It gives the model no target schema or format to emulate.

---

## 5. Why Qwen Writes Essays Instead of JSON

The model receives a command briefing document and is told to "issue orders." In English military writing, a commander issues orders by summarizing the situation and outlining objectives in prose.

Because no JSON syntax is requested or exemplified, Qwen acts as an articulate commander dictating an assessment.

### Actual Output 1 (Trace Entry #2062)

```text
Based on the current battlefield report, the situation is as follows:

- **Time Remaining:** 54.99 minutes
- **Score:** 0-0
- **Bots:** 4 units, all in the EXPLORE state, with 80 health and 20 ammo each
- **Players:** 1 unit, with 100 health, 60 ammo, and unknown threat level
- **Resources:** 13 ammo caches and 4 health packs are available
- **Enemy Behavior Vector:** Indicates a mix of exploration and movement, suggesting the enemy is actively searching the area
```

**What happened:**
- The model spent **100% of its generation budget** restating the briefing data provided to it in the prompt.
- It generated **zero unit orders**.
- `OrderParser.extract_json()` failed (no JSON object present).
- `OrderParser.keyword_fallback()` searched for `ATTACK`, `CHARGE`, `FLANK`, `RETREAT`, `FALL BACK` — none of which exist in the text.
- Fallback defaulted to `{"action": "defend", "target": None}` with **no `bot_id`**.
- Result: **Zero bots received orders.**

---

## 6. Token Starvation: Why `max_tokens=128` Is Fatal

In [`qwen_engine.py` (Line 53)](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L53), generation is capped at:

```python
def generate(self, system_prompt: str, user_message: str, max_tokens: int = 128, temperature: float = 0.3) -> str:
```

At `max_tokens=128`, the model can produce approximately 85–100 words before `llama.cpp` abruptly halts generation.

### Actual Output 2 (Trace Entry #2482)

```text
Based on the current battlefield report, our units are in the ARMED_COMBAT phase with 49.98 minutes remaining. The score is tied at 0-0, and all bots are in the EXPLORE state, indicating they are still searching for objectives or resources. Our primary focus should be on securing resources and ensuring the health and ammo levels of our bots. Given the defensive doctrine for bot 0 (ID 0), I will issue the following orders:

1. **Bot 0 (ID 0):**  
   - **Move to the nearest health pack and secure it.**  
   - **
```

### Breakdown of the Failure Cascade

```
0 Tokens                                                                     128 Tokens
├───────────────────────────────────────┬────────────────────────────────────────┤
│           Narrative Preamble          │ Partial First Order                    │
│ "Based on current report... tied 0-0  │ "1. Bot 0: Move to nearest health pack │
│  all bots in EXPLORE state...         │  - **"                                 │
│  defensive doctrine for bot 0..."     │                                        │
└───────────────────────────────────────┴────────────────────────────────────────┘
                                                                                 ▲
                                                                  TOKEN HARD CUTOFF REACHED
```

1. **Tokens 1–95:** Wasted on narrative preamble describing the game clock, score, and bot state.
2. **Tokens 96–127:** Begins ordering Bot 0 in markdown bullet format.
3. **Token 128:** Hard cutoff hits at `"- **"`. Generation ceases mid-word.
4. **Order Parser Result:**
   - Markdown JSON extractor (`re.search(r'```json\s*(.*?)\s*```')`) fails.
   - Braced JSON extractor (`json_str[start_idx:end_idx+1]`) fails.
   - Keyword fallback activates.
   - Because neither `ATTACK`, `FLANK`, nor `RETREAT` appears in the preamble, it generates the fallback order:
     ```python
     bot_order = {"action": "defend", "target": None}  # MISSING 'bot_id' KEY
     ```

### The Silent Drop Bug in `main.py`

Once `keyword_fallback()` produces this default order, [`main.py` (lines 417-421)](file:///c:/Users/jaint/Desktop/game/main.py#L417-L421) attempts to dispatch it:

```python
if hasattr(orders, "bot_orders"):
    for bot_order in orders.bot_orders:
        for bot in self.bots:
            if bot.id == bot_order.get("bot_id"):  # bot.id is 0, 1, 2, 3
                bot.llm_order = bot_order.get("action")
```

Because `bot_order` contains no `"bot_id"` key, `bot_order.get("bot_id")` evaluates to `None`. 

```python
0 == None  # False
1 == None  # False
2 == None  # False
3 == None  # False
```

The condition is **never true**. The fallback order is silently dropped on every frame. `bot.llm_order` remains `None` for every bot across the entire match.

---

## 7. The Raw Human Behavior Vector Problem

In [`main.py` (line 401)](file:///c:/Users/jaint/Desktop/game/main.py#L401), the 30D embedding from [`PlayerModel`](file:///c:/Users/jaint/Desktop/game/player_model.py) is dumped straight into the battlefield report dictionary:

```python
report["human_behavior_vector"] = player_vec
```

When serialized by `json.dumps(battlefield_report, indent=2)`, it expands into a 32-line JSON array of raw floats:

```json
  "human_behavior_vector": [
    0.0399,
    0.0001,
    0.048,
    0.9991,
    0.5,
    0.125,
    0.0,
    0.5,
    0.25,
    0.0,
    0.0896,
    0.2,
    0.9997,
    0.0,
    0.9593,
    0.0,
    0.4,
    0.9991,
    0.9593,
    0.9991,
    0.0,
    0.434,
    0.0599,
    0.0,
    0.1227,
    0.4,
    1.0,
    0.0,
    0.0,
    0.1
  ]
```

### Why Raw Floats Fail with a 3B LLM

1. **Loss of Semantic Association:** The model sees an anonymous array of 30 floating-point values without feature names. Index `3` is `direction_change_rate` and Index `13` is `input_burstiness`, but the LLM receives no mapping or keys.
2. **Hallucination of Meaning:** Because the model doesn't know what the floats represent, it guesses based on surrounding context. In Trace Response 1, Qwen hallucinates:
   > *"Enemy Behavior Vector: Indicates a mix of exploration and movement, suggesting the enemy is actively searching the area"*
3. **Token Budget Waste:** Indented JSON formatting of 30 individual floats consumes ~150 prompt tokens solely on formatting whitespace, commas, brackets, and digits.

---

## 8. Background Thread Architecture

Because LLM generation takes hundreds of milliseconds, calling `qwen_engine.generate()` directly in the game loop would freeze gameplay. [`QwenEngine`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L45-L126) implements a worker thread pattern:

```
Main Game Loop (main.py)                      LLM Worker Thread (qwen_engine.py)
      │                                                     │
      │  [Every 5s at line 410]                             │
      ├────────────────────── submit_request() ────────────►│
      │                       .put((sys, user, 128, 0.3))   │
      │                                                     │
      │  [Next frame: loop continues 60 FPS]                │  _worker_loop():
      │                                                     ├─ queue.get(timeout=0.1)
      │                                                     ├─ llama.cpp inference...
      │                                                     │  (takes ~450ms on GPU)
      │                                                     │
      │  [Frame ~28: response ready]                        ├─ with _lock:
      │  get_latest_response() ◄────────────────────────────┤    _latest_response = text
      │  (acquires _lock, grabs text, resets to None)       │
      ▼                                                     ▼
```

### Concurrency Mechanics

1. **Submission (`submit_request`)**: Main thread enqueues `(system_prompt, user_message, max_tokens, temperature)` into [`self._request_queue`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L46).
2. **Processing (`_worker_loop`)**: The daemon thread blocks on `_request_queue.get(timeout=0.1)`. Once retrieved, it calls `self.generate()`.
3. **Lock Synchronization**: Upon completion, the worker acquires [`self._lock`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L51) and stores the result in `self._latest_response`.
4. **Polling (`get_latest_response`)**: The main thread calls `get_latest_response()` non-blockingly every frame. If a response exists, it is captured and cleared:
   ```python
   # llm_commander/qwen_engine.py (Lines 117-125)
   def get_latest_response(self) -> Optional[str]:
       with self._lock:
           resp = self._latest_response
           self._latest_response = None
           return resp
   ```

---

## 9. Identified Flaws Summary

The table below lists all bugs and architectural flaws identified in the Qwen LLM Commander pipeline:

| # | Subsystem | File & Lines | Flaw | Impact |
|---|---|---|---|---|
| **1** | System Prompt | [`main.py:410`](file:///c:/Users/jaint/Desktop/game/main.py#L410) | Hardcoded 5-word prompt: `"You are the AI Commander."` | Model defaults to conversational prose/roleplay instead of JSON. |
| **2** | Generation Limits | [`qwen_engine.py:53`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L53) | `max_tokens` set to `128` | Model exhausts token budget on situation summary; cut off before outputting orders. |
| **3** | Order Parser Fallback | [`order_parser.py:66-75`](file:///c:/Users/jaint/Desktop/game/llm_commander/order_parser.py#L66-L75) | `keyword_fallback()` creates order dictionary without `"bot_id"` key | In `main.py`, `bot.id == bot_order.get("bot_id")` evaluates `bot.id == None` (always False). |
| **4** | Behavior Vector Ingestion | [`main.py:401`](file:///c:/Users/jaint/Desktop/game/main.py#L401) | Injects 30 anonymous floats into battlefield JSON | 3B LLM cannot interpret meaning of raw indices; hallucinates fake interpretations. |
| **5** | Prompt Redundancy | [`context_builder.py:27-28`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L27-L28) | Injects `UNIT STATUS` which duplicates data in `BATTLEFIELD REPORT` | Consumes ~120 redundant tokens without providing new tactical information. |
| **6** | Unbounded Precision | [`battlefield_report.py:27-45`](file:///c:/Users/jaint/Desktop/game/llm_commander/battlefield_report.py#L27-L45) | Position floats dumped with 15 decimal places (`749.2158452752456`) | Inflates prompt token count by 30–40% on useless coordinate precision. |
| **7** | Unused Queue | [`qwen_engine.py:47`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L47) | `self._response_queue = queue.Queue()` instantiated but never used | Dead code; thread communication relies on `_latest_response` and `_lock`. |
| **8** | Queue Stacking | [`qwen_engine.py:111-115`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L111-L115) | `_request_queue` is unbounded | If GPU inference lags behind 5s timer, outdated generation requests queue up. |

---

## 10. Complete Proposed Fix

To make the Qwen LLM Commander fully functional, four coordinated enhancements are required:

### Fix 1: High-Precision System Prompt with JSON Schema

Replace the 5-word system prompt in [`main.py:410`](file:///c:/Users/jaint/Desktop/game/main.py#L410) with a strict operational directive:

```python
SYSTEM_PROMPT = """You are the tactical AI Commander for a 4-bot squad in Neural Warfare.
Your sole mission is to issue actionable squad orders in strict JSON format.

RULES:
1. Output ONLY a valid JSON object. No intro, no conversational remarks, no markdown formatting.
2. The JSON object must match this schema:
{
  "bot_orders": [
    {"bot_id": 0, "action": "ATTACK|DEFEND|FLANK|HIDE|RELOAD|HEAL|FLEE", "target": "PLAYER|RESOURCE_ID|null"},
    {"bot_id": 1, "action": "ATTACK|DEFEND|FLANK|HIDE|RELOAD|HEAL|FLEE", "target": "PLAYER|RESOURCE_ID|null"},
    {"bot_id": 2, "action": "ATTACK|DEFEND|FLANK|HIDE|RELOAD|HEAL|FLEE", "target": "PLAYER|RESOURCE_ID|null"},
    {"bot_id": 3, "action": "ATTACK|DEFEND|FLANK|HIDE|RELOAD|HEAL|FLEE", "target": "PLAYER|RESOURCE_ID|null"}
  ],
  "commander_broadcast": "Brief tactical radio message (under 8 words)"
}
3. Issue an order for every active bot ID (0, 1, 2, 3).
4. Select actions strictly based on current bot HP, ammo, and tactical doctrine."""
```

### Fix 2: Behavioral Vector Semantic Interpreter

In [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L400-L401), instead of passing the raw 30D float vector, pass an interpreted semantic profile generated from `player_model.get_embedding()`:

```python
def interpret_behavior_for_llm(embedding: Dict[str, float]) -> Dict[str, Any]:
    agg = embedding.get("aggression_score", 0.5)
    dodge = embedding.get("dodge_frequency", 0.5)
    speed = embedding.get("movement_speed_mean", 0.5)
    acc = embedding.get("aim_accuracy", 0.5)
    risk = embedding.get("risk_score", 0.5)
    
    # Classify player archetype
    if agg > 0.65 and speed > 0.5:
        archetype = "AGGRESSIVE_RUSHER"
    elif agg < 0.35 and dodge < 0.35:
        archetype = "PASSIVE_CAMPER"
    elif dodge > 0.65:
        archetype = "EVASIVE_SKIRMISHER"
    elif acc > 0.65:
        archetype = "PRECISION_MARKSMAN"
    else:
        archetype = "BALANCED_TACTICIAN"
        
    return {
        "player_archetype": archetype,
        "aggression": "HIGH" if agg > 0.6 else "LOW" if agg < 0.35 else "MODERATE",
        "movement_profile": "HIGH_EVASION" if dodge > 0.6 else "ERRATIC" if speed > 0.6 else "STEADY",
        "marksmanship_threat": "LETHAL" if acc > 0.65 else "MODERATE" if acc > 0.35 else "LOW",
        "risk_tolerance": "RECKLESS" if risk > 0.6 else "CAUTIOUS"
    }
```

In `main.py`:
```python
# Replace line 401:
# report["human_behavior_vector"] = player_vec
report["human_behavior_summary"] = interpret_behavior_for_llm(self.player_model.get_embedding())
```

### Fix 3: Increase `max_tokens` to 512 & Truncate Coordinate Floats

1. In [`qwen_engine.py`](file:///c:/Users/jaint/Desktop/game/llm_commander/qwen_engine.py#L53) and [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L410), increase `max_tokens` from `128` to **`512`**:
   ```python
   self.llm_engine.submit_request(system_prompt=SYSTEM_PROMPT, user_message=prompt, max_tokens=512)
   ```
2. In [`battlefield_report.py`](file:///c:/Users/jaint/Desktop/game/llm_commander/battlefield_report.py#L27-L45), round positions to 1 decimal place:
   ```python
   # battlefield_report.py
   position = [round(v, 1) for v in position] if position else [0.0, 0.0, 0.0]
   ```
   This immediately saves **~400 tokens per prompt** and provides the model sufficient room to output valid JSON.

### Fix 4: Correct `keyword_fallback()` in `order_parser.py`

In [`order_parser.py:66-75`](file:///c:/Users/jaint/Desktop/game/llm_commander/order_parser.py#L66-L75), ensure fallback orders assign `bot_id` for all bots in the swarm:

```python
def keyword_fallback(self, text: str) -> CommanderOrders:
    orders = CommanderOrders()
    upper_text = text.upper()
    
    action = "defend"
    if "ATTACK" in upper_text or "CHARGE" in upper_text:
        action = "attack"
    elif "FLANK" in upper_text:
        action = "flank"
    elif "RETREAT" in upper_text or "FALL BACK" in upper_text:
        action = "retreat"
        
    # FIX: Issue order to ALL 4 bots so main.py loop matches bot.id
    for bot_id in range(4):
        orders.bot_orders.append({
            "bot_id": bot_id,
            "action": action,
            "target": None
        })
        
    orders.commander_broadcast = self.extract_broadcast(text)
    return orders
```

---

*Next: [05_predefined_ai.md](05_predefined_ai.md)*
