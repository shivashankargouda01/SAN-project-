from typing import Dict, List, Tuple
import bisect


class SemanticIndex:
    """A lightweight semantic index: maps series_key -> sorted list of (start, end, slab_id)
    plus a simple graph of metric neighbors.
    """

    def __init__(self):
        # series_key -> list of tuples sorted by start
        self._time_index: Dict[str, List[Tuple[int, int, str]]] = {}
        # metric -> set(series_key)
        self.metric_map: Dict[str, set] = {}
        # graph neighbors: metric -> set(metrics)
        self.graph: Dict[str, set] = {}

    def add_slab(self, metric: str, series_key: str, start: int, end: int, slab_id: str):
        lst = self._time_index.setdefault(series_key, [])
        # insert keeping sorted by start
        bisect.insort(lst, (start, end, slab_id))
        self.metric_map.setdefault(metric, set()).add(series_key)

    def remove_slab(self, series_key: str, slab_id: str):
        lst = self._time_index.get(series_key)
        if not lst:
            return
        self._time_index[series_key] = [t for t in lst if t[2] != slab_id]

    def find_slabs(self, series_key: str, qstart: int, qend: int) -> List[Tuple[int, int, str]]:
        # return slabs overlapping [qstart,qend]
        lst = self._time_index.get(series_key, [])
        out = [t for t in lst if not (t[1] < qstart or t[0] > qend)]
        return out

    def add_graph_edge(self, metric_a: str, metric_b: str):
        self.graph.setdefault(metric_a, set()).add(metric_b)
        self.graph.setdefault(metric_b, set()).add(metric_a)

    def neighbors(self, metric: str):
        return list(self.graph.get(metric, []))
