
import sys
import os

# Append current dir to path to import BotManager
sys.path.append(os.getcwd())

from bot_manager import BotManager
import json

manager = BotManager()

# Mock storage to avoid messing with real data if possible, 
# but BotManager init creates its own. 
# We'll just use a test proxy.

test_proxy = "http://api.proxyprovider.com/get?key=myapp&rotate=1"
print(f"Testing adding proxy: {test_proxy}")
res = manager.add_proxy(test_proxy)
print(f"Add result: {res}")

proxies = manager.get_proxies()
print(f"Current proxies: {proxies}")

print(f"Testing deletion of: {test_proxy}")
del_res = manager.remove_proxy(test_proxy)
print(f"Delete result: {del_res}")

proxies_after = manager.get_proxies()
print(f"Proxies after delete: {proxies_after}")

if test_proxy in proxies_after:
    print("ERROR: Proxy was NOT deleted!")
else:
    print("SUCCESS: Proxy was deleted.")
