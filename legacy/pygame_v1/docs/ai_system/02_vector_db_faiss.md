# 02 — VectorDB & FAISS — Behavioral Memory System

> **Status (2026-10-23):** original game only. The index is `faiss.IndexFlatIP` (exact, not compressed). The meta-controller's KNN recall never fires, because stored metadata has no `strategy` field. The brain server keeps its own in-memory history of decision windows for the LLM prompt (`server/session.py::History`, see `docs/RAG_PIPELINE_DOCS.md`).

## Overview

The VectorDB is the game's **long-term behavioral memory**. It stores snapshots of the player's 30D behavior vector over time, allowing the AI to recognize patterns like *"this player always rushes after picking up health"* or *"this player camps when low on ammo"*.

---

## Source Files

| File | Class | Role |
|---|---|---|
| `vector_db.py` | `VectorDB` | Core storage, L2 drift detection, KNN search |
| `vector_db.py` | `AsyncVectorDB` | Thread-safe wrapper (main game thread never blocks) |
| `vector_engine/quantized_index.py` | `QuantizedVectorIndex` | FAISS IndexIVFPQ with auto-training |

---

## Architecture: Tiered Memory

```
┌──────────────────────────────────────────────────────────┐
│                    RAM (Primary Storage)                   │
│                                                            │
│  ┌─────────────────┐    ┌────────────────────────────┐   │
│  │ ram_buffer       │    │ vector_index               │   │
│  │ deque(maxlen=100)│    │ List[Dict]                 │   │
│  │ Raw observations │    │ Committed behavioral       │   │
│  │ per-frame data   │    │ episodes with metadata     │   │
│  └─────────────────┘    └────────────┬───────────────┘   │
│                                       │                    │
│  ┌────────────────────────────────────▼──────────────┐   │
│  │ FAISS C++ Index (GPU/CPU accelerated)              │   │
│  │ IndexFlatIP (pre-training) → IndexIVFPQ (trained)  │   │
│  │ Cosine similarity via Inner Product on L2-normed   │   │
│  └───────────────────────────────────────────────────┘   │
└────────────────────────────────────┬─────────────────────┘
                                     │  Flush every 5 commits
                                     │  or every 30 seconds
                                     ▼
┌──────────────────────────────────────────────────────────┐
│                 DISK (Secondary Storage)                   │
│                                                            │
│  vector_store.json                                        │
│  {                                                        │
│    "total_vectors": 142,                                  │
│    "last_updated": 1790003150.89,                        │
│    "backend": "Quantized FAISS",                         │
│    "vectors": [                                           │
│      {                                                    │
│        "id": "ep_1790003014858",                         │
│        "vector": [0.04, 0.0, 0.048, ...],  // 30 floats │
│        "metadata": {                                      │
│          "player_name": "PLAYER_1",                      │
│          "timestamp": 1790003014.858,                    │
│          "level": 1,                                      │
│          "sample_count": 87,                             │
│          "change_rate": 0.2341                           │
│        }                                                  │
│      },                                                   │
│      ...                                                  │
│    ]                                                      │
│  }                                                        │
└──────────────────────────────────────────────────────────┘
```

---

## Change Detection Pipeline

Not every frame produces a new vector episode. The system uses **L2 drift detection** to decide when a behavioral shift is significant enough to store:

```
Frame N vector ──────► L2 Distance from previous vector
                              │
                    ┌─────────▼──────────┐
                    │  drift >= 0.18?     │
                    │  OR                 │
                    │  45 seconds since   │
                    │  last commit?       │
                    │  AND                │
                    │  buffer has > 5     │
                    │  observations?      │
                    └────┬──────────┬─────┘
                         │ YES      │ NO
                         ▼          ▼
                    COMMIT       SKIP
                    episode      (wait)
```

**Parameters:**
| Parameter | Value | Meaning |
|---|---|---|
| `change_threshold` | 0.18 | Minimum L2 distance to trigger commit |
| `window_seconds` | 45.0 | Maximum time between commits |
| `ram_buffer.maxlen` | 100 | Raw observation buffer capacity |
| Flush to disk | Every 5 commits or 30s | Deferred disk writes to avoid frame drops |

---

## FAISS Index Details

