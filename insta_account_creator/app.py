"""
FastAPI Backend for Instagram Account Creator
Runs on port 8001 (separate from main farm on 8000).
"""

from fastapi import FastAPI, BackgroundTasks
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import json
import os
import threading
import uuid
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
ACCOUNTS_FILE = DATA_DIR / "created_accounts.txt"
JOBS_FILE = DATA_DIR / "jobs.json"
PROXIES_FILE = Path(__file__).parent.parent / "data" / "proxies.json"

app = FastAPI(title="InstaCreator - Account Factory", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory job tracking
_jobs = {}  # job_id -> job dict
_lock = threading.Lock()


def load_jobs():
    if JOBS_FILE.exists():
        with open(JOBS_FILE) as f:
            return json.load(f)
    return {}


def save_jobs():
    with open(JOBS_FILE, "w") as f:
        json.dump(_jobs, f, indent=2)


def get_proxies():
    """Load proxies from main farm's data folder."""
    if PROXIES_FILE.exists():
        with open(PROXIES_FILE) as f:
            return json.load(f)
    return []


def get_created_accounts():
    """Read created_accounts.txt."""
    if not ACCOUNTS_FILE.exists():
        return []
    accounts = []
    with open(ACCOUNTS_FILE) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split(":")
            if len(parts) >= 2:
                accounts.append({
                    "username": parts[0],
                    "password": parts[1],
                    "email": parts[2] if len(parts) > 2 else ""
                })
    return accounts


# ===== Background job runner =====

def run_creation_job(job_id: str, count: int, proxy: Optional[str]):
    """Run in background thread — creates `count` accounts."""
    from creator import create_account

    with _lock:
        _jobs[job_id]["status"] = "running"
        save_jobs()

    success_count = 0
    fail_count = 0

    for i in range(count):
        with _lock:
            if _jobs[job_id].get("cancel"):
                _jobs[job_id]["status"] = "cancelled"
                save_jobs()
                return
            _jobs[job_id]["current"] = i + 1
            _jobs[job_id]["log"].append(f"[{datetime.now().strftime('%H:%M:%S')}] Starting account {i+1}/{count}...")
            save_jobs()

        def status_cb(msg):
            with _lock:
                _jobs[job_id]["log"].append(f"  {msg}")
                if len(_jobs[job_id]["log"]) > 200:
                    _jobs[job_id]["log"] = _jobs[job_id]["log"][-200:]
                save_jobs()

        result = create_account(proxy=proxy, status_callback=status_cb)

        with _lock:
            if result["success"]:
                success_count += 1
                _jobs[job_id]["success"] = success_count
                _jobs[job_id]["log"].append(
                    f"  ✅ Created: {result['username']} | {result['password']}"
                )
            else:
                fail_count += 1
                _jobs[job_id]["failed"] = fail_count
                _jobs[job_id]["log"].append(
                    f"  ❌ Failed: {result.get('error', 'Unknown error')[:80]}"
                )
            save_jobs()

    with _lock:
        _jobs[job_id]["status"] = "completed"
        _jobs[job_id]["finished_at"] = datetime.now().isoformat()
        save_jobs()


# ===== API Routes =====

class CreateRequest(BaseModel):
    count: int = 1
    proxy: Optional[str] = None


@app.get("/")
def root():
    return RedirectResponse(url="/dashboard")


@app.post("/jobs/create")
def start_job(req: CreateRequest, background_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())[:8]
    job = {
        "id": job_id,
        "count": req.count,
        "proxy": req.proxy,
        "status": "queued",
        "current": 0,
        "success": 0,
        "failed": 0,
        "log": [],
        "created_at": datetime.now().isoformat(),
        "finished_at": None,
        "cancel": False
    }
    with _lock:
        _jobs[job_id] = job
        save_jobs()
    background_tasks.add_task(run_creation_job, job_id, req.count, req.proxy)
    return {"status": "success", "job_id": job_id}


@app.get("/jobs")
def list_jobs():
    with _lock:
        return {"jobs": list(_jobs.values())}


@app.get("/jobs/{job_id}")
def get_job(job_id: str):
    with _lock:
        job = _jobs.get(job_id)
    if not job:
        return {"status": "error", "message": "Job not found"}
    return job


@app.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    with _lock:
        if job_id in _jobs:
            _jobs[job_id]["cancel"] = True
            save_jobs()
    return {"status": "success"}


@app.get("/accounts")
def list_accounts():
    accounts = get_created_accounts()
    return {"accounts": accounts, "count": len(accounts)}


@app.get("/accounts/download")
def download_accounts():
    if not ACCOUNTS_FILE.exists():
        return {"status": "error", "message": "No accounts file found"}
    return FileResponse(
        str(ACCOUNTS_FILE),
        media_type="text/plain",
        filename="created_accounts.txt"
    )


@app.delete("/accounts")
def clear_accounts():
    if ACCOUNTS_FILE.exists():
        ACCOUNTS_FILE.unlink()
    return {"status": "success", "message": "Accounts list cleared"}


@app.get("/proxies")
def list_proxies():
    return {"proxies": get_proxies()}


@app.get("/stats")
def get_stats():
    accounts = get_created_accounts()
    running_jobs = [j for j in _jobs.values() if j["status"] == "running"]
    completed_jobs = [j for j in _jobs.values() if j["status"] == "completed"]
    total_created = sum(j.get("success", 0) for j in completed_jobs)
    total_failed = sum(j.get("failed", 0) for j in completed_jobs)
    return {
        "total_accounts": len(accounts),
        "running_jobs": len(running_jobs),
        "total_jobs": len(_jobs),
        "total_created": total_created,
        "total_failed": total_failed
    }


# Mount frontend
FRONTEND_DIR = Path(__file__).parent / "frontend"
FRONTEND_DIR.mkdir(exist_ok=True)
app.mount("/dashboard", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("  InstaCreator - Account Factory v1.0")
    print("  Dashboard: http://localhost:8001/dashboard")
    print("=" * 60)
    uvicorn.run("app:app", host="0.0.0.0", port=8001, reload=False)
