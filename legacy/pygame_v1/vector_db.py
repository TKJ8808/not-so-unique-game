# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-cc4858a0b513fb49df22
import os
import json
import math
import time
import collections
import threading
import queue

try:
    import faiss
    import numpy as np
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

VECTOR_DIM = 30
DB_FILE_PATH = "vector_store.json"

VECTOR_FEATURE_NAMES = [
    "movement_speed_mean", "movement_speed_std", "acceleration_mean", "direction_change_rate",
    "aim_accuracy", "aim_error_std", "shots_per_second", "hit_ratio",
    "reaction_time_mean", "reaction_time_std", "key_press_rate", "key_hold_duration",
    "inter_key_interval", "input_burstiness", "input_entropy", "random_input_rate",
    "non_task_input_rate", "movement_entropy", "action_sequence_entropy", "dodge_frequency",
    "retreat_frequency", "cover_usage", "exploration_rate", "risk_score",
    "aggression_score", "objective_focus", "resource_conservation", "recent_success_rate",
    "recent_failure_rate", "behavioral_change_rate"
]


def normalize_vector(v):
    """L2 Normalize a vector for Cosine Similarity Inner Product."""
    norm = math.sqrt(sum(x * x for x in v))
    if norm == 0:
        return [0.0] * len(v)
    return [x / norm for x in v]


def cosine_similarity(v1, v2):
    """Compute Cosine Similarity between two N-dimensional vectors."""
    dot = sum(a * b for a, b in zip(v1, v2))
    norm1 = math.sqrt(sum(a * a for a in v1))
    norm2 = math.sqrt(sum(b * b for b in v2))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


def euclidean_distance(v1, v2):
    """Compute Euclidean (L2) distance between two N-dimensional vectors."""
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(v1, v2)))


class VectorDB:
    """
    Dedicated Behavioral Vector Database & Tiered Memory Architecture.
    
    FAISS C++ Backend: Accelerates microsecond Cosine Similarity KNN queries via Inner Product index.
    RAM (Primary Storage): Fast short-term observation buffer & in-memory vector index.
    Disk (Secondary Storage): Persistent vector_store.json for long-term behavioral profiling.
    """

    def __init__(self, storage_path=DB_FILE_PATH, change_threshold=0.18):
        self.storage_path = storage_path
        self.change_threshold = change_threshold

        self.ram_buffer = collections.deque(maxlen=100)  # Capped at 100 observation snapshots
        self.vector_index = []        # In-memory list of dicts: {"vector": [...], "metadata": {...}}
        self.window_seconds = 45.0    # 30-60 second window
        self.last_flush_time = time.time()
        self.prev_vector = None

        self.total_episodes_saved = 0
        self.last_similarity_score = 1.0
        self.backend = "FAISS (C++)" if FAISS_AVAILABLE else "Pure Python"

        self.faiss_index = None
        try:
            from vector_engine.quantized_index import QuantizedVectorIndex
            self.faiss_index = QuantizedVectorIndex(VECTOR_DIM)
            self.backend = "Quantized FAISS"
        except ImportError:
            if FAISS_AVAILABLE:
                self.faiss_index = faiss.IndexFlatIP(VECTOR_DIM)

        self._load_secondary_storage()

    def _rebuild_faiss_index(self):
        """Rebuilds the FAISS C++ Index from in-memory vectors."""
        if not self.faiss_index or not self.vector_index:
            return
            
        vectors_norm = [normalize_vector(entry["vector"]) for entry in self.vector_index]
        matrix = np.array(vectors_norm, dtype=np.float32)
        
        if hasattr(self.faiss_index, "add"):
            self.faiss_index.add(matrix)

    def _load_secondary_storage(self):
        """Loads persistent vectors from vector_store.json into RAM index and FAISS."""
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, "r") as f:
                    data = json.load(f)
                    self.vector_index = data.get("vectors", [])
                    self.total_episodes_saved = len(self.vector_index)
                    self._rebuild_faiss_index()
            except Exception as e:
                print(f"[VectorDB] Error loading {self.storage_path}: {e}")
                self.vector_index = []

    def _save_secondary_storage(self):
        """Persists all in-memory vectors to vector_store.json (Secondary Storage)."""
        try:
            with open(self.storage_path, "w") as f:
                json.dump({
                    "total_vectors": len(self.vector_index),
                    "last_updated": time.time(),
                    "backend": self.backend,
                    "vectors": self.vector_index
                }, f, indent=2)
        except Exception as e:
            print(f"[VectorDB] Error persisting to disk: {e}")

    def add_observation(self, obs_dict):
        """Adds a raw observation frame into the RAM primary buffer deque."""
        obs_dict["timestamp"] = time.time()
        self.ram_buffer.append(obs_dict)

    def evaluate_change_and_commit(self, current_vector, player_name="PLAYER_1", level=1):
        """
        Change Detector Pipeline:
        1. Compares current_vector to prev_vector (L2 norm drift).
        2. If significant change or time window elapsed, generates a Behavioral Episode.
        3. Commits to RAM VectorDB, FAISS index, and Secondary Disk Storage.
        """
        now = time.time()
        change_rate = 0.0

        if self.prev_vector is not None:
            change_rate = euclidean_distance(current_vector, self.prev_vector)
            if len(current_vector) == VECTOR_DIM:
                current_vector[-1] = min(change_rate, 1.0)

        is_significant_change = change_rate >= self.change_threshold
        time_elapsed = (now - self.last_flush_time) >= self.window_seconds

        if (is_significant_change or time_elapsed) and len(self.ram_buffer) > 5:
            metadata = {
                "player_name": player_name,
                "timestamp": now,
                "level": level,
                "sample_count": len(self.ram_buffer),
                "change_rate": round(change_rate, 4),
            }

            episode_entry = {
                "id": f"ep_{int(now * 1000)}",
                "vector": [round(float(v), 4) for v in current_vector],
                "metadata": metadata
            }

            self.vector_index.append(episode_entry)
            self.total_episodes_saved += 1

            if self.faiss_index is not None:
                v_norm = normalize_vector(episode_entry["vector"])
                v_arr = np.array([v_norm], dtype=np.float32)
                self.faiss_index.add(v_arr)

            self._unflushed_count = getattr(self, "_unflushed_count", 0) + 1
            if self._unflushed_count >= 5 or (now - self.last_flush_time) >= 30.0:
                self._save_secondary_storage()
                self._unflushed_count = 0

            self.prev_vector = list(current_vector)
            self.last_flush_time = now
            return True, change_rate

        if self.prev_vector is None:
            self.prev_vector = list(current_vector)

        return False, change_rate

    def flush(self):
        """Forces immediate disk persistence of all vectors."""
        self._save_secondary_storage()
        self._unflushed_count = 0

    def search_knn(self, query_vector, k=3):
        """
        Performs Cosine Similarity K-Nearest Neighbors (KNN) search.
        Uses FAISS (C++ IndexFlatIP) if available, otherwise pure Python.
        """
        if not self.vector_index or len(query_vector) != VECTOR_DIM:
            return []

        if self.faiss_index is not None and len(self.vector_index) > 0:
            q_norm = normalize_vector(query_vector)
            q_arr = np.array([q_norm], dtype=np.float32)
            actual_k = min(k, len(self.vector_index))
            
            if hasattr(self.faiss_index, "search_knn"):
                similarities, indices = self.faiss_index.search_knn(q_arr, k=actual_k)
            else:
                similarities, indices = self.faiss_index.search(q_arr, actual_k)

            results = []
            for sim, idx in zip(similarities[0], indices[0]):
                if 0 <= idx < len(self.vector_index):
                    results.append((float(sim), self.vector_index[idx]))

            if results:
                self.last_similarity_score = results[0][0]
            return results

        results = []
        for entry in self.vector_index:
            v = entry["vector"]
            sim = cosine_similarity(query_vector, v)
            results.append((sim, entry))

        results.sort(key=lambda x: x[0], reverse=True)
        top_k = results[:k]
        if top_k:
            self.last_similarity_score = top_k[0][0]
        return top_k

    def get_aggregated_profile(self):
        """
        Calculates long-term mean behavioral metrics across all stored vectors.
        """
        if not self.vector_index:
            return {name: 0.5 for name in VECTOR_FEATURE_NAMES}

        n = len(self.vector_index)
        sums = [0.0] * VECTOR_DIM
        for entry in self.vector_index:
            for i, val in enumerate(entry["vector"]):
                sums[i] += val

        return {name: round(sums[i] / n, 4) for i, name in enumerate(VECTOR_FEATURE_NAMES)}


