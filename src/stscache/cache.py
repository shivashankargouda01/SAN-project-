import threading
import time
import uuid
from typing import List, Tuple, Dict, Any
from .models import Slab, SemanticMeta, SemanticSeries
from .storage import MemoryStore, NVMeStore
from .index import SemanticIndex
from .prefetcher import Prefetcher
from .deduper import ResultDeduper


class STsCache:
    """Main cache class implementing a simplified STsCache with the requested features.

    This is a single-process prototype suitable for unit testing and demonstration.
    """

    def __init__(self, nvme_db_path: str, mem_bytes_limit: int = 1_000_000):
        self.mem = MemoryStore()
        self.nvme = NVMeStore(nvme_db_path)
        self.index = SemanticIndex()
        self.lock = threading.Lock()
        self.mem_bytes_limit = mem_bytes_limit
        self.result_deduper = ResultDeduper()
        # prefetcher: callback will call self.prefetch
        self.prefetcher = Prefetcher(self._prefetch_callback)

    def _make_slab_id(self) -> str:
        return str(uuid.uuid4())

    def insert(self, metric: str, series_key: str, points: List[Tuple[int, float]]):
        """Insert points into slabs. For simplicity: all points go into a single slab per series per insert.
        Deduplicate on insertion and do lazy compaction if slab grows large.
        """
        with self.lock:
            # try to find an in-memory slab for this series with contiguous time; else create
            slab = None
            # find latest slab in memory
            for s in self.mem.all_slabs()[::-1]:
                if s.series_key == series_key:
                    slab = s
                    break
            if slab is None:
                slab_id = self._make_slab_id()
                slab = Slab(slab_id=slab_id, series_key=series_key)
                self.mem.put(slab)
                # index
                self.index.add_slab(metric, series_key, 0, 0, slab.slab_id)

            inserted = 0
            for ts, v in points:
                if slab.add_point(ts, v):
                    inserted += 1

            # compute content hash for dedup across NVMe: temporarily compact points to compute hash
            temp_slab = Slab(slab_id="tmp", series_key=series_key)
            for p in slab.points:
                temp_slab.add_point(p.ts, p.value)
            h = temp_slab.content_hash()
            # check NVMe for existing slab with same hash
            nvme_list = self.nvme.list_slabs_for_series(series_key)
            for sid, sstart, send, shash in nvme_list:
                if shash == h:
                    # content already on NVMe; prefer to remove in-memory duplicate and reference NVMe slab
                    self.mem.delete(slab.slab_id)
                    # create a lightweight pointer by updating index to point to NVMe slab id
                    self.index.remove_slab(series_key, slab.slab_id)
                    self.index.add_slab(metric, series_key, sstart, send, sid)
                    return inserted

            # update index times
            self.index.remove_slab(series_key, slab.slab_id)
            self.index.add_slab(metric, series_key, slab.start, slab.end, slab.slab_id)

            # lazy compaction: if too many duplicates or size > threshold, run compact
            if len(slab.points) > 1000:
                # run compaction async to avoid blocking the inserter
                threading.Thread(target=self._compact_slab, args=(slab,), daemon=True).start()

            # enforce memory limit
            self._enforce_mem_limit()

            return inserted

    def _compact_slab(self, slab: Slab):
        slab.compact()
        # update index with new bounds
        self.index.remove_slab(slab.series_key, slab.slab_id)
        metric = slab.series_key.split('|')[0]
        self.index.add_slab(metric, slab.series_key, slab.start, slab.end, slab.slab_id)

        # if very large after compaction, flush to NVMe to free memory
        if slab.size_bytes() > self.mem_bytes_limit // 2:
            self.nvme.put(slab)
            self.mem.delete(slab.slab_id)

    def _enforce_mem_limit(self):
        cur = sum(s.size_bytes() for s in self.mem.all_slabs())
        if cur <= self.mem_bytes_limit:
            return
        # compute simple value score: hits / age * size; evict lowest
        slabs = self.mem.all_slabs()
        scored = []
        now = time.time()
        for s in slabs:
            age = max(1.0, now - s.last_access)
            # semantic value heuristic: (hits + 1) * span / (age * size)
            span = max(1, s.end - s.start + 1)
            score = (s.hits + 1) * span / (age * max(1, s.size_bytes()))
            scored.append((score, s))
        # evict lowest score first
        scored.sort(key=lambda x: x[0])
        for score, s in scored:
            self.nvme.put(s)
            self.mem.delete(s.slab_id)
            cur = sum(x.size_bytes() for x in self.mem.all_slabs())
            if cur <= self.mem_bytes_limit:
                break

    def query(self, series_key: str, qstart: int, qend: int):
        """Query across slabs. Implements trimming: probe (cached) and remainder to fetch from NVMe or caller downstream.
        Returns dict: {"points": [...], "status": "full-hit"/"partial-hit"/"miss", "remainder": (start,end) or None}
        """
        # observe for prefetch patterns (metric guessed from series_key prefix)
        metric = series_key.split('|')[0]
        self.prefetcher.observe(metric, qstart, qend)

        slabs_info = self.index.find_slabs(series_key, qstart, qend)
        if not slabs_info:
            return {"points": [], "status": "miss", "remainder": [(qstart, qend)]}

        points = []
        covered_ranges = []
        for start, end, slab_id in slabs_info:
            slab = self.mem.get(slab_id)
            if not slab:
                slab = self.nvme.get(slab_id)
                # if we used it, warm memory
                if slab:
                    self.mem.put(slab)
            if not slab:
                continue
            slab.touch()
            # collect overlapping points
            for p in slab.points:
                if qstart <= p.ts <= qend:
                    points.append((p.ts, p.value))
            # track covered ranges for exact remainder
            covered_ranges.append((max(start, qstart), min(end, qend)))
        # merge covered ranges and compute exact uncovered intervals
        covered = self._merge_ranges(covered_ranges)
        remainder = self._compute_remainder(qstart, qend, covered)
        status = "full-hit" if not remainder else ("partial-hit" if points else "miss")

        # lightweight dedupe of returned results
        deduped = self.result_deduper.dedupe(tuple(sorted(points)))

        return {"points": list(deduped), "status": status, "remainder": remainder}

    def _merge_ranges(self, ranges):
        if not ranges:
            return []
        rs = sorted(ranges, key=lambda x: x[0])
        merged = [list(rs[0])]
        for s, e in rs[1:]:
            last = merged[-1]
            if s <= last[1] + 1:
                last[1] = max(last[1], e)
            else:
                merged.append([s, e])
        return [(a, b) for a, b in merged]

    def _compute_remainder(self, qstart, qend, covered_ranges):
        # covered_ranges are disjoint sorted intervals
        if not covered_ranges:
            return [(qstart, qend)]
        rem = []
        cur = qstart
        for s, e in covered_ranges:
            if cur < s:
                rem.append((cur, s - 1))
            cur = e + 1
        if cur <= qend:
            rem.append((cur, qend))
        return rem

    def _prefetch_callback(self, metric: str, start: int, end: int):
        # find series for metric and load relevant slabs for predicted window
        series_set = self.index.metric_map.get(metric, [])
        for series_key in series_set:
            slabs = self.index.find_slabs(series_key, start, end)
            for sstart, send, slab_id in slabs:
                slab = self.mem.get(slab_id)
                if not slab:
                    slab = self.nvme.get(slab_id)
                    if slab:
                        self.mem.put(slab)

    def prefetch(self, metric: str, start: int, end: int):
        # public method to trigger prefetch
        self._prefetch_callback(metric, start, end)
