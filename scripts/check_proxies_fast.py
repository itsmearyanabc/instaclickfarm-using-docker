import json
import time
import requests
from pathlib import Path

def check_proxy(proxy_url):
    """Test if a single proxy is alive."""
    proxies = {"http": proxy_url, "https": proxy_url}
    try:
        start = time.time()
        # Testing against Instagram to ensure it's not blocked there specifically
        response = requests.get("https://www.instagram.com", proxies=proxies, timeout=10)
        latency = round((time.time() - start) * 1000)
        if response.status_code == 200:
            return True, latency
        return False, response.status_code
    except Exception as e:
        return False, str(e)

def main():
    proxy_file = Path("data/proxies.json")
    if not proxy_file.exists():
        print(f"Error: {proxy_file} not found.")
        return

    with open(proxy_file, 'r') as f:
        proxies = json.load(f)

    print(f"Checking {len(proxies)} proxies...\n")
    print(f"{'#':<3} | {'Status':<10} | {'Latency':<8} | {'Proxy URL'}")
    print("-" * 80)

    alive = 0
    for i, p in enumerate(proxies):
        is_up, result = check_proxy(p)
        if is_up:
            alive += 1
            print(f"{i+1:<3} | [ALIVE]    | {result:>4}ms   | {p}")
        else:
            print(f"{i+1:<3} | [DEAD]     | ERR: {str(result)[:10]} | {p}")

    print("-" * 80)
    print(f"Summary: {alive}/{len(proxies)} proxies are working.")

if __name__ == "__main__":
    main()
