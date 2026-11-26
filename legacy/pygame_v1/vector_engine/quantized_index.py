# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-6db6759d89c1fa0d327a
import threading
import numpy as np
import logging
import os

try:
    import faiss
    HAS_FAISS = True
except ImportError:
    HAS_FAISS = False
    logging.warning("faiss is not installed. Using fallback numpy cosine similarity for QuantizedVectorIndex.")

class QuantizedVectorIndex:
    """
    FAISS IndexIVFPQ with Product Quantization.
    d=30 dimensions, m=10 subquantizers, nbits=8, nlist=16 Voronoi cells.
    Auto-trains and auto-upgrades from IndexFlatIP when vectors exceed 500.
    """
    def __init__(self, d: int = 30, m: int = 10, nbits: int = 8, nlist: int = 16):
        self.d = d
        self.m = m
        self.nbits = nbits
        self.nlist = nlist
        self.lock = threading.Lock()
        
        self.is_trained = False
        self.threshold = 10000
        
        self.vectors = [] # Fallback / Pre-training storage
        
        if HAS_FAISS:
            self.flat_index = faiss.IndexFlatIP(self.d)
            quantizer = faiss.IndexFlatL2(self.d)
            self.pq_index = faiss.IndexIVFPQ(quantizer, self.d, self.nlist, self.m, self.nbits)
            self.index = self.flat_index
        else:
            self.index = None

    def add(self, vectors: np.ndarray):
        """Add vectors to the index. Auto-trains if conditions are met."""
        if len(vectors.shape) == 1:
            vectors = np.expand_dims(vectors, axis=0)
        
        vectors = vectors.astype(np.float32)
        
        with self.lock:
            if not HAS_FAISS:
                self.vectors.append(vectors)
                return

            if not self.is_trained:
                self.flat_index.add(vectors)
                if self.flat_index.ntotal >= self.threshold:
                    self._train()
            else:
                self.pq_index.add(vectors)

    def _train(self):
        """Train the PQ index using the data in the flat index."""
        if not HAS_FAISS or self.is_trained:
            return
        
        ntotal = self.flat_index.ntotal
        if ntotal == 0:
            return
            
        vectors = self.flat_index.reconstruct_n(0, ntotal)
        self.pq_index.train(vectors)
        self.pq_index.add(vectors)
        self.index = self.pq_index
        self.is_trained = True
        self.flat_index.reset()

    def search_knn(self, query: np.ndarray, k: int = 5, nprobe: int = 4):
        """Search for the k nearest neighbors of the query."""
        if len(query.shape) == 1:
            query = np.expand_dims(query, axis=0)
        
        query = query.astype(np.float32)
        
        with self.lock:
            if not HAS_FAISS:
                if not self.vectors:
                    return np.array([]), np.array([])
                all_vecs = np.vstack(self.vectors)
                norms_q = np.linalg.norm(query, axis=1, keepdims=True)
                norms_v = np.linalg.norm(all_vecs, axis=1, keepdims=True)
                norms_q[norms_q == 0] = 1e-10
                norms_v[norms_v == 0] = 1e-10
                
                sim = np.dot(query / norms_q, (all_vecs / norms_v).T)
                
                indices = np.argsort(-sim, axis=1)[:, :k]
                distances = np.take_along_axis(sim, indices, axis=1)
                return distances, indices

            if self.is_trained:
                self.pq_index.nprobe = nprobe
            
            distances, indices = self.index.search(query, k)
            return distances, indices

    def save(self, filepath: str):
        """Save the index to disk."""
        if not HAS_FAISS:
            return
        with self.lock:
            faiss.write_index(self.index, filepath)

    def load(self, filepath: str):
        """Load the index from disk."""
        if not HAS_FAISS or not os.path.exists(filepath):
            return
        with self.lock:
            self.index = faiss.read_index(filepath)
            if isinstance(self.index, faiss.IndexIVFPQ):
                self.pq_index = self.index
                self.is_trained = True
            elif isinstance(self.index, faiss.IndexFlatIP):
                self.flat_index = self.index
                self.is_trained = False