class AsyncVectorDB:
    """
    Asynchronous Multi-threaded Vector DB Wrapper.
    Pushes observation and evaluation tasks to a background worker thread via Queue.
    Ensures 0ms blockage on main Pygame 60 FPS thread.
    """
    def __init__(self, storage_path=DB_FILE_PATH, change_threshold=0.18):
        self.db = VectorDB(storage_path, change_threshold)
        self.task_queue = queue.Queue()
        self.running = True
        self.worker_thread = threading.Thread(target=self._worker_loop, daemon=True)
        self.worker_thread.start()

        self.last_knn_results = []
        self.last_similarity_score = 1.0

    @property
    def ram_buffer(self):
        return self.db.ram_buffer

    @property
    def total_episodes_saved(self):
        return self.db.total_episodes_saved

    @property
    def backend(self):
        return self.db.backend

    def add_observation(self, obs_dict):
        try:
            self.task_queue.put_nowait(("ADD_OBS", obs_dict))
        except queue.Full:
            pass

    def evaluate_change_and_commit(self, current_vector, player_name="PLAYER_1", level=1):
        try:
            self.task_queue.put_nowait(("EVALUATE", current_vector, player_name, level))
        except queue.Full:
            pass

    def search_knn(self, query_vector, k=3):
        try:
            self.task_queue.put_nowait(("KNN_SEARCH", query_vector, k))
        except queue.Full:
            pass
        return self.last_knn_results

    def _worker_loop(self):
        while self.running:
            try:
                task = self.task_queue.get(timeout=0.05)
                cmd = task[0]
                if cmd == "ADD_OBS":
                    self.db.add_observation(task[1])
                elif cmd == "EVALUATE":
                    self.db.evaluate_change_and_commit(task[1], task[2], task[3])
                elif cmd == "KNN_SEARCH":
                    res = self.db.search_knn(task[1], task[2])
                    self.last_knn_results = res
                    self.last_similarity_score = self.db.last_similarity_score
                self.task_queue.task_done()
            except queue.Empty:
                continue
            except Exception as e:
                print(f"[AsyncVectorDB] Worker exception: {e}")

    def flush(self):
        self.db.flush()
