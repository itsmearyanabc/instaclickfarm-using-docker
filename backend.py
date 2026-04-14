"""
FastAPI Backend for InstaPy Click Farm Control Center
Handles all API endpoints for accounts, proxies, boosting, and task management.
"""

from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import List, Optional, Dict
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from fastapi.middleware.cors import CORSMiddleware
import os
from bot_manager import BotManager
from utils.parser import DataParser

app = FastAPI(title="InstaPy Pro - Click Farm Control Center", version="2.0")

# CORS for local dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

manager = BotManager()

# --- PYDANTIC MODELS ---

class AccountCreate(BaseModel):
    username: str
    password: str
    proxy: Optional[str] = ""

class AccountBulkDelete(BaseModel):
    usernames: List[str]

class ProxyAdd(BaseModel):
    proxy: str

class ProxyBulkDelete(BaseModel):
    proxies: List[str]

class ViewBoostRequest(BaseModel):
    target_url: str
    worker_count: int = 1
    account_usernames: Optional[List[str]] = None
    auto_like: bool = False

class SingleAccountBoostRequest(BaseModel):
    target_url: str
    username: str
    proxy_count: int = 1
    auto_like: bool = False

class LikeBoostRequest(BaseModel):
    target_url: str
    worker_count: int = 1
    account_usernames: Optional[List[str]] = None

class ConfigUpdate(BaseModel):
    hashtags: Optional[List[str]] = None
    amount: Optional[int] = None
    delay_min: Optional[int] = None
    delay_max: Optional[int] = None
    view_duration_min: Optional[int] = None
    view_duration_max: Optional[int] = None
    scroll_simulation: Optional[bool] = None
    stagger_workers: Optional[bool] = None
    max_concurrent_per_account: Optional[int] = None

# Mount frontend
os.makedirs("frontend", exist_ok=True)
app.mount("/dashboard", StaticFiles(directory="frontend", html=True), name="frontend")


@app.get("/")
def read_root():
    return RedirectResponse(url="/dashboard")


# ==================== ACCOUNTS ====================

@app.get("/accounts")
def get_accounts():
    return {"accounts": manager.get_accounts()}


@app.post("/accounts")
def add_account(account: AccountCreate):
    result = manager.add_account(account.username, account.password, account.proxy)
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@app.delete("/accounts/bulk")
async def delete_accounts(body: AccountBulkDelete):
    result = manager.remove_accounts(body.usernames)
    return result


@app.post("/accounts/bulk-delete")
def bulk_delete_accounts(body: AccountBulkDelete):
    """POST alternative for bulk delete (some clients don't support DELETE with body)."""
    result = manager.remove_accounts(body.usernames)
    return result


@app.post("/accounts/verify")
def verify_account(username: str):
    accounts = manager.get_accounts()
    account = next((a for a in accounts if a['username'] == username), None)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")

    success = manager.verify_login(account['username'], account['password'], account.get('proxy'))

    # Update account status
    account['status'] = "Active" if success else "Dead"
    manager.update_accounts(accounts)

    return {"status": "success", "verified": success, "username": username}


# ==================== PROXIES ====================

@app.get("/proxies")
def get_proxies():
    return {"proxies": manager.get_proxies()}


@app.post("/proxies")
def add_proxy(body: ProxyAdd):
    print(f"[API] Adding proxy string: {body.proxy[:50]}...")
    result = manager.add_proxy(body.proxy)
    if result["status"] == "error":
        print(f"[API] Add proxy failed: {result['message']}")
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@app.delete("/proxies")
def remove_proxy(body: ProxyAdd):
    """Delete a single proxy using a body to avoid query param mangling."""
    print(f"[API] Deleting proxy: {body.proxy}")
    result = manager.remove_proxy(body.proxy)
    return result


@app.post("/proxies/delete")
def remove_proxy_v2(body: ProxyAdd):
    """Delete a single proxy using a POST body for maximum reliability."""
    print(f"[API] Deleting proxy: {body.proxy}")
    result = manager.remove_proxy(body.proxy)
    return result


@app.get("/proxies/health")
def check_proxies():
    return manager.check_all_proxies()


@app.post("/proxies/bulk-delete")
def bulk_delete_proxies(body: ProxyBulkDelete):
    """Delete multiple proxies at once."""
    result = manager.remove_proxies_bulk(body.proxies)
    return result

@app.get("/proxies/rotator-status")
def get_rotator_status():
    """Return live IP rotation status for the dashboard."""
    return manager.rotator.get_status()


@app.post("/proxies/rotator-reset")
def reset_rotator_blacklist():
    """Clear the proxy blacklist so all proxies are available again."""
    manager.rotator.reset_blacklist()
    return {"status": "success", "message": "Blacklist cleared"}




