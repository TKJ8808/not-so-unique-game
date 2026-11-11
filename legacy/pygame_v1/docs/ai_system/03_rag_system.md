# 03 — RAG System — Tactical Retrieval & Fusion

> **Status (2026-10-23):** describes the original game's `rag_system/`. What the brain server retrieves now (playbook rules through the safe evaluator, and similar past windows by cosine similarity + RRF) is in `docs/RAG_PIPELINE_DOCS.md`. The `eval()` call in `tactical_db.py` was replaced by `brain/rules.py`. There is no TF-IDF or BM25 retrieval.

## Overview

The **Retrieval-Augmented Generation (RAG) System** serves as the cognitive bridge between real-time battlefield telemetry, long-term behavioral memory, and the strategic reasoning of the Qwen LLM Commander. Operating on a 5-second tick interval alongside the LLM dispatcher in [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L378-L411), it provides relevant tactical doctrine and historical encounter data to contextualize the Commander's orders.

The subsystem is composed of three core modules:
1. [`TacticalDB`](file:///c:/Users/jaint/Desktop/game/rag_system/tactical_db.py#L4-L31) (`rag_system/tactical_db.py`): A symbolic rule database loaded from [`tactical_playbook.json`](file:///c:/Users/jaint/Desktop/game/rag_system/tactical_playbook.json) that matches high-level game states against tactical directives.
2. [`RAGRetriever`](file:///c:/Users/jaint/Desktop/game/rag_system/rag_retriever.py#L5-L57) (`rag_system/rag_retriever.py`): A hybrid retrieval engine combining vector similarity search (over the player's 30D behavioral embedding) and symbolic rule evaluation, merged via **Reciprocal Rank Fusion (RRF)**.
3. [`ContextBuilder`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L4-L38) (`rag_system/context_builder.py`): A prompt assembly pipeline that structures telemetry reports, bot health/ammo statuses, retrieved tactical doctrine, and historical vector outcomes into an LLM-ready prompt adhering to a token budget.

```
                                      TACTICAL RAG PIPELINE
                                      
  ┌─────────────────────────┐          ┌──────────────────────────┐
  │  main.py Game Step      │          │ vector_store.json        │
  │  (Every 5.0 Seconds)    │          │ (30D Behavioral Vectors) │
  └────────────┬────────────┘          └────────────┬─────────────┘
               │                                    │
               ├─────────────────────────┐          │
               │ game_state dict         │ 30D vec  │
               ▼                         ▼          ▼
  ┌──────────────────────────┐      ┌─────────────────────────────┐
  │   TacticalDB Engine      │      │    FAISS Vector Index       │
  │   - tactical_playbook    │      │    - C++ Inner Product      │
  │   - Condition Evaluation │      │    - Cosine KNN Search      │
  └────────────┬─────────────┘      └───────────────┬─────────────┘
               │                                    │
               │ db_results (rules)                 │ vec_results (distances)
               └─────────────────┬──────────────────┘
                                 │
                                 ▼
                    ┌──────────────────────────┐
                    │       RAGRetriever       │
                    │   Reciprocal Rank Fusion │
                    │   RRF(d) = Σ 1/(60 + r)  │
                    └────────────┬─────────────┘
                                 │
                                 ▼ Top-k Fused Directives
                    ┌──────────────────────────┐
                    │      ContextBuilder      │
                    │   - Battlefield Report   │
                    │   - Unit Statuses (Bots) │
                    │   - Tactical Doctrine    │
                    │   - Historical Outcomes  │
                    │   - Budget Truncation    │
                    └────────────┬─────────────┘
                                 │
                                 ▼ Assembled Prompt
                    ┌──────────────────────────┐
                    │ QwenEngine (llama.cpp)   │
                    │ Strategic Squad Orders   │
                    └──────────────────────────┘
```

> [!WARNING]
> While designed as an advanced hybrid RAG architecture, the current codebase suffers from critical implementation defects:
> 1. In [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L398), the passed `game_state` is hardcoded to only `{"player_health": self.player.health, "player_near_cover": True}`.
> 2. A catastrophic regex flaw in [`TacticalDB._evaluate_condition`](file:///c:/Users/jaint/Desktop/game/rag_system/tactical_db.py#L13-L25) substitutes Python boolean literals and logical operators (`and`, `or`, `True`) with `'False'`, causing syntax errors on compound conditions.
> 3. Because `False` evaluates to integer `0` in Python numeric comparisons, missing variables in `var < N` evaluate to `0 < N` (True). As a result, rule **T003 (`bot_health < 20`) ALWAYS fires**, while almost all other rules are completely dead.
> 4. In [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L125), `AsyncVectorDB` is passed into `RAGRetriever` instead of a raw FAISS index. Because `AsyncVectorDB` lacks the `.ntotal` attribute, vector search silently aborts on every cycle.

---

## Source Files & Architecture

| Component | File Path | Key Classes / Functions | Primary Responsibility |
|---|---|---|---|
| **Hybrid Retriever** | [`rag_system/rag_retriever.py`](file:///c:/Users/jaint/Desktop/game/rag_system/rag_retriever.py#L5-L57) | [`RAGRetriever`](file:///c:/Users/jaint/Desktop/game/rag_system/rag_retriever.py#L5) | Coordinates FAISS search, symbolic rule querying, and Reciprocal Rank Fusion |
| **Tactical Rule DB** | [`rag_system/tactical_db.py`](file:///c:/Users/jaint/Desktop/game/rag_system/tactical_db.py#L4-L31) | [`TacticalDB`](file:///c:/Users/jaint/Desktop/game/rag_system/tactical_db.py#L4) | Evaluates condition strings against game state, filters doctrine by bot type |
| **Context Builder** | [`rag_system/context_builder.py`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L4-L38) | [`ContextBuilder`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L4) | Assembles JSON telemetry and RAG results into LLM prompts with character truncation |
| **Rule Knowledge Base**| [`rag_system/tactical_playbook.json`](file:///c:/Users/jaint/Desktop/game/rag_system/tactical_playbook.json#L1-L184)| `rules` JSON Array | 20 curated tactical doctrines covering Combat, Scouting, Defense, and Emergency phases |
| **Game Loop Integration**| [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L378-L411) | `NeuralWarfare._run_game_step()` | Instantiates RAG system, dispatches 5-second queries, feeds prompt to `QwenEngine` |

---

## Component 1: `RAGRetriever` (`rag_system/rag_retriever.py`)

The [`RAGRetriever`](file:///c:/Users/jaint/Desktop/game/rag_system/rag_retriever.py#L5) coordinates vector similarity search and symbolic rule retrieval.

```python
class RAGRetriever:
    def __init__(self, vector_index=None, tactical_db: Optional[TacticalDB] = None):
        self.vector_index = vector_index
        self.tactical_db = tactical_db or TacticalDB()
        self.dynamic_tactics: List[Dict[str, Any]] = []
```

### Method: `retrieve(game_state, player_vector, k=5)`

The core retrieval method takes the game state dictionary, the player's 30D embedding vector, and an integer `k` specifying the maximum number of fused results to return.

```
                       retrieve() EXECUTION TRACE
                       
                    ┌────────────────────────────┐
                    │   Input: game_state dict   │
                    │   Input: player_vector (30D)   │
                    └──────────────┬─────────────┘
                                   │
         ┌─────────────────────────┴────────────────────────┐
         │                                                  │
         ▼                                                  ▼
┌─────────────────────────────────┐        ┌──────────────────────────────────┐
│ VECTOR SEARCH BRANCH            │        │ SYMBOLIC RULE BRANCH             │
│ 1. Verify vector_index is not   │        │ 1. TacticalDB.query_by_condition │
│    None and vector is not None  │        │    evaluates condition strings   │
│ 2. Coerce to float32 (1, 30)    │        │ 2. Evaluate dynamic_tactics      │
│ 3. Check hasattr(idx, 'ntotal') │        │ 3. Assign priority scores:       │
│    and idx.ntotal > 0           │        │    CRITICAL = 3                  │
│ 4. Execute index.search(q, k)   │        │    HIGH     = 2                  │
│ 5. Map results:                 │        │    MEDIUM   = 1                  │
│    {'source':'vector','id':..., │        │ 4. Map results:                  │
│     'score': distance}          │        │    {'source':'db','id':...,      │
│                                 │        │     'rule':..., 'score':...}     │
└────────────────┬────────────────┘        └────────────────┬─────────────────┘
                 │                                          │
                 │ vec_results                              │ key_results
                 └────────────────────┬─────────────────────┘
                                      │
                                      ▼
                        ┌───────────────────────────┐
                        │ reciprocal_rank_fusion()  │
                        │ - Sort each list by score │
                        │ - Score = 1 / (60 + r + 1)│
                        │ - Return fused[:k]        │
                        └───────────────────────────┘
```

#### Step-by-Step Code Walkthrough:

```python
    def retrieve(self, game_state: Dict[str, Any], player_vector: np.ndarray, k: int = 5) -> List[Dict[str, Any]]:
        vec_results = []
        if self.vector_index is not None and player_vector is not None:
            try:
                player_vector = np.asarray(player_vector, dtype=np.float32)
                if len(player_vector.shape) == 1:
                    q_vec = player_vector.reshape(1, -1).astype(np.float32)
                else:
                    q_vec = player_vector.astype(np.float32)
                if hasattr(self.vector_index, 'ntotal') and self.vector_index.ntotal > 0:
                    distances, indices = self.vector_index.search(q_vec, k)
                    for i, idx in enumerate(indices[0]):
                        if idx != -1:
                            vec_results.append({'source': 'vector', 'id': str(idx), 'score': float(distances[0][i])})
            except Exception as e:
                print(f"Vector search failed: {e}")
```

1. **Vector Normalization & Reshaping**: Lines 14–19 ensure `player_vector` is formatted as a 2D matrix of shape `(1, 30)` with `float32` precision, required by FAISS C++ bindings.
2. **FAISS Search Execution**: Lines 20–25 query the index. If an index is populated, `indices[0]` contains the row IDs and `distances[0]` contains the inner product cosine similarities.
3. **The Index Type Mismatch (Defect)**:
   In [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L125), `self.rag_retriever = RAGRetriever(self.vector_db, TacticalDB())` passes `self.vector_db` (`AsyncVectorDB`).
   However, [`AsyncVectorDB`](file:///c:/Users/jaint/Desktop/game/vector_db.py#L255-L324) does **not** expose an `ntotal` attribute, nor does it have a direct `.search()` method. The underlying FAISS index is located at `self.vector_db.db.faiss_index`.
   Because `hasattr(self.vector_index, 'ntotal')` returns `False`, **this entire block is silently skipped**, and `vec_results` remains empty (`[]`) on every call.

```python
        db_results = self.tactical_db.query_by_condition(game_state)
        for dyn in self.dynamic_tactics:
            cond = dyn.get('condition', '')
            if self.tactical_db._evaluate_condition(cond, game_state):
                db_results.append(dyn)
        key_results = []
        for idx, rule in enumerate(db_results):
            priority = rule.get('priority', 'MEDIUM')
            score = 3 if priority == 'CRITICAL' else 2 if priority == 'HIGH' else 1
            key_results.append({'source': 'db', 'id': rule.get('id', f'dyn_{idx}'), 'rule': rule, 'score': score})
        fused = self.reciprocal_rank_fusion(vec_results, key_results)
        return fused[:k]
```

4. **Rule Database Query**: Line 27 invokes `query_by_condition(game_state)` against the static rules loaded from JSON.
5. **Dynamic Rule Evaluation**: Lines 28–31 iterate over runtime-learned tactics in `self.dynamic_tactics`.
6. **Priority Scoring**: Lines 32–36 convert discrete priority strings into integer scores for ranking:
   - `CRITICAL` $\rightarrow 3$
   - `HIGH` $\rightarrow 2$
   - `MEDIUM` (or unspecified) $\rightarrow 1$
7. **Fusion and Truncation**: Line 37 calls RRF to merge vector matches and rule matches, returning the top `k` directives (default $k = 5$).

---

## Component 2: `TacticalDB` (`rag_system/tactical_db.py`)

The [`TacticalDB`](file:///c:/Users/jaint/Desktop/game/rag_system/tactical_db.py#L4) manages the repository of strategic rules and executes runtime condition evaluation.

```python
class TacticalDB:
    def __init__(self, playbook_path='rag_system/tactical_playbook.json'):
        self.playbook_path = playbook_path
        self.rules = []
        self._load_playbook()

    def _load_playbook(self):
        if not os.path.exists(self.playbook_path): return
        with open(self.playbook_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            self.rules = data.get('rules', [])
```

### The Condition Evaluation Engine: `_evaluate_condition()`

The condition evaluator is responsible for determining whether a rule's textual condition (e.g., `"player_health < 30 AND player_near_cover"`) matches the current `game_state` dictionary:

```python
    def _evaluate_condition(self, condition_str, game_state):
        if not condition_str: return True
        eval_str = condition_str.replace(' AND ', ' and ').replace(' OR ', ' or ')
        for key, value in game_state.items():
            if isinstance(value, bool): val_str = str(value)
            elif isinstance(value, (int, float)): val_str = str(value)
            elif isinstance(value, str): val_str = f"'{value}'"
            else: continue
            eval_str = re.sub(fr'\b{key}\b', val_str, eval_str)
        eval_str = re.sub(r'\b[a-zA-Z_]+\b', 'False', eval_str)
        try: return bool(eval(eval_str, {'__builtins__': {}}, {}))
        except: return False
```

### The Critical Regex Bug & Operator Destruction

Line 23 contains a fatal flaw in regular expression replacement:
```python
eval_str = re.sub(r'\b[a-zA-Z_]+\b', 'False', eval_str)
```

The author's intent was to replace any unsupplied variables with `False`. However, the regex pattern `\b[a-zA-Z_]+\b` matches **every alphanumeric word sequence**, including Python's own language keywords and boolean literals.

#### Catastrophic Failure Mechanism 1: Destruction of Logical Operators (`and`, `or`)
When `condition_str` contains `' AND '` or `' OR '`, line 15 normalizes them to lowercase `' and '` and `' or '`.
Line 23 then matches the words `and` and `or` as `[a-zA-Z_]+` and replaces them with `'False'`:
- `player_health < 30 and player_near_cover`
- If `player_health = 100` and `player_near_cover = True`:
  - After dictionary substitution: `100 < 30 and True`
  - After line 23 regex substitution: `100 < 30 False False`
- When passed to `eval("100 < 30 False False")`, Python raises `SyntaxError: invalid syntax`.
- The `except: return False` block catches the syntax error and silently returns `False`.
- **Result: ANY rule containing `AND` or `OR` can NEVER evaluate to `True`, under any circumstances!**

#### Catastrophic Failure Mechanism 2: Inversion of Boolean Literals (`True` $\rightarrow$ `False`)
If a variable in `game_state` has the boolean value `True`, line 17 converts it to the string `"True"`.
Line 23 then matches the word `True` and replaces it with `'False'`:
- `_evaluate_condition("player_near_cover", {"player_near_cover": True})`
  - After dict substitution: `"True"`
  - After line 23 regex: `"False"`
  - Evaluates to: `False`!
- **Result: Even solitary boolean flags can never evaluate to `True` if their value in `game_state` is `True`!**

#### Catastrophic Failure Mechanism 3: Missing Numeric Variables Default to 0
In Python, `bool` is a subclass of `int`, where `False == 0` and `True == 1`:
```python
isinstance(False, int)  # True
int(False)              # 0
False < 20              # True (0 < 20)
```
When a condition references a numeric variable that is **not present** in `game_state` (such as `bot_health`), line 23 replaces the unknown variable name with `'False'`:
- Condition: `bot_health < 20`
- `bot_health` is not in `game_state`
- Line 23 transforms: `bot_health < 20` $\rightarrow$ `False < 20`
- Python evaluates: `0 < 20` $\rightarrow$ **`True`**!
- **Result: Rule T003 (`bot_health < 20`) evaluates to `True` on EVERY single game tick, regardless of actual bot health!**

---

## Detailed Rule Trace: Why Only T003 Fires

In [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L398), the `game_state` passed into the retriever is:
```python
game_state = {"player_health": self.player.health, "player_near_cover": True}
```
At initial full player health (`player_health = 100`):

| Rule ID | Condition in Playbook | Substituted String | Post-Regex String (`line 23`) | `eval()` Result | Why It Fails / Succeeds |
|:---|:---|:---|:---|:---:|:---|
| **T001** | `player_health < 30 AND player_near_cover` | `100 < 30 and True` | `100 < 30 False False` | **False** | `SyntaxError`: `and` and `True` replaced by `False` |
| **T002** | `player_has_sniper` | `player_has_sniper` | `False` | **False** | Evaluates `bool(False) == False` |
| **T003** | `bot_health < 20` | `bot_health < 20` | `False < 20` | **TRUE** | **CRITICAL BUG: `0 < 20` is True. Always fires!** |
| **T004** | `player_unseen_time > 10` | `player_unseen_time > 10` | `False > 10` | **False** | Evaluates `0 > 10 == False` |
| **T005** | `player_reloading` | `player_reloading` | `False` | **False** | Evaluates `bool(False) == False` |
| **T006** | `base_under_attack` | `base_under_attack` | `False` | **False** | Evaluates `bool(False) == False` |
| **T007** | `player_using_explosives`| `player_using_explosives` | `False` | **False** | Evaluates `bool(False) == False` |
| **T008** | `ammo_low` | `ammo_low` | `False` | **False** | Evaluates `bool(False) == False` |
| **T009** | `player_cornered` | `player_cornered` | `False` | **False** | Evaluates `bool(False) == False` |
| **T010** | `chokepoint_breached` | `chokepoint_breached` | `False` | **False** | Evaluates `bool(False) == False` |
| **T011** | `suspected_ambush` | `suspected_ambush` | `False` | **False** | Evaluates `bool(False) == False` |
| **T012** | `outnumbered` | `outnumbered` | `False` | **False** | Evaluates `bool(False) == False` |
| **T013** | `player_stationary` | `player_stationary` | `False` | **False** | Evaluates `bool(False) == False` |
| **T014** | `vip_exposed` | `vip_exposed` | `False` | **False** | Evaluates `bool(False) == False` |
| **T015** | `health_pack_nearby AND bot_health < 50` | `health_pack_nearby and bot_health < 50` | `False False False < 50` | **False** | `SyntaxError`: `and` and identifiers become `False` |
| **T016** | `player_charging` | `player_charging` | `False` | **False** | Evaluates `bool(False) == False` |
| **T017** | `high_ground_available` | `high_ground_available` | `False` | **False** | Evaluates `bool(False) == False` |
| **T018** | `crossfire_setup` | `crossfire_setup` | `False` | **False** | Evaluates `bool(False) == False` |
| **T019** | `flank_exposed` | `flank_exposed` | `False` | **False** | Evaluates `bool(False) == False` |
| **T020** | `squad_wiped` | `squad_wiped` | `False` | **False** | Evaluates `bool(False) == False` |

### The Gameplay Consequence
Out of 20 tactical rules in the playbook, **exactly 1 rule (T003) fires, 100% of the time**.
Rule T003 dictates:
> `"RETREAT - Bot is heavily damaged. Fall back to cover and wait for reinforcement. (Formation: DEFENSIVE)"`

Because T003 is the sole rule passed to the LLM Commander on every cycle, the LLM is constantly told that its units are critically damaged and must retreat into defensive formations — even at the start of a match when all bots are at 100% health and have full ammo!

---

## Component 3: Reciprocal Rank Fusion (RRF) Deep Dive

Reciprocal Rank Fusion is an information retrieval technique designed to combine ranked lists from distinct retrieval engines (e.g., BM25 keyword search and dense vector search) without requiring score normalization.

### Mathematical Formulation

Given a set of retrieval systems $M$ and a document $d$, the RRF score is defined as:

$$RRF(d) = \sum_{m \in M} \frac{1}{c + r_m(d)}$$

Where:
- $r_m(d) \in \{1, 2, \dots, N\}$ is the 1-based rank of document $d$ in the output of retrieval system $m$.
- $c$ is a smoothing constant (typically $c = 60$) that prevents high-ranking items from completely dominating the aggregate score and dampens the impact of low-rank outliers.

If an item appears near the top of **both** retrieval lists (e.g., Rank 1 in vector search and Rank 1 in symbolic rules), its score is reinforced:

$$Score_{fused} = \frac{1}{60 + 1} + \frac{1}{60 + 1} = \frac{1}{61} + \frac{1}{61} \approx 0.016393 + 0.016393 = 0.032786$$

### The Implementation in `RAGRetriever`

```python
    def reciprocal_rank_fusion(self, vec_results, key_results, c=60):
        vec_sorted = sorted(vec_results, key=lambda x: x.get('score', 0), reverse=True)
        key_sorted = sorted(key_results, key=lambda x: x.get('score', 0), reverse=True)
        scores = {}
        items = {}
        for rank, item in enumerate(vec_sorted):
            item_id = f"vec_{item['id']}"
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (c + rank + 1)
            items[item_id] = item
        for rank, item in enumerate(key_sorted):
            item_id = f"db_{item['id']}"
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (c + rank + 1)
            items[item_id] = item
        sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
        return [items[item_id] for item_id in sorted_ids]
```

### The Disjoint Namespace Flaw

Notice how `item_id` is generated:
- For vector search results: `item_id = f"vec_{item['id']}"` (e.g., `"vec_0"`, `"vec_1"`)
- For database rule results: `item_id = f"db_{item['id']}"` (e.g., `"db_T003"`)

Because every vector ID is prefixed with `"vec_"` and every database rule ID is prefixed with `"db_"`, **the two sets of keys are strictly disjoint**:

$$\{ \text{vec\_id} \} \cap \{ \text{db\_id} \} = \emptyset$$

Consequently:
1. `scores.get(item_id, 0.0)` is **always `0.0`**. No item can ever receive a score from both lists!
2. The score for rank $r$ is always identical across both systems:
   $$Score(r) = \frac{1}{60 + r + 1}$$
   - Rank 0: $\frac{1}{61} \approx 0.016393$
   - Rank 1: $\frac{1}{62} \approx 0.016129$
   - Rank 2: $\frac{1}{63} \approx 0.015873$
3. When `sorted(scores.keys(), key=lambda x: scores[x], reverse=True)` runs, items from `vec_results` and `key_results` at the same rank have **exact tie scores**.
4. Python's `sort()` is stable. Because all `"vec_*"` keys are inserted into the `scores` dictionary before `"db_*"` keys, ties are resolved in favor of insertion order:
   - Rank 0 Vector (`vec_0`): score = $0.016393$
   - Rank 0 Rule (`db_T003`): score = $0.016393$
   - Fused order: `[vec_0, db_T003, vec_1, db_rule2, ...]`

Instead of mathematical fusion reinforcing shared concepts, RRF here degenerates into a **round-robin zip** of the two lists.

---

## Component 4: `ContextBuilder` (`rag_system/context_builder.py`)

The [`ContextBuilder`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L4) formats telemetry data and RAG results into a standardized prompt string for the LLM Commander.

```python
class ContextBuilder:
    def __init__(self, max_tokens=1500):
        self.max_tokens = max_tokens
        self.max_chars = max_tokens * 4

    def build_prompt(self, battlefield_report, rag_results, bot_statuses):
        report_str = json.dumps(battlefield_report, indent=2)
        bots_str = json.dumps(bot_statuses, indent=2)
        tactics_context = self.format_tactical_context(rag_results)
        history_context = self.format_historical_examples(rag_results)
        prompt = f"""COMMANDER BRIEFING
==================
BATTLEFIELD REPORT:
{report_str}

UNIT STATUS:
{bots_str}

TACTICAL DOCTRINE (RAG Context):
{tactics_context}

HISTORICAL OUTCOMES:
{history_context}

MISSION: Based on the current state and tactical doctrine, issue orders to your units.
"""
        return self.truncate_to_budget(prompt)
```

### Context Formatting Methods

#### 1. `format_tactical_context(results)`
Filters `results` for items with `source == 'db'`, extracting the rule ID, tactic description, and formation:
```python
    def format_tactical_context(self, results):
        tactics = []
        for res in results:
            if res.get('source') == 'db':
                rule = res.get('rule', {})
                tactic_str = f"- [{rule.get('id', 'UNK')}] {rule.get('tactic', 'No description')} (Formation: {rule.get('formation', 'N/A')})"
                tactics.append(tactic_str)
        return '\n'.join(tactics) if tactics else 'No relevant doctrine found.'
```

#### 2. `format_historical_examples(results)`
Filters `results` for items with `source == 'vector'`, extracting the index ID and similarity score:
```python
    def format_historical_examples(self, results):
        history = []
        for res in results:
            if res.get('source') == 'vector':
                hist_str = f"- Past encounter {res.get('id', 'N/A')} shows similarity score {res.get('score', 0.0):.2f}"
                history.append(hist_str)
        return '\n'.join(history) if history else 'No historical matches found.'
```

### Token Budgeting & The Truncation Flaw

```python
    def truncate_to_budget(self, text):
        if len(text) <= self.max_chars: return text
        warning = '\n...[CONTENT TRUNCATED TO MEET TOKEN BUDGET]...'
        return text[:self.max_chars - len(warning)] + warning
```

- **Character Multiplier**: Assumes 1 token $\approx$ 4 characters (`max_tokens = 1500` $\rightarrow$ `max_chars = 6000`).
- **End-Truncation Defect**: When the prompt exceeds 6,000 characters (common when `battlefield_report` contains dense obstacle and entity lists), `truncate_to_budget` slices characters directly off the **end** of the prompt string.
- Crucially, the sections positioned at the very end of the prompt are:
  1. `HISTORICAL OUTCOMES`
  2. `MISSION: Based on the current state and tactical doctrine, issue orders to your units.`
- Slicing from the end cuts off the system's actual call-to-action instruction (`MISSION`), leaving the LLM with raw JSON data and no command directive. Furthermore, slicing mid-string frequently leaves invalid, dangling JSON structures that break downstream parsers.

### Concrete Example of the Generated Prompt at Runtime

Because vector search is bypassed and only T003 fires, the actual prompt generated during gameplay is:

```text
COMMANDER BRIEFING
==================
BATTLEFIELD REPORT:
{
  "timestamp": 1790003015.12,
  "game_time_remaining": 55.0,
  "combat_phase": "COMBAT",
  "score": {
    "player": 0,
    "ai": 0
  },
  "player": {
    "position": [400.0, 300.0],
    "health": 100,
    "velocity": [0.0, 0.0]
  },
  "arena": {
    "dimensions": [800, 600],
    "cover_zones": 4
  }
}

UNIT STATUS:
[
  {
    "id": "BOT_1",
    "hp": 100,
    "ammo": 30,
    "state": "IDLE"
  },
  {
    "id": "BOT_2",
    "hp": 100,
    "ammo": 30,
    "state": "IDLE"
  }
]

TACTICAL DOCTRINE (RAG Context):
- [T003] RETREAT - Bot is heavily damaged. Fall back to cover and wait for reinforcement. (Formation: DEFENSIVE)

HISTORICAL OUTCOMES:
No historical matches found.

MISSION: Based on the current state and tactical doctrine, issue orders to your units.
```

---

## The Semantic Void: Meaningless Vector Search Results

Even if the `AsyncVectorDB` wrapper mismatch were fixed and FAISS returned nearest-neighbor results, the vector retrieval branch would provide **zero actionable tactical guidance** to the LLM.

### What FAISS Returns
A FAISS search query returns two arrays:
1. `indices`: A 2D integer array of row indices into the vector index matrix (e.g., `[[0, 4, 12]]`).
2. `distances`: A 2D float array of inner-product similarity scores (e.g., `[[0.9412, 0.8871, 0.8120]]`).

### How `ContextBuilder` Formats These Matches
In [`ContextBuilder.format_historical_examples`](file:///c:/Users/jaint/Desktop/game/rag_system/context_builder.py#L27-L33):
```python
hist_str = f"- Past encounter {res.get('id', 'N/A')} shows similarity score {res.get('score', 0.0):.2f}"
```
This renders into the prompt as:
```text
HISTORICAL OUTCOMES:
- Past encounter 0 shows similarity score 0.94
- Past encounter 4 shows similarity score 0.89
- Past encounter 12 shows similarity score 0.81
```

### The Complete Absence of Metadata
Notice what is missing:
- **No Player Action**: What was the player doing? Were they camping, rushing, or sniping?
- **No AI Tactic**: Which tactical doctrine was deployed by the bots during encounter 0?
- **No Outcome**: Did the bots eliminate the player, or was the squad wiped out?
- **No Win/Loss Reward**: Was the engagement successful?

Telling an LLM *"Past encounter 0 shows similarity score 0.94"* provides no semantic context. The language model cannot deduce what happened in encounter 0 because encounter 0 is merely a database row index. Without metadata labeling (e.g., `"- Past encounter 0: Player camped with sniper; Flank tactic succeeded with 0 bot losses"`), vector search in this RAG architecture is completely meaningless.

---

## Unused & Orphaned Capabilities

The RAG codebase contains several advanced tactical methods that were implemented but never connected to the active gameplay loop:

### 1. Bot-Type Filtering: `TacticalDB.query_by_bot_type()`
```python
    def query_by_bot_type(self, bot_type):
        bot_type = bot_type.upper()
        return [rule for rule in self.rules if bot_type in [b.upper() for b in rule.get('applicable_bots', [])] or 'ANY' in [b.upper() for b in rule.get('applicable_bots', [])]]
```
- **Purpose**: Filters the 20 rules in `tactical_playbook.json` by bot specialization (`SCOUT`, `FLANKER`, `ASSAULT`, `HEAVY`, `SNIPER`, or `ANY`).
- **Status**: **Never invoked**. [`main.py`](file:///c:/Users/jaint/Desktop/game/main.py#L402) exclusively calls `rag_retriever.retrieve(game_state, player_vec)`, which calls `query_by_condition()`. The bot swarm never receives role-tailored tactics.

### 2. Counter-Strategy Matching: `TacticalDB.get_counter_tactics()`
```python
    def get_counter_tactics(self, observed_strategy):
        observed = observed_strategy.lower()
        return [rule for rule in self.rules if observed in rule.get('condition', '').lower() or observed in rule.get('tactic', '').lower()]
```
- **Purpose**: Performs keyword substring search over rules to find immediate counters (e.g., retrieving `T002` when `observed_strategy = "sniper"`).
- **Status**: **Never invoked**. No meta-controller or classification pipeline calls this method.

### 3. Dynamic Learning Feedback Loop: `RAGRetriever.record_new_tactic()`
```python
    def record_new_tactic(self, tactic: Dict[str, Any], outcome: str) -> None:
        new_rule = tactic.copy()
        new_rule['outcome'] = outcome
        new_rule['id'] = f"DYN_{len(self.dynamic_tactics):03d}"
        self.dynamic_tactics.append(new_rule)
```
- **Purpose**: Enables runtime online adaptation. When the LLM Commander invents an effective novel tactic or a round ends in victory, `record_new_tactic()` is designed to append the new rule into `self.dynamic_tactics`.
- **Status**: **Orphaned**. There are zero calls to `record_new_tactic()` anywhere in the codebase. As a consequence:
  - `self.dynamic_tactics` remains permanently empty (`[]`).
  - Lines 28–31 of `retrieve()` loop over an empty list on every single frame.
  - The AI cannot learn or adapt between rounds.

---

## Comprehensive Flaws & Root Cause Analysis

| # | Component | Flaw Description | Root Cause | Runtime Manifestation | Production Fix |
|:---|:---|:---|:---|:---|:---|
| **1** | `tactical_db.py` | Over-broad regex replaces Python keywords and booleans | `re.sub(r'\b[a-zA-Z_]+\b', 'False', eval_str)` matches `and`, `or`, `not`, `True` | Any rule with `AND`/`OR` throws `SyntaxError` and returns `False`. Rules with `True` become `False`. | Replace `eval()` with a safe AST evaluator or token-aware parser that preserves boolean logic and keywords. |
| **2** | `tactical_db.py` | Numeric comparison bug causes T003 to fire continuously | Missing variables become `'False'` (int `0`), so `0 < 20` evaluates to `True` | Rule T003 (`bot_health < 20`) permanently fires every 5s, forcing full-health bots into defensive retreat. | Ensure missing variables evaluate to `None` or raise an undefined symbol check rather than coercing to 0. |
| **3** | `main.py` | Starved `game_state` dictionary | Line 398 only passes `player_health` and `player_near_cover` | 18 out of 20 playbook rules reference variables that are never provided by the game loop. | Populate `game_state` with bot health, ammo counts, player weapons, reload status, and combat distances. |
| **4** | `rag_retriever.py` | FAISS index type mismatch bypasses vector search | `AsyncVectorDB` passed to `RAGRetriever`, but `retrieve()` checks `hasattr(vector_index, 'ntotal')` | `hasattr` evaluates to `False`. Vector search block never runs; `vec_results` is always empty. | Pass `self.vector_db.db.faiss_index` or implement a synchronous/cached `.search()` API on `AsyncVectorDB`. |
| **5** | `rag_retriever.py` | RRF uses disjoint ID namespaces | Vector IDs prefixed with `"vec_"`, DB IDs with `"db_"` | Items never share keys. Reciprocal scores never accumulate. RRF degrades into an arbitrary round-robin zip. | Harmonize retrieval IDs around semantic concepts or tactical tags rather than prefixing by source. |
| **6** | `context_builder.py` | Vector search results lack semantic metadata | Only raw integer row indices and float distance scores are stored in `vec_results` | LLM receives meaningless lines like `"Past encounter 0 shows similarity score 0.94"`. | Store metadata (tactic name, win/loss outcome, engagement distance) alongside vector embeddings. |
| **7** | `context_builder.py` | Character-budget truncation slices from end of prompt | `text[:max_chars]` slices from index 0 to limit, discarding tail content | Truncates the `MISSION` instruction and leaves malformed JSON when telemetry exceeds 6,000 chars. | Prioritize and preserve core instructions; truncate low-priority telemetry elements or summary lists first. |
| **8** | `tactical_db.py` | `eval()` execution poses security vulnerability | Code passes string to Python `eval()` without AST sanitization | While `__builtins__` is emptied, string manipulation vulnerabilities remain an anti-pattern. | Replace with `ast.literal_eval` or a dedicated rule engine (e.g., boolean expression parser). |
| **9** | `rag_retriever.py` | Dynamic learning feedback loop is completely broken | `record_new_tactic()` is never invoked after combat rounds | `self.dynamic_tactics` is permanently empty; AI never learns or retains successful strategies. | Hook `record_new_tactic()` into `TelemetryEngine` and `ContributionTracker` post-round evaluation. |

---

## Production Fix Implementations

### 1. Robust Condition Evaluator (`rag_system/tactical_db.py`)

Replace the unsafe and buggy string-replacement `eval()` with an AST-based safe boolean evaluator:

```python
import ast
import operator

class SafeConditionEvaluator(ast.NodeVisitor):
    OPS = {
        ast.And: lambda a, b: a and b,
        ast.Or: lambda a, b: a or b,
        ast.Lt: operator.lt,
        ast.LtE: operator.le,
        ast.Gt: operator.gt,
        ast.GtE: operator.ge,
        ast.Eq: operator.eq,
        ast.NotEq: operator.ne,
        ast.Not: operator.not_,
    }

    def __init__(self, context: dict):
        self.context = context

    def evaluate(self, expr: str) -> bool:
        if not expr or not expr.strip():
            return True
        try:
            tree = ast.parse(expr.strip(), mode='eval')
            return bool(self.visit(tree.body))
        except Exception:
            return False

    def visit_Name(self, node):
        if node.id in self.context:
            return self.context[node.id]
        # Undefined variables default to False for booleans, None for comparisons
        return False

    def visit_Constant(self, node):
        return node.value

    def visit_UnaryOp(self, node):
        op_type = type(node.op)
        if op_type in self.OPS:
            return self.OPS[op_type](self.visit(node.operand))
        raise ValueError(f"Unsupported unary op: {op_type}")

    def visit_BoolOp(self, node):
        op_type = type(node.op)
        values = [self.visit(val) for val in node.values]
        if op_type == ast.And:
            return all(values)
        elif op_type == ast.Or:
            return any(values)
        return False

    def visit_Compare(self, node):
        left = self.visit(node.left)
        if left is False and node.left.id not in self.context:
            # Variable was missing from context; comparison should fail
            return False
        for op, comparator in zip(node.ops, node.comparators):
            right = self.visit(comparator)
            op_type = type(op)
            if op_type not in self.OPS or not self.OPS[op_type](left, right):
                return False
            left = right
        return True
```

### 2. Enriched Game State Generator (`main.py`)

Supply the full spectrum of required variables to satisfy playbook conditions:

```python
# Enriched Game State for RAG Retrieval
min_bot_health = min([b.health for b in self.bots]) if self.bots else 0
avg_bot_ammo = sum([b.ammo for b in self.bots]) / max(1, len(self.bots))

game_state = {
    "player_health": self.player.health,
    "player_near_cover": any(self.arena.get_distance_to_cover(self.player.pos) < 60),
    "player_has_sniper": getattr(self.player, "current_weapon", "") == "SNIPER",
    "player_reloading": getattr(self.player, "is_reloading", False),
    "player_unseen_time": getattr(self, "player_unseen_timer", 0.0),
    "bot_health": min_bot_health,
    "ammo_low": avg_bot_ammo < 10,
    "outnumbered": len(self.bots) < 2,
    "base_under_attack": getattr(self.arena, "base_damaged_recently", False),
    "squad_wiped": len([b for b in self.bots if b.health > 0]) == 0
}
```

### 3. Vector DB Adapter with Semantic Outcomes

Connect `VectorDB` properly and append semantic outcome annotations to historical encounters:

```python
# Inside RAGRetriever.retrieve():
if self.vector_index is not None and player_vector is not None:
    try:
        # Resolve underlying index if wrapped in AsyncVectorDB
        index = getattr(self.vector_index, 'faiss_index', None)
        if index is None and hasattr(self.vector_index, 'db'):
            index = getattr(self.vector_index.db, 'faiss_index', None)
        
        if index is not None and hasattr(index, 'ntotal') and index.ntotal > 0:
            distances, indices = index.search(q_vec, k)
            for i, idx in enumerate(indices[0]):
                if idx != -1:
                    # Retrieve episode metadata from storage
                    meta = self.vector_index.db.vector_index[idx].get("metadata", {})
                    tactic_tag = meta.get("active_tactic", "UNKNOWN")
                    outcome = meta.get("outcome", "NEUTRAL")
                    vec_results.append({
                        'source': 'vector',
                        'id': str(idx),
                        'score': float(distances[0][i]),
                        'summary': f"Encounter {idx}: Player profile matched; Tactic '{tactic_tag}' led to {outcome}."
                    })
    except Exception as e:
        print(f"Vector search failed: {e}")
```

---

*Next: [04_qwen_llm_commander.md](04_qwen_llm_commander.md)*
