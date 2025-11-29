import time
from stscache import STsCache


def demo():
    c = STsCache(nvme_db_path=r"d:/SAN 1/.stscache/nvme.db", mem_bytes_limit=20000)
    series = "cpu|host=web01"
    # insert some points
    now = int(time.time())
    pts = [(now + i, float(i % 100)) for i in range(200)]
    c.insert("cpu", series, pts)

    # query a window
    res = c.query(series, now, now + 199)
    print("Query status:", res["status"], "points:", len(res["points"]))


if __name__ == "__main__":
    demo()
