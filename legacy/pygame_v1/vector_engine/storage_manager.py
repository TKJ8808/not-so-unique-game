# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-baa1702b10aea07a5389
import collections
import queue
import threading
import time
import json
import os
import numpy as np
from typing import List, Dict, Any

class StorageManager:
    """
    Dual-tier threaded storage manager.
    Primary: RAM deque(maxlen=200)
    Secondary: JSON file on disk
    Background workers handle commit and index rebuilding.
    """
    def __init__(self, filepath: str = "vector_store.json", d: int = 30):
        self.filepath = filepath
        self.d = d
        self.primary = collections.deque(maxlen=200)
        self.secondary = []
        
        self.queue = queue.Queue()
        self.lock = threading.Lock()
        
        self.drift_threshold_l2 = 0.18
        self.drift_threshold_time = 45.0
        
        self.last_commit_time = time.time()
        self.last_index_time = time.time()
        
        self._load_from_disk()
        
        self.running = True
        self.commit_thread = threading.Thread(target=self._commit_worker, daemon=True)
        self.index_thread = threading.Thread(target=self._index_worker, daemon=True)
        self.commit_thread.start()
        self.index_thread.start()

    def _load_from_disk(self):
        if os.path.exists(self.filepath):
            with open(self.filepath, 'r', encoding='utf-8') as f:
                try:
                    data = json.load(f)
                    self.secondary = data.get("vectors", [])
                except Exception:
                    self.secondary = []

    def _save_to_disk(self):
        with self.lock:
            with open(self.filepath, 'w', encoding='utf-8') as f:
                json.dump({"vectors": self.secondary}, f)

    def push(self, vector: np.ndarray, metadata: Dict[Any, Any] = None):
        """Non-blocking, enqueues to workers."""
        vec_list = vector.tolist() if isinstance(vector, np.ndarray) else vector
        item = {"vector": vec_list, "metadata": metadata or {}, "timestamp": time.time()}
        
        with self.lock:
            self.primary.append(item)
            
        self.queue.put(item)

    def _commit_worker(self):
        buffer = []
        last_vec = None
        while self.running:
            try:
                item = self.queue.get(timeout=1.0)
                buffer.append(item)
                
                vec = np.array(item["vector"])
                
                drift_l2 = 0
                if last_vec is not None:
                    drift_l2 = np.linalg.norm(vec - last_vec)
                last_vec = vec
                
                time_elapsed = time.time() - self.last_commit_time
                
                if drift_l2 >= self.drift_threshold_l2 or time_elapsed >= self.drift_threshold_time:
                    with self.lock:
                        self.secondary.extend(buffer)
                        buffer = []
                    self._save_to_disk()
                    self.last_commit_time = time.time()
                    
            except queue.Empty:
                if buffer and (time.time() - self.last_commit_time) >= self.drift_threshold_time:
                    with self.lock:
                        self.secondary.extend(buffer)
                        buffer = []
                    self._save_to_disk()
                    self.last_commit_time = time.time()

    def _index_worker(self):
        while self.running:
            time.sleep(5.0)
            if (time.time() - self.last_index_time) >= 60.0:
                self.last_index_time = time.time()

    def get_recent(self, n: int) -> List[Dict]:
        """Get recent vectors from primary RAM."""
        with self.lock:
            recent = list(self.primary)[-n:]
        return recent

    def get_all(self) -> np.ndarray:
        """Merge primary and secondary as numpy array."""
        with self.lock:
            all_vecs = []
            for item in self.secondary:
                all_vecs.append(item["vector"])
            for item in self.primary:
                all_vecs.append(item["vector"])
            
            if not all_vecs:
                return np.array([]).reshape(0, self.d)
            return np.array(all_vecs)

    def flush_to_disk(self):
        """Force commit."""
        buffer = []
        while not self.queue.empty():
            try:
                buffer.append(self.queue.get_nowait())
            except queue.Empty:
                break
        with self.lock:
            self.secondary.extend(buffer)
        self._save_to_disk()
        self.last_commit_time = time.time()

    def stats(self) -> Dict[str, Any]:
        """Returns counts, sizes, latencies."""
        with self.lock:
            return {
                "primary_count": len(self.primary),
                "secondary_count": len(self.secondary),
                "last_commit": time.time() - self.last_commit_time
            }
            
    def shutdown(self):
        self.running = False
        self.commit_thread.join()
        self.index_thread.join()
