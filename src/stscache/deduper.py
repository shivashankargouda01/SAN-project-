from typing import Dict
import hashlib


class ResultDeduper:
    """Deduplicates identical result payloads by hashing and reusing references.
    It's lightweight: stores hash -> payload and returns same object for identical results.
    """

    def __init__(self):
        self._store: Dict[str, object] = {}

    def dedupe(self, payload) -> object:
        h = hashlib.sha1(repr(payload).encode()).hexdigest()
        if h in self._store:
            return self._store[h]
        self._store[h] = payload
        return payload