### Pre-Training Phase (IndexFlatIP)
- **Type:** Flat inner product index (exact search)
- **Active when:** < 10,000 vectors stored
- **Complexity:** O(n) per query — scans all vectors
- **Accuracy:** 100% (exact nearest neighbor)

### Post-Training Phase (IndexIVFPQ)
- **Type:** Inverted File with Product Quantization
- **Active when:** ≥ 10,000 vectors (auto-trains and migrates)
- **Parameters:**
  - `d = 30` dimensions
  - `nlist = 16` Voronoi cells (inverted file partitions)
  - `m = 10` sub-quantizers (each handles 3 dimensions)
  - `nbits = 8` → 256 centroids per sub-quantizer
  - `nprobe = 4` cells searched at query time
- **Complexity:** O(nprobe × n/nlist) — much faster than flat
- **Accuracy:** ~95% (approximate nearest neighbor)

### The 10,000 Vector Training Requirement

FAISS IndexIVFPQ requires at minimum `nlist × 256 = 16 × 256 × ceil(m) ≈ 9,984` training vectors to properly learn the codebook. The game sets `threshold = 10,000` to prevent premature training.

**Practical impact:** For most play sessions (< 2 hours), the flat index is used because not enough behavioral episodes accumulate. The quantized index only activates after extensive play across multiple sessions.

---

## How KNN Search Works

When the RAG retriever asks "what did this player behavior look like before?":

```python
# 1. Normalize the query vector (L2 normalization for cosine similarity)
q_norm = normalize_vector(query_vector)  # Unit length

# 2. Search FAISS for k nearest neighbors
distances, indices = faiss_index.search(q_norm, k=5)

# 3. distances = cosine similarities (0.0 = orthogonal, 1.0 = identical)
#    indices = positions in vector_index list

# 4. Return results with metadata
results = [(similarity, vector_index[idx]) for sim, idx in zip(distances, indices)]
```

**What the results mean:**
| Similarity | Interpretation |
|---|---|
| 0.95 – 1.00 | Player is behaving almost identically to a past episode |
| 0.80 – 0.95 | Similar behavioral pattern |
| 0.50 – 0.80 | Loosely similar |
| < 0.50 | Very different behavior (player has changed strategy) |

---

## Aggregated Profile

The `get_aggregated_profile()` method computes the **lifetime mean** across all stored vectors:

```python
# Returns a dict like:
{
    "movement_speed_mean": 0.0342,    # Lifetime average speed
    "aim_accuracy": 0.6123,           # Lifetime average accuracy
    "aggression_score": 0.4891,       # Lifetime average aggression
    ...                               # All 30 features averaged
}
```

This is useful for understanding the player's **overall playstyle** vs. their current moment-to-moment behavior.

---

## AsyncVectorDB Thread Safety

The main game loop runs at 60 FPS. VectorDB operations (especially disk writes and FAISS searches) can take milliseconds. The `AsyncVectorDB` wrapper prevents frame drops:

```
Main Thread (60 FPS)          Worker Thread (background)
     │                              │
     ├─ put("ADD_OBS", data) ──────►│ db.add_observation(data)
     │                              │
     ├─ put("EVALUATE", vec) ──────►│ db.evaluate_change_and_commit(vec)
     │                              │  → L2 drift check
     │                              │  → FAISS add if committed
     │                              │  → Disk flush if needed
     │                              │
     ├─ put("KNN_SEARCH", q, k) ──►│ db.search_knn(q, k)
     │                              │  → results cached in last_knn_results
     │                              │
     ├─ read last_knn_results ◄─────│ (cached, non-blocking)
```

---

## Identified Flaws

| # | Flaw | Impact |
|---|---|---|
| 1 | FAISS search results have no tactical labels | Vector results are just `{'id': '42', 'score': 0.89}` — no tactic/outcome attached |
| 2 | Historical vectors don't record which tactic was active | Can't learn "tactic X worked when player behaved like this" |
| 3 | `vector_store.json` grows unbounded | No pruning of old/irrelevant vectors |
| 4 | QuantizedVectorIndex trains at 10,000 but most sessions produce ~50 | PQ never activates; flat index used forever |
| 5 | L2 normalization done in Python (per-vector loop) | Could use `faiss.normalize_L2()` for batch GPU acceleration |

---

*Next: [03_rag_system.md](03_rag_system.md) — How tactical rules are retrieved and fused*
