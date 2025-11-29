from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from typing import List, Tuple, Dict
import hashlib
import secrets
import os

from .cache import STsCache
from .storage import NVMeStore


DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), ".stscache", "nvme_api.db")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

# single global cache instance for the API
cache = STsCache(nvme_db_path=DB_PATH, mem_bytes_limit=200000)

app = FastAPI()

# mount frontend static folder
frontend_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "frontend")
frontend_dir = os.path.normpath(frontend_dir)
if os.path.isdir(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")


class InsertPayload(BaseModel):
    metric: str
    series_key: str
    points: List[Tuple[int, float]]


class PrefetchPayload(BaseModel):
    metric: str
    start: int
    end: int


@app.get("/", response_class=HTMLResponse)
def index():
    # try to serve index.html from frontend dir
    idx = os.path.join(os.path.dirname(os.path.dirname(__file__)), "..", "frontend", "index.html")
    idx = os.path.normpath(idx)
    if os.path.exists(idx):
        return FileResponse(idx, media_type="text/html")
    return HTMLResponse("<html><body><h1>STsCache API</h1></body></html>")


@app.post("/insert")
def insert(p: InsertPayload):
    inserted = cache.insert(p.metric, p.series_key, p.points)
    return {"inserted": inserted}


@app.get("/query")
def query(series_key: str, qstart: int, qend: int):
    res = cache.query(series_key, qstart, qend)
    return JSONResponse(res)


@app.post("/prefetch")
def prefetch(p: PrefetchPayload):
    cache.prefetch(p.metric, p.start, p.end)
    return {"prefetched": True}


@app.get("/slabs")
def slabs(series_key: str = None):
    # list slabs in memory and NVMe for a series
    mem = cache.mem.all_slabs()
    out = {"memory": [], "nvme": []}
    for s in mem:
        if not series_key or s.series_key == series_key:
            out["memory"].append({"slab_id": s.slab_id, "series_key": s.series_key, "start": s.start, "end": s.end, "points": len(s.points)})
    if series_key:
        nv = cache.nvme.list_slabs_for_series(series_key)
        for sid, sstart, send, shash in nv:
            out["nvme"].append({"slab_id": sid, "start": sstart, "end": send, "hash": shash})
    return out


@app.get("/status")
def status():
    mem = cache.mem.all_slabs()
    num_mem = len(mem)
    num_nvme = None
    return {"mem_slabs": num_mem, "mem_bytes_limit": cache.mem_bytes_limit}


@app.post("/evict")
def evict():
    cache._enforce_mem_limit()
    return {"evicted": True}


@app.post("/set_mem_limit")
async def set_mem_limit(request: Request, limit: int = None):
    # Accept either query param ?limit= or JSON body {"limit": n} or raw number
    try:
        if limit is None:
            try:
                body = await request.json()
            except Exception:
                body = None
            if isinstance(body, dict) and 'limit' in body:
                limit = int(body['limit'])
            elif isinstance(body, int):
                limit = int(body)
            else:
                raise ValueError('limit not provided')
        cache.mem_bytes_limit = int(limit)
        return {"mem_bytes_limit": cache.mem_bytes_limit}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/reset")
def reset():
    # clear memory store and remove nvme DB
    try:
        # clear memory
        for s in list(cache.mem.slabs.keys()):
            cache.mem.delete(s)
    except Exception:
        pass
    # remove nvme file
    try:
        if os.path.exists(DB_PATH):
            os.remove(DB_PATH)
        # re-init NVMe store
        cache.nvme = NVMeStore(DB_PATH)
    except Exception:
        pass
    return {"reset": True}


# Simple in-memory auth for demo purposes
users: Dict[str, str] = {}  # username -> password_hash
tokens: Dict[str, str] = {}  # token -> username


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def _get_username_from_token(auth_header: str):
    if not auth_header:
        return None
    if auth_header.lower().startswith('bearer '):
        token = auth_header.split(' ', 1)[1]
    else:
        token = auth_header
    return tokens.get(token)


@app.post('/signup')
async def signup(payload: dict):
    username = payload.get('username')
    password = payload.get('password')
    if not username or not password:
        raise HTTPException(status_code=400, detail='username and password required')
    if username in users:
        raise HTTPException(status_code=400, detail='user exists')
    users[username] = _hash_password(password)
    return {'ok': True}


@app.post('/login')
async def login(payload: dict):
    username = payload.get('username')
    password = payload.get('password')
    if not username or not password:
        raise HTTPException(status_code=400, detail='username and password required')
    ph = users.get(username)
    if not ph or ph != _hash_password(password):
        raise HTTPException(status_code=401, detail='invalid credentials')
    token = secrets.token_urlsafe(32)
    tokens[token] = username
    return {'token': token}


@app.post('/logout')
async def logout(request: Request):
    auth = request.headers.get('authorization')
    if not auth:
        return {'ok': True}
    if auth.lower().startswith('bearer '):
        token = auth.split(' ', 1)[1]
    else:
        token = auth
    tokens.pop(token, None)
    return {'ok': True}


@app.get('/me')
async def me(request: Request):
    auth = request.headers.get('authorization')
    user = _get_username_from_token(auth)
    if not user:
        raise HTTPException(status_code=401, detail='unauth')
    return {'username': user}


# Serve auth pages (landing, signup, login, dashboard) from frontend folder
@app.get('/landing', response_class=HTMLResponse)
def landing_page():
    p = os.path.join(frontend_dir, 'landing.html')
    if os.path.exists(p):
        return FileResponse(p, media_type='text/html')
    raise HTTPException(status_code=404)


@app.get('/signup_page', response_class=HTMLResponse)
def signup_page():
    p = os.path.join(frontend_dir, 'signup.html')
    if os.path.exists(p):
        return FileResponse(p, media_type='text/html')
    raise HTTPException(status_code=404)


@app.get('/login_page', response_class=HTMLResponse)
def login_page():
    p = os.path.join(frontend_dir, 'login.html')
    if os.path.exists(p):
        return FileResponse(p, media_type='text/html')
    raise HTTPException(status_code=404)


@app.get('/dashboard_page', response_class=HTMLResponse)
def dashboard_page():
    p = os.path.join(frontend_dir, 'dashboard.html')
    if os.path.exists(p):
        return FileResponse(p, media_type='text/html')
    raise HTTPException(status_code=404)
