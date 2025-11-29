STsCache Prototype
==================

Overview
--------
This repository contains a prototype implementation of STsCache — a slab-based time-series cache with a simulated NVMe backing store. Features:

- Slab grouping and compaction of time-series points
- In-memory hot store and sqlite-backed NVMe simulation
- Query trimming: returns cached points and "remainder" intervals for missing ranges
- Eviction heuristic that flushes low-value slabs to NVMe
- Query-pattern prefetcher (automatic warming of slabs)
- Lightweight result deduplication to avoid duplicate payloads
- A FastAPI backend and an interactive single-page demo frontend
- Unit and integration tests to validate behavior

Repository layout
-----------------
- src/stscache/ — Python package with core modules:
  - api.py         — FastAPI application + static page endpoints
  - cache.py       — main STsCache logic (insert, query, eviction, prefetch, dedupe)
  - storage.py     — MemoryStore and NVMeStore (sqlite) implementations
  - models.py      — Slab / Point models and serialization
  - index.py       — lightweight time-range index
  - prefetcher.py  — query-pattern prefetch logic
  - deduper.py     — result deduplication implementation
  - main.py        — demo runner (helper)
- frontend/        — static SPA and pages (index.html, dashboard.html, landing, login, signup)
- tests/           — unit tests (pytest)
- integration_test.py — integration script using FastAPI TestClient
- tools/           — helper scripts (smoke_check.py)

Default NVMe DB file
--------------------
By default the project writes NVMe-simulated data into:

  d:\\SAN 1\\.stscache\\nvme.db

This path is created automatically by `NVMeStore` when the server runs. You can change the path where `NVMeStore` is instantiated in the application code (look for the NVMeStore(...) constructor in `src/stscache/api.py` or in the cache initialization code) and restart the server.

Prerequisites
-------------
- Python 3.10+ (3.13 is used in development notes)
- git
- (optional) sqlite3 client for inspecting the NVMe DB directly

Quick start (Windows cmd.exe)
-----------------------------
1. Clone the repo (if you haven't already):

   git clone https://github.com/shivashankargouda01/SAN-project-.git
   cd "d:\\SAN 1"

2. Create and activate a virtual environment:

   python -m venv .venv
   .venv\\Scripts\\activate

3. Install dependencies:

   python -m pip install -r requirements.txt

4. Start the FastAPI server (development):

   python -m uvicorn stscache.api:app --reload --host 127.0.0.1 --port 8000

5. Open the demo in your browser:

   http://127.0.0.1:8000/         (main SPA)
   http://127.0.0.1:8000/dashboard_page  (dashboard with feature guide)

Notes on PYTHONPATH / running from source
----------------------------------------
If `stscache` is not importable (uvicorn complains), run with PYTHONPATH pointed at `src`:

   set PYTHONPATH=%CD%\\src
   python -m uvicorn stscache.api:app --reload --host 127.0.0.1 --port 8000

Running tests
-------------
Run unit tests with pytest:

   python -m pytest -q

Run the integration script (quick validation using TestClient):

   python integration_test.py

How to push this project to your GitHub repo
--------------------------------------------
I cannot push to your GitHub from here, but you can upload the repository locally using these commands (run from the project root `d:\\SAN 1`). If your local folder is not yet a git repo, initialize it and push to the remote you provided.

1) Initialize (if not a git repo already):

   git init
   git add .
   git commit -m "Initial commit - STsCache prototype"

2) Add your remote (the repo you gave):

   git remote add origin https://github.com/shivashankargouda01/SAN-project-.git

3) Push to the remote (main branch). If the remote has an initial README or other history, you may need to pull first or force push if appropriate. A safe way is to set the branch and push:

   git branch -M main
   git push -u origin main

If the remote is not empty and git refuses the push, fetch and merge first:

   git fetch origin
   git merge origin/main --allow-unrelated-histories
   git push origin main

Troubleshooting git push
------------------------
- Authentication: use your GitHub username/password (deprecated) or set up an access token and use HTTPS with token or use SSH remote.
- For HTTPS push with a token: when prompted for password, paste your GitHub personal access token (PAT).
- For SSH push: add your public key to GitHub and use the SSH remote url (git@github.com:...)

Optional: helper script to push (Windows cmd)
---------------------------------------------
Create `tools\\push_to_github.cmd` with contents (edit remote URL if needed):

   @echo off
   if not exist .git (
     git init
     git add .
     git commit -m "Initial commit - STsCache prototype"
   )
   git remote remove origin 2>nul
   git remote add origin https://github.com/shivashankargouda01/SAN-project-.git
   git branch -M main
   git push -u origin main

Security & privacy notes
------------------------
- The demo app currently uses in-memory auth; secrets and tokens used locally should not be committed to remote repositories.
- Do not commit large binary data or produced sqlite DBs; consider adding `.stscache/` to `.gitignore` to avoid pushing the NVMe DB file.

Add a `.gitignore` recommendation
-------------------------------
If you don't already have a `.gitignore`, add these lines to avoid committing virtualenv files and the NVMe DB:

   .venv/
   __pycache__/
   *.pyc
   .stscache/
   *.db

Next steps I can do for you
---------------------------
- Add a ready-to-run `tools\\push_to_github.cmd` file (I can create it here).  
- Create or update `.gitignore` and ensure `d:\\SAN 1\\.stscache\\nvme.db` is ignored.  
- If you'd like, I can also prepare a minimal release branch or GitHub Actions workflow to run tests on push.

Tell me whether you want me to create the helper script and `.gitignore` file and/or run a smoke-check locally (I can't push remotely but I can prepare everything you need to push in one click locally).
