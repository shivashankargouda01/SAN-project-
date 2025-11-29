from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Any
import time
import hashlib
import pickle


@dataclass
class Point:
    ts: int
    value: float


@dataclass
class SemanticMeta:
    metric: str
    tags: Dict[str, str] = field(default_factory=dict)


@dataclass
class SemanticSeries:
    series_key: str  # unique identifier e.g. metric|sorted_tags
    meta: SemanticMeta


class Slab:
    """A slab holds ordered points for a semantic series over a time range."""

    def __init__(self, slab_id: str, series_key: str):
        self.slab_id = slab_id
        self.series_key = series_key
        self.points: List[Point] = []
        self.start: int = 0
        self.end: int = 0
        self.hits: int = 0
        self.last_access: float = time.time()

    def add_point(self, ts: int, value: float):
        # dedup by timestamp+value: avoid duplicates
        if self.points and self.points[-1].ts == ts and self.points[-1].value == value:
            return False
        p = Point(ts=ts, value=value)
        # keep time-ordered; append assumed
        self.points.append(p)
        if not self.start or ts < self.start:
            self.start = ts
        if not self.end or ts > self.end:
            self.end = ts
        return True

    def points_in_range(self, start: int, end: int):
        return [p for p in self.points if start <= p.ts <= end]

    def compact(self):
        """Compact slab by keeping one value per timestamp and sorting points."""
        if not self.points:
            return
        uniq = {}
        for p in self.points:
            uniq[p.ts] = p.value
        pts = [Point(ts=ts, value=uniq[ts]) for ts in sorted(uniq.keys())]
        self.points = pts
        self.start = pts[0].ts
        self.end = pts[-1].ts

    def size_bytes(self) -> int:
        # approximate size
        return len(self.points) * 32

    def touch(self):
        self.hits += 1
        self.last_access = time.time()

    def serialize(self) -> bytes:
        return pickle.dumps(self)

    @staticmethod
    def deserialize(b: bytes) -> "Slab":
        return pickle.loads(b)

    def content_hash(self) -> str:
        m = hashlib.sha1()
        for p in self.points:
            m.update(f"{p.ts}:{p.value};".encode())
        return m.hexdigest()
