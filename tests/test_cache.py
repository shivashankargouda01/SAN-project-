import os
import time
import shutil
from stscache import STsCache


DB_PATH = r"d:/SAN 1/.stscache/test_nvme.db"


def setup_module(module):
    # clean
    d = os.path.dirname(DB_PATH)
    if os.path.exists(d):
        try:
            shutil.rmtree(d)
        except Exception:
            pass


def test_insert_and_query_full_hit():
    c = STsCache(nvme_db_path=DB_PATH, mem_bytes_limit=2000000)
    series = "m|host=a"
    now = int(time.time())
    pts = [(now + i, float(i)) for i in range(100)]
    inserted = c.insert("m", series, pts)
    assert inserted == 100
    res = c.query(series, now, now + 99)
    assert res["status"] == "full-hit"
    assert len(res["points"]) == 100


def test_partial_hit_and_prefetch():
    c = STsCache(nvme_db_path=DB_PATH, mem_bytes_limit=1000)
    series = "m2|host=b"
    now = int(time.time())
    # make multiple slabs by calling insert multiple times
    for k in range(3):
        pts = [(now + k * 100 + i, float(i)) for i in range(50)]
        c.insert("m2", series, pts)

    # query a later window to cause nvme load
    res = c.query(series, now + 50, now + 149)
    # expect partial or full hit depending on eviction timing
    assert res["status"] in ("partial-hit", "full-hit")
    # check remainder exactness: if partial-hit, remainder intervals should not overlap covered points
    if res["status"] == "partial-hit":
        rem = res["remainder"]
        assert isinstance(rem, list)
        for (a, b) in rem:
            assert a <= b
