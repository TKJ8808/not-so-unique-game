# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-18ab7e1d347af68f6e30
import operator
from typing import Callable, Any, Generator, Dict, Tuple

class FilterStream:
    """
    Predicate-based real-time filtering stream.
    Supports chainable .pipe(predicate) method.
    """
    def __init__(self):
        self.predicates = []

    def pipe(self, predicate: Callable[[Any], bool]):
        """Chain a predicate."""
        self.predicates.append(predicate)
        return self

    @staticmethod
    def by_dimension(dim_idx: int, op: str, threshold: float) -> Callable:
        ops = {
            '>': operator.gt,
            '<': operator.lt,
            '>=': operator.ge,
            '<=': operator.le,
            '==': operator.eq,
            '!=': operator.ne
        }
        cmp_op = ops[op]
        def predicate(item):
            vec = item.get("vector", item) if isinstance(item, dict) else item
            if dim_idx < len(vec):
                return cmp_op(vec[dim_idx], threshold)
            return False
        return predicate

    @staticmethod
    def by_time_range(start: float, end: float) -> Callable:
        def predicate(item):
            if isinstance(item, dict) and "timestamp" in item:
                return start <= item["timestamp"] <= end
            return False
        return predicate

    @staticmethod
    def by_cluster(cluster_fn: Callable, cluster_id: Any) -> Callable:
        def predicate(item):
            vec = item.get("vector", item) if isinstance(item, dict) else item
            return cluster_fn(vec) == cluster_id
        return predicate

    def apply(self, data) -> Generator[Any, None, None]:
        """Generator yielding matching vectors."""
        for item in data:
            if all(p(item) for p in self.predicates):
                yield item.get("vector", item) if isinstance(item, dict) else item

    def apply_with_metadata(self, data, metadata_list) -> Generator[Tuple[Any, Dict], None, None]:
        """Generator yielding (vector, meta) tuples."""
        for item, meta in zip(data, metadata_list):
            if all(p(item) for p in self.predicates):
                yield item, meta
