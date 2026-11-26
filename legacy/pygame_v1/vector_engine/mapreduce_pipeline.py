# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ad0ada1d460ea1f7e980
import concurrent.futures
import numpy as np
from typing import Callable, Any, List

class MapReducePipeline:
    """
    Parallel batch processing pipeline using ThreadPoolExecutor.
    """
    def __init__(self, n_workers: int = 4, chunk_size: int = 256):
        self.n_workers = n_workers
        self.chunk_size = chunk_size

    def _chunk_data(self, data: List[Any]) -> List[List[Any]]:
        if not data:
            return []
        return [data[i:i + self.chunk_size] for i in range(0, len(data), self.chunk_size)]

    def map_reduce(self, data: List[Any], map_fn: Callable, reduce_fn: Callable) -> Any:
        """Generic MapReduce."""
        chunks = self._chunk_data(data)
        if not chunks:
            return reduce_fn([])

        map_results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=self.n_workers) as executor:
            futures = [executor.submit(map_fn, chunk) for chunk in chunks]
            for future in concurrent.futures.as_completed(futures):
                try:
                    res = future.result()
                    map_results.append(res)
                except Exception:
                    pass
        
        return reduce_fn(map_results)

    def parallel_knn(self, queries: np.ndarray, index, k: int) -> tuple:
        """Batch KNN across chunks."""
        def map_knn(chunk):
            return index.search_knn(chunk, k)
            
        def reduce_knn(results):
            if not results:
                return np.array([]), np.array([])
            all_dist = np.vstack([res[0] for res in results if len(res[0]) > 0])
            all_idx = np.vstack([res[1] for res in results if len(res[1]) > 0])
            return all_dist, all_idx
            
        return self.map_reduce(list(queries), map_knn, reduce_knn)

    def parallel_aggregate(self, vectors: np.ndarray, agg_fn: Callable) -> Any:
        """Parallel stats computation."""
        def map_agg(chunk):
            return agg_fn(np.array(chunk))
            
        def reduce_agg(results):
            return agg_fn(np.array(results))
            
        return self.map_reduce(list(vectors), map_agg, reduce_agg)
