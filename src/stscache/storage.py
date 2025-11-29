import sqlite3
import threading
import time
from typing import Optional
from .models import Slab
import os


class NVMeStore:
    """Simple sqlite-backed store to simulate NVMe SSD backing."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.Lock()
        self._init()

    def _init(self):
        with self._lock:
            c = self._conn.cursor()
            c.execute(
                """
                CREATE TABLE IF NOT EXISTS slabs (
                    slab_id TEXT PRIMARY KEY,
                    series_key TEXT,
                    start_ts INTEGER,
                    end_ts INTEGER,
                    blob BLOB,
                    hash TEXT
                )
                """
            )
            self._conn.commit()

    def put(self, slab: Slab):
        data = slab.serialize()
        with self._lock:
            c = self._conn.cursor()
            c.execute(
                "REPLACE INTO slabs(slab_id, series_key, start_ts, end_ts, blob, hash) VALUES (?, ?, ?, ?, ?, ?)",
                (slab.slab_id, slab.series_key, slab.start, slab.end, data, slab.content_hash()),
            )
            self._conn.commit()

    def get(self, slab_id: str) -> Optional[Slab]:
        with self._lock:
            c = self._conn.cursor()
            c.execute("SELECT blob FROM slabs WHERE slab_id=?", (slab_id,))
            r = c.fetchone()
            if not r:
                return None
            return Slab.deserialize(r[0])

    def delete(self, slab_id: str):
        with self._lock:
            c = self._conn.cursor()
            c.execute("DELETE FROM slabs WHERE slab_id=?", (slab_id,))
            self._conn.commit()

    def list_slabs_for_series(self, series_key: str):
        with self._lock:
            c = self._conn.cursor()
            c.execute("SELECT slab_id, start_ts, end_ts, hash FROM slabs WHERE series_key=? ORDER BY start_ts", (series_key,))
            return c.fetchall()


class MemoryStore:
    def __init__(self):
        self.slabs = {}
        self.lock = threading.Lock()

    def put(self, slab: Slab):
        with self.lock:
            self.slabs[slab.slab_id] = slab

    def get(self, slab_id: str) -> Optional[Slab]:
        with self.lock:
            return self.slabs.get(slab_id)

    def delete(self, slab_id: str):
        with self.lock:
            if slab_id in self.slabs:
                del self.slabs[slab_id]

    def all_slabs(self):
        with self.lock:
            return list(self.slabs.values())
