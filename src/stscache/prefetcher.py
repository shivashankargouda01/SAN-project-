import threading
import time
from collections import defaultdict, deque
from typing import Callable


class Prefetcher:
    """Detects recurring query patterns and invokes a prefetch callback.

    Pattern key: (metric, window_seconds)
    If a pattern occurs >= threshold times within a sliding window, prefetch the next window.
    """

    def __init__(self, prefetch_cb: Callable[[str, int, int], None], threshold=3, window=60):
        self.prefetch_cb = prefetch_cb
        self.threshold = threshold
        self.window = window
        self._patterns = defaultdict(deque)
        self._lock = threading.Lock()

    def observe(self, metric: str, qstart: int, qend: int):
        now = int(time.time())
        wnd = qend - qstart
        key = (metric, wnd)
        with self._lock:
            dq = self._patterns[key]
            dq.append(now)
            # drop old
            while dq and dq[0] < now - self.window:
                dq.popleft()
            if len(dq) >= self.threshold:
                # predict next window as [qend+1, qend+wnd]
                next_start = qend + 1
                next_end = qend + wnd
                # schedule prefetch asynchronously
                threading.Thread(target=self._do_prefetch, args=(metric, next_start, next_end), daemon=True).start()

    def _do_prefetch(self, metric, start, end):
        try:
            self.prefetch_cb(metric, start, end)
        except Exception:
            pass
