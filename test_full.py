

"""Comprehensive API test."""
import requests
import time
import subprocess
import sys
import os
import shutil

os.chdir(os.path.dirname(os.path.abspath(__file__)))

# Clean data (ignore errors if locked)
if os.path.exists('data'):
    try:
        shutil.rmtree('data')
    except PermissionError:
        pass  # Directory locked, that's OK

# Start server on port 8002
proc = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "backend:app", "--host", "0.0.0.0", "--port", "8002"],
    stdout=subprocess.PIPE, stderr=subprocess.STDOUT
)
time.sleep(4)
BASE = "http://localhost:8002"

results = []

def test(name, func):
    try:
        result = func()
        status = "PASS" if result else "FAIL"
        results.append((name, status))
        print(f"  [{status}] {name}")
    except Exception as e:
        results.append((name, f"ERROR: {e}"))
        print(f"  [ERROR] {name}: {e}")

print("\n=== Testing InstaPy Pro API ===\n")

# Health
test("Health check", lambda: requests.get(f"{BASE}/health").json()["status"] == "ok")

# Accounts
test("Add account", lambda: requests.post(f"{BASE}/accounts", json={"username":"user1","password":"pass1"}).json()["status"] == "success")
test("Add account 2", lambda: requests.post(f"{BASE}/accounts", json={"username":"user2","password":"pass2"}).json()["status"] == "success")
test("Get accounts", lambda: len(requests.get(f"{BASE}/accounts").json()["accounts"]) == 2)
test("Duplicate account fails", lambda: requests.post(f"{BASE}/accounts", json={"username":"user1","password":"pass1"}).status_code == 400)

# Proxies
test("Add proxy", lambda: requests.post(f"{BASE}/proxies", json={"proxy":"http://1.2.3.4:8080"}).json()["status"] == "success")
test("Add proxy 2", lambda: requests.post(f"{BASE}/proxies", json={"proxy":"socks5://5.6.7.8:1080"}).json()["status"] == "success")
test("Get proxies", lambda: len(requests.get(f"{BASE}/proxies").json()["proxies"]) == 2)
test("Proxy auto-prefix", lambda: requests.post(f"{BASE}/proxies", json={"proxy":"9.10.11.12:3128"}).json()["status"] == "success")

# Config
test("Get config", lambda: "hashtags" in requests.get(f"{BASE}/config").json())
test("Update config", lambda: requests.post(f"{BASE}/config", json={"view_duration_min":10}).json()["status"] == "success")

# Stats
test("Get stats", lambda: "total_views" in requests.get(f"{BASE}/stats").json())

# Boost views
test("Boost views", lambda: requests.post(f"{BASE}/boost/views", json={"target_url":"https://www.instagram.com/p/test","worker_count":1}, timeout=15).json()["status"] == "success")

# Boost single account
test("Boost single account", lambda: requests.post(f"{BASE}/boost/single-account", json={"target_url":"https://www.instagram.com/p/test2","username":"user1","proxy_count":1}, timeout=15).json()["status"] == "success")

# Tasks
test("Get tasks", lambda: "tasks" in requests.get(f"{BASE}/tasks").json())

# Active workers
test("Get active workers", lambda: "active_workers" in requests.get(f"{BASE}/active-workers").json())

# Dashboard
test("Dashboard loads", lambda: requests.get(f"{BASE}/dashboard/").status_code == 200)

# Stop all
test("Stop all tasks", lambda: requests.post(f"{BASE}/tasks/stop-all").json()["status"] == "success")

# Delete accounts
test("Delete accounts", lambda: requests.delete(f"{BASE}/accounts/bulk", json={"usernames":["user1"]}).json()["status"] == "success")

print(f"\n=== Results: {sum(1 for _,s in results if s=='PASS')}/{len(results)} passed ===\n")

# Cleanup
proc.terminate()
out = proc.stdout.read().decode('utf-8', errors='replace')
if "ERROR" in out or "Traceback" in out:
    print("=== Server Errors ===")
    for line in out.split('\n'):
        if 'ERROR' in line or 'Traceback' in line or 'Error' in line:
            print(line)