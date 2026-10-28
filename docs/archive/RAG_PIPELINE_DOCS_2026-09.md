# RAG Pipeline Documentation

## Tactical Knowledge Base Schema
The tactical knowledge base stores historical game states and optimal strategies as text descriptions combined with dense vectors.
- **Keys**: Time-stamped event IDs.
- **Metadata**: Health, Ammo, Weapon Type, Grid Location.
- **Content**: Tactical narrative (e.g., "Player retreated behind log at x=10, z=15 under heavy fire").

## Vector Retrieval + Keyword Retrieval
- **Vector Retrieval**: FAISS `IndexFlatIP` matches the current 30D game state embedding against stored tactical embeddings to find contextually similar situations.
- **Keyword Retrieval**: TF-IDF or BM25-based keyword matching extracts entities like weapon names, specific coordinates, or specific states ("Reloading", "Critical Health").

## Reciprocal Rank Fusion (RRF)
Combines results from Vector and Keyword retrieval:
$$ \text{RRF Score} = \frac{1}{k + \text{Rank}_{\text{vector}}} + \frac{1}{k + \text{Rank}_{\text{keyword}}} $$
Where $k = 60$. RRF ensures robustness against both semantic shifts and exact-match misses.

## Context Budget
The context window sent to the local LLM (e.g., Llama 3) is strictly budgeted to avoid exceeding token limits (typically max 512-1024 tokens for fast inference).
- **Recent Events**: 30% of budget.
- **RAG Retrieved Tactics**: 50% of budget.
- **System Instructions**: 20% of budget.

## Time Series Bonferroni Correction
When analyzing multiple time-series metrics to establish correlations in tactical behavior, the Bonferroni correction methodology is applied to the p-values to reduce the probability of false-positive tactical correlations.
- Adjusted Threshold: $\alpha / n$ where $n$ is the number of time-series hypotheses tested simultaneously.
