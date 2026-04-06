from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Form
from pydantic import BaseModel
from typing import List, Optional
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
import json
import os
from bot_manager import BotManager
from utils.parser import DataParser

app = FastAPI(title="InstaPy Control Center")
manager = BotManager()

class Account(BaseModel):
    username: str
    password: str
    proxy: Optional[str] = None

class BotConfig(BaseModel):
    username: str
    hashtags: Optional[List[str]] = ['photography', 'nature', 'travel']
    amount: Optional[int] = 50
    target_url: Optional[str] = None

# Ensure frontend dir exists before mounting
os.makedirs("frontend", exist_ok=True)
app.mount("/dashboard", StaticFiles(directory="frontend", html=True), name="frontend")

@app.get("/")
def read_root():
    return RedirectResponse(url="/dashboard")

@app.get("/accounts")
def get_accounts():
    return {"accounts": manager.get_accounts()}

@app.post("/accounts")
def add_account(account: Account):
    accounts = manager.get_accounts()
    if any(acc['username'] == account.username for acc in accounts):
        raise HTTPException(status_code=400, detail="Account already exists")
    
    accounts.append(account.dict())
    manager.update_accounts(accounts)
    return {"status": "success", "message": "Account added"}

@app.get("/proxies")
def get_proxies():
    return {"proxies": manager.get_proxies()}

@app.post("/proxies")
def add_proxy(proxy: str):
    proxies = manager.get_proxies()
    if proxy in proxies:
        raise HTTPException(status_code=400, detail="Proxy already exists")
    
    proxies.append(proxy)
    manager.update_proxies(proxies)
        
    return {"status": "success", "message": "Proxy added"}

@app.post("/bulk-import")
async def bulk_import(file: UploadFile = File(...)):
    content = await file.read()
    accounts, proxies = DataParser.from_file(content, file.filename)
    
    current_accounts = manager.get_accounts()
    current_proxies = manager.get_proxies()
    
    added_acc = 0
    added_prox = 0
    
    for acc in accounts:
        if not any(a['username'] == acc['username'] for a in current_accounts):
            current_accounts.append(acc)
            added_acc += 1
            
    for prox in proxies:
        if prox not in current_proxies:
            current_proxies.append(prox)
            added_prox += 1
            
    manager.update_accounts(current_accounts)
    manager.update_proxies(current_proxies)
    
    return {
        "status": "success", 
        "message": f"Successfully imported {added_acc} accounts and {added_prox} proxies.",
        "found": {"accounts": len(accounts), "proxies": len(proxies)}
    }

@app.post("/bot/start")
def start_bot(config: BotConfig):
    result = manager.start_bot(config.username, config.hashtags, config.amount, config.target_url)
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result

@app.post("/bot/stop")
def stop_bot(username: str):
    result = manager.stop_bot(username)
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result

@app.get("/bot/active")
def get_active_bots():
    return {"active_bots": manager.get_active_bots()}

if __name__ == "__main__":
    import uvicorn
    # Start the server on port 8000
    uvicorn.run("backend:app", host="0.0.0.0", port=8000, reload=True)
