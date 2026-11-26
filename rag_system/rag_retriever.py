# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ced31a05861bab3fe5cc
import numpy as np
from typing import List, Dict, Any, Optional
from .tactical_db import TacticalDB

class RAGRetriever:
    """
    Retrieves tactical information by merging vector similarity results 
    with tactical DB keyword matches.
    """
    def __init__(self, vector_index=None, tactical_db: Optional[TacticalDB] = None):
        self.vector_index = vector_index
        self.tactical_db = tactical_db or TacticalDB()
        self.dynamic_tactics: List[Dict[str, Any]] = []

    def retrieve(self, game_state: Dict[str, Any], player_vector: np.ndarray, k: int = 5) -> List[Dict[str, Any]]:
        """
        Retrieves top k tactical results using RRF (Reciprocal Rank Fusion) on 
        vector search (if available) and DB queries.
        """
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
                            vec_results.append({
                                'source': 'vector',
                                'id': str(idx),
                                'score': float(distances[0][i])
                            })
            except Exception as e:
                print(f"Vector search failed: {e}")

        db_results = self.tactical_db.query_by_condition(game_state)
        
        for dyn in self.dynamic_tactics:
            cond = dyn.get('condition', '')
            if self.tactical_db._evaluate_condition(cond, game_state):
                db_results.append(dyn)
        
        key_results = []
        for idx, rule in enumerate(db_results):
            priority = rule.get('priority', 'MEDIUM')
            score = 3 if priority == 'CRITICAL' else 2 if priority == 'HIGH' else 1
            
            key_results.append({
                'source': 'db',
                'id': rule.get('id', f'dyn_{idx}'),
                'rule': rule,
                'score': score
            })
            
        fused = self.reciprocal_rank_fusion(vec_results, key_results)
        
        return fused[:k]

    def record_new_tactic(self, tactic: Dict[str, Any], outcome: str) -> None:
        """Adds LLM-invented tactics to DB in memory."""
        new_rule = tactic.copy()
        new_rule['outcome'] = outcome
        new_rule['id'] = f"DYN_{len(self.dynamic_tactics):03d}"
        self.dynamic_tactics.append(new_rule)
        print(f"Recorded new tactic: {new_rule['id']}")

    def reciprocal_rank_fusion(self, vec_results: List[Dict], key_results: List[Dict], c: int = 60) -> List[Dict]:
        """
        Combines two ranked lists using Reciprocal Rank Fusion.
        RRF_score = sum(1 / (c + rank))
        """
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
