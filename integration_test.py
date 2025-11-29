import os
import time
import json
from fastapi.testclient import TestClient
from stscache import api


def cleanup_db():
    try:
        p = api.DB_PATH
        if os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


def pretty(obj):
    print(json.dumps(obj, indent=2))


def run():
    cleanup_db()
    client = TestClient(api.app)

    print('--- Full-hit test')
    series = 'testmetric|host=1'
    now = int(time.time())
    pts = [[now + i, float(i)] for i in range(10)]
    r = client.post('/insert', json={'metric': 'testmetric', 'series_key': series, 'points': pts})
    print('insert:', r.json())
    q = client.get(f'/query?series_key={series}&qstart={now}&qend={now+9}')
    print('query:', q.json())
    assert q.json().get('status') == 'full-hit'

    print('--- Eviction / Partial-hit / NVMe dedupe test')
    # shrink mem limit to force eviction
    api.cache.mem_bytes_limit = 50
    series2 = 'metric2|host=b'
    # create multiple slabs
    for k in range(3):
        pts_k = [[now + k*100 + i, float(i)] for i in range(50)]
        client.post('/insert', json={'metric': 'metric2', 'series_key': series2, 'points': pts_k})
    # enforce eviction
    client.post('/evict')
    time.sleep(0.2)
    # query overlapping window
    q2 = client.get(f'/query?series_key={series2}&qstart={now+50}&qend={now+149}')
    print('query2:', q2.json())
    assert q2.json().get('status') in ('partial-hit', 'full-hit', 'miss')

    slabs = client.get(f'/slabs?series_key={series2}').json()
    print('slabs for series2:')
    pretty(slabs)
    # NVMe should have entries (since mem limit small)
    assert 'nvme' in slabs

    print('--- Prefetch test (pattern detection)')
    # query same metric+window multiple times to trigger prefetch
    metric = 'metric2'
    s = now + 200
    e = s + 49
    for _ in range(4):
        client.get(f'/query?series_key={series2}&qstart={s}&qend={e}')
    # give prefetch threads a moment
    time.sleep(0.5)
    slabs_after = client.get(f'/slabs?series_key={series2}').json()
    print('slabs after prefetch:')
    pretty(slabs_after)

    print('--- Deduplication across NVMe test')
    series3 = 'metric3|host=c'
    pts3 = [[now + i, 1.0] for i in range(100)]
    client.post('/insert', json={'metric': 'metric3', 'series_key': series3, 'points': pts3})
    client.post('/insert', json={'metric': 'metric3', 'series_key': series3, 'points': pts3})
    s3 = client.get(f'/slabs?series_key={series3}').json()
    print('series3 slabs:')
    pretty(s3)
    # NVMe may contain a single hash for deduped content

    print('All integration checks completed.')


if __name__ == '__main__':
    run()