@app.post("/bulk-import-preview")
async def bulk_import_preview(file: UploadFile = File(...)):
    content = await file.read()
    results = DataParser.from_file(content, file.filename)
    return results


@app.post("/bulk-import-confirm")
def bulk_import_confirm(data: Dict):
    accounts = data.get('accounts', [])
    proxies = data.get('proxies', [])

    current_accounts = manager.get_accounts()
    current_proxies = manager.get_proxies()

    # Add proxies first
    new_proxies = 0
    for p in proxies:
        p_url = p.get('url') if isinstance(p, dict) else p
        if p_url and p_url not in current_proxies:
            current_proxies.append(p_url)
            new_proxies += 1

    # Add accounts
    added_acc = 0
    for acc in accounts:
        username = acc.get('username') if isinstance(acc, dict) else acc
        if username and not any(a['username'] == username for a in current_accounts):
            password = acc.get('password', '') if isinstance(acc, dict) else ''
            proxy = acc.get('proxy', '') if isinstance(acc, dict) else ''

            # Auto-assign proxy if not present
            if not proxy and current_proxies:
                import random
                proxy = random.choice(current_proxies)

            current_accounts.append({
                'username': username,
                'password': password,
                'proxy': proxy,
                'status': 'Active',
                'added_at': '',
                'total_views': 0,
                'total_likes': 0,
            })
            added_acc += 1

    manager.update_accounts(current_accounts)
    manager.update_proxies(current_proxies)

    return {"status": "success", "added_accounts": added_acc, "added_proxies": new_proxies}


# ==================== CONFIGURATION ====================

@app.get("/config")
def get_config():
    return manager.get_config()


@app.post("/config")
def update_config(config: ConfigUpdate):
    # Only update non-None fields (Pydantic v2 compatible)
    try:
        updates = {k: v for k, v in config.model_dump().items() if v is not None}
    except AttributeError:
        updates = {k: v for k, v in config.dict().items() if v is not None}
    manager.update_config(updates)
    return {"status": "success"}


# ==================== BOOST OPERATIONS ====================

@app.post("/boost/views")
def boost_views(req: ViewBoostRequest):
    """Launch a multi-account view boost campaign."""
    try:
        result = manager.launch_view_boost(
            target_url=req.target_url,
            worker_count=req.worker_count,
            account_usernames=req.account_usernames,
            auto_like=req.auto_like,
        )
        if result["status"] == "error":
            raise HTTPException(status_code=400, detail=result["message"])
        return result
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/boost/single-account")
def boost_single_account(req: SingleAccountBoostRequest):
    """
    Launch view boost using a SINGLE account rotating through MULTIPLE proxies.
    This is the key feature: one account, many proxies = many views without bans.
    """
    result = manager.launch_single_account_boost(
        target_url=req.target_url,
        username=req.username,
        proxy_count=req.proxy_count,
        auto_like=req.auto_like,
    )
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result


@app.post("/boost/likes")
def boost_likes(req: LikeBoostRequest):
    """Launch a like boost campaign (view + like)."""
    result = manager.launch_like_boost(
        target_url=req.target_url,
        worker_count=req.worker_count,
        account_usernames=req.account_usernames,
    )
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result


# ==================== TASK MANAGEMENT ====================

@app.get("/tasks")
def get_tasks():
    """Get all tasks."""
    return {"tasks": manager.get_tasks()}


@app.get("/tasks/{task_id}")
def get_task_status(task_id: str):
    """Get status of a specific task."""
    task = manager.get_task_status(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.post("/tasks/{task_id}/stop")
def stop_task(task_id: str):
    """Stop a running task."""
    result = manager.stop_task(task_id)
    return result


@app.post("/tasks/stop-all")
def stop_all_tasks():
    """Stop all running tasks."""
    result = manager.stop_all()
    return result


# ==================== STATS ====================

@app.get("/stats")
def get_stats():
    return manager.get_stats()


@app.get("/active-workers")
def get_active_workers():
    """Get currently active workers with details."""
    workers = manager.get_active_bots()
    return {"active_workers": workers, "count": len(workers)}


# ==================== HEALTH CHECK ====================

@app.get("/health")
def health_check():
    return {"status": "ok", "version": "2.0"}


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()  # Required on Windows for multiprocessing with spawn
    import uvicorn
    print("=" * 60)
    print("  InstaPy Pro - Click Farm Control Center v2.0")
    print("  Starting server at http://localhost:8000")
    print("=" * 60)
    uvicorn.run("backend:app", host="0.0.0.0", port=8000, reload=True)