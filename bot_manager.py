"""
Bot Manager - Core Engine for InstaPy Click Farm
Handles multi-account/multi-proxy view boosting, task tracking,
and anti-detection orchestration.
"""

import multiprocessing
import json
import os
import sys
import signal
import subprocess
import time
import uuid
import random
import threading
from datetime import datetime
from pathlib import Path

# Try Redis first, fall back to JSON files
USE_REDIS = False
try:
    import redis
    USE_REDIS = True
except ImportError:
    pass


class Storage:
    """Unified storage layer - Redis with JSON file fallback."""

    def __init__(self):
        self.redis_client = None
        self.data_dir = Path("data")
        self.data_dir.mkdir(exist_ok=True)
        self._json_files = {
            'accounts': self.data_dir / 'accounts.json',
            'proxies': self.data_dir / 'proxies.json',
            'config': self.data_dir / 'config.json',
            'tasks': self.data_dir / 'tasks.json',
            'stats': self.data_dir / 'stats.json',
        }
        self._init_json_defaults()
        self._try_connect_redis()

    def _init_json_defaults(self):
        defaults = {
            'accounts': [],
            'proxies': [],
            'config': {
                "hashtags": ["photography", "nature", "travel"],
                "amount": 50,
                "delay_min": 2,
                "delay_max": 5,
                "proxy_index": 0,
                "view_duration_min": 8,
                "view_duration_max": 25,
                "scroll_simulation": True,
                "stagger_workers": True,
                "max_concurrent_per_account": 3,
            },
            'tasks': {},
            'stats': {
                "total_views": 0,
                "total_likes": 0,
                "total_sessions": 0,
            },
        }
        for key, default in defaults.items():
            filepath = self._json_files[key]
            if not filepath.exists():
                with open(filepath, 'w') as f:
                    json.dump(default, f, indent=2)

    def _try_connect_redis(self):
        if not USE_REDIS:
            print("[Storage] Redis not installed, using JSON file storage")
            return
        redis_host = os.getenv('REDIS_HOST', 'localhost')
        redis_port = int(os.getenv('REDIS_PORT', 6379))
        try:
            self.redis_client = redis.Redis(host=redis_host, port=redis_port, decode_responses=True, db=0)
            self.redis_client.ping()
            print(f"[Storage] Connected to Redis at {redis_host}:{redis_port}")
        except Exception as e:
            print(f"[Storage] Redis unavailable ({e}), using JSON file storage")
            self.redis_client = None

    def get(self, key):
        if self.redis_client:
            try:
                data = self.redis_client.get(key)
                return json.loads(data) if data else None
            except Exception:
                pass
        # JSON fallback
        filepath = self._json_files.get(key)
        if filepath and filepath.exists():
            try:
                with open(filepath, 'r') as f:
                    return json.load(f)
            except Exception:
                pass
        return None

    def set(self, key, value):
        if self.redis_client:
            try:
                self.redis_client.set(key, json.dumps(value))
                return
            except Exception:
                pass
        # JSON fallback
        filepath = self._json_files.get(key)
        if filepath:
            with open(filepath, 'w') as f:
                json.dump(value, f, indent=2)

    def incr(self, key, amount=1):
        if self.redis_client:
            try:
                return self.redis_client.incr(key, amount)
            except Exception:
                pass
        # JSON fallback for stats
        stats = self.get('stats') or {}
        stats[key] = stats.get(key, 0) + amount
        self.set('stats', stats)
        return stats[key]


class ProxyRotator:
    """Smart proxy rotation with round-robin, random, and sticky modes.
    Tracks failed proxies and auto-blacklists them."""

    def __init__(self, proxies=None):
        self.proxies = list(proxies or [])
        self._index = 0
        self._lock = threading.Lock()
        self._blacklist = set()
        self._fail_counts = {}  # proxy -> int

    def set_proxies(self, proxies):
        """Update proxy list (e.g., after adding/removing)."""
        with self._lock:
            self.proxies = list(proxies)
            # Clean blacklist of removed proxies
            self._blacklist = self._blacklist.intersection(set(proxies))

    def next(self, mode="round_robin"):
        """Get the next available proxy. Skips blacklisted ones.
        Modes: 'round_robin', 'random', 'sticky'"""
        with self._lock:
            available = [p for p in self.proxies if p not in self._blacklist]
            if not available:
                return None
            if mode == "random":
                return random.choice(available)
            elif mode == "sticky":
                return available[0]
            else:  # round_robin
                self._index = self._index % len(available)
                proxy = available[self._index]
                self._index += 1
                return proxy

    def blacklist(self, proxy, threshold=3):
        """Increment fail count; blacklist if threshold reached."""
        with self._lock:
            self._fail_counts[proxy] = self._fail_counts.get(proxy, 0) + 1
            if self._fail_counts[proxy] >= threshold:
                self._blacklist.add(proxy)
                print(f"[ProxyRotator] Blacklisted proxy after {threshold} failures: {proxy[:60]}")
                return True
            return False

    def reset_blacklist(self):
        """Clear all blacklisted proxies."""
        with self._lock:
            self._blacklist.clear()
            self._fail_counts.clear()

    def get_status(self):
        """Return rotation status dict for dashboard."""
        with self._lock:
            return {
                "total": len(self.proxies),
                "available": len([p for p in self.proxies if p not in self._blacklist]),
                "blacklisted": len(self._blacklist),
                "blacklisted_urls": list(self._blacklist),
                "fail_counts": dict(self._fail_counts),
                "current_index": self._index,
            }


# Global rotator instance (shared across BotManager calls)
_proxy_rotator = ProxyRotator()


def _view_boost_worker_func(task_id, username, password, proxy, target_url, config):
    """
    Top-level worker function for multiprocessing (must be picklable on Windows).
    Logs in with one account+proxy, navigates to target, simulates viewing, optionally likes.
    """
    worker_id = f"{username}_{os.getpid()}"
    print(f"[Worker:{worker_id}] Starting -> {target_url}")

    # Helper to update task progress from child process.
    # NOTE: threading.Lock() does NOT work cross-process; each child process
    # has its own GIL. We rely on Storage's atomic JSON writes for basic safety.
    def _update_progress(tid, completed=0, failed=0, log_msg=None):
        try:
            storage = Storage()
            tasks = storage.get('tasks') or {}
            task = tasks.get(tid)
            if not task:
                return
            task["completed"] = task.get("completed", 0) + completed
            task["failed"] = task.get("failed", 0) + failed
            task["progress"] = round((task["completed"] + task["failed"]) / max(task["worker_count"], 1) * 100)
            if log_msg:
                task.setdefault("log", []).append(f"[{datetime.now().strftime('%H:%M:%S')}] {log_msg}")
            if task["progress"] >= 100:
                task["status"] = "completed"
                task["finished_at"] = datetime.now().isoformat()
            tasks[tid] = task
            storage.set('tasks', tasks)
        except Exception as e:
            print(f"[Worker] Progress update error: {e}")

    def _increment_stat(key, amount=1):
        try:
            storage = Storage()
            stats = storage.get('stats') or {}
            stats[key] = stats.get(key, 0) + amount
            storage.set('stats', stats)
        except Exception:
            pass

    def _update_account_stats(uname, increment_views=0, increment_likes=0):
        try:
            storage = Storage()
            accounts = storage.get('accounts') or []
            for acc in accounts:
                if acc['username'] == uname:
                    acc['total_views'] = acc.get('total_views', 0) + increment_views
                    acc['total_likes'] = acc.get('total_likes', 0) + increment_likes
                    break
            storage.set('accounts', accounts)
        except Exception:
            pass

    proxy_ext_path = None
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.common.exceptions import TimeoutException, NoSuchElementException
        from instapy.anti_detect import (
            get_stealth_chrome_options, apply_stealth_settings,
            human_delay, human_scroll, cooldown_after_action, get_random_viewport
        )
        from utils.proxy_auth import setup_proxy_for_chrome

        # Setup browser with stealth
        options = Options()
        options = get_stealth_chrome_options(options)
        if proxy:
            proxy_ext_path = setup_proxy_for_chrome(options, proxy)

        browser = webdriver.Chrome(options=options)
        apply_stealth_settings(browser)

        # Set viewport
        vp = get_random_viewport()
        browser.set_window_size(vp[0], vp[1])

        try:
            # Phase 1: Login
            _update_progress(task_id, log_msg=f"[{username}] Logging in...")
            browser.get('https://www.instagram.com/accounts/login/?hl=en')
            human_delay(3, 6)

            # === DISMISS COOKIE CONSENT POPUP ===
            # Instagram/EU shows a cookie dialog that blocks the login form
            try:
                cookie_selectors = [
                    "//button[contains(text(), 'Allow')]",
                    "//button[contains(text(), 'Accept')]",
                    "//button[contains(text(), 'essential')]",
                    "//button[contains(text(), 'Only allow essential cookies')]",
                    "//button[contains(text(), 'Allow essential and optional cookies')]",
                    "//button[contains(text(), 'Decline optional cookies')]",
                    "//button[contains(text(), 'Accept All')]",
                    "//button[contains(text(), 'Allow all cookies')]",
                ]
                for sel in cookie_selectors:
                    try:
                        cookie_btn = WebDriverWait(browser, 2).until(
                            EC.element_to_be_clickable((By.XPATH, sel))
                        )
                        cookie_btn.click()
                        _update_progress(task_id, log_msg=f"[{username}] Dismissed cookie popup")
                        human_delay(1.5, 3)
                        break
                    except TimeoutException:
                        continue
            except Exception:
                pass

            try:
                # Find username field with multiple selectors
                user_input = None
                uname_selectors = [
                    (By.NAME, "username"),
                    (By.CSS_SELECTOR, "input[name='username']"),
                    (By.CSS_SELECTOR, "input[aria-label*='username' i]"),
                    (By.CSS_SELECTOR, "input[aria-label*='Phone' i]"),
                    (By.CSS_SELECTOR, "input[aria-label*='email' i]"),
                    (By.CSS_SELECTOR, "input[type='text']"),
                ]
                
                # Check for challenge BEFORE giving up entirely
                for _ in range(3): # Try for 15s normally
                    for by, sel in uname_selectors:
                        try:
                            user_input = WebDriverWait(browser, 2).until(
                                EC.presence_of_element_located((by, sel))
                            )
                            if user_input and user_input.is_displayed():
                                break
                            user_input = None
                        except TimeoutException:
                            continue
                    if user_input:
                        break

                page_text = browser.page_source.lower()
                is_challenge = "challenge" in browser.current_url or "confirm it's you" in page_text or "help us confirm" in page_text or "recaptcha" in page_text or "robot" in page_text

                # If no username form, or challenge detected, wait for manual solve
                if not user_input or is_challenge:
                    _update_progress(task_id, log_msg=f"[{username}] Captcha/Challenge detected! Please solve manually (Waiting 60s...)")
                    for remaining in range(60):
                        time.sleep(1)
                        if "login" not in browser.current_url and "challenge" not in browser.current_url:
                            # Logged in automatically!
                            _update_progress(task_id, log_msg=f"[{username}] Manual login detected, skipping credentials.")
                            user_input = "ALREADY_LOGGED_IN"
                            break
                        try:
                            user_input = browser.find_element(By.NAME, "username")
                            if user_input.is_displayed():
                                _update_progress(task_id, log_msg=f"[{username}] Captcha cleared. Proceeding to login...")
                                break
                        except Exception:
                            pass
                        
                        if remaining % 15 == 0 and remaining > 0:
                            _update_progress(task_id, log_msg=f"[{username}] Still waiting for captcha solve ({60-remaining}s left)...")

                if not user_input:
                    _update_progress(task_id, failed=1, log_msg=f"[{username}] Login form not found and no manual solve. URL: {browser.current_url}")
                    browser.quit()
                    return

                if user_input != "ALREADY_LOGGED_IN":
                    # Find password field
                    pass_input = None
                    pwd_selectors = [
                        (By.NAME, "password"),
                        (By.CSS_SELECTOR, "input[name='password']"),
                        (By.CSS_SELECTOR, "input[type='password']"),
                        (By.CSS_SELECTOR, "input[aria-label*='Password' i]"),
                    ]
                    for by, sel in pwd_selectors:
                        try:
                            pass_input = browser.find_element(by, sel)
                            if pass_input and pass_input.is_displayed():
                                break
                            pass_input = None
                        except Exception:
                            continue

                    if not pass_input:
                        _update_progress(task_id, failed=1, log_msg=f"[{username}] Password field not found")
                        browser.quit()
                        return

                    # Human-like typing with JS fallback
                    try:
                        try:
                            user_input.click()
                        except Exception:
                            browser.execute_script("arguments[0].focus();", user_input)
                        human_delay(0.3, 0.8)
                        user_input.clear()
                        for char in username:
                            user_input.send_keys(char)
                            time.sleep(random.uniform(0.05, 0.15))
                        human_delay(0.5, 1.5)

                        try:
                            pass_input.click()
                        except Exception:
                            browser.execute_script("arguments[0].focus();", pass_input)
                        human_delay(0.3, 0.5)
                        pass_input.clear()
                        for char in password:
                            pass_input.send_keys(char)
                            time.sleep(random.uniform(0.05, 0.15))
                        human_delay(0.5, 1.0)
                    except Exception as e:
                        _update_progress(task_id, failed=1, log_msg=f"[{username}] Error typing credentials: {str(e)[:80]}")
                        browser.quit()
                        return

                    try:
                        login_btn = WebDriverWait(browser, 10).until(
                            EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']"))
                        )
                        try:
                            login_btn.click()
                        except Exception:
                            browser.execute_script("arguments[0].click();", login_btn)
                    except Exception as e:
                        _update_progress(task_id, failed=1, log_msg=f"[{username}] Login button failed: {str(e)[:80]}")
                        browser.quit()
                        return
                    _update_progress(task_id, log_msg=f"[{username}] Submitted login form...")
                    
                    # Wait for potential post-login captcha
                    human_delay(5, 7)
                    if "challenge" in browser.current_url or "checkpoint" in browser.current_url:
                        _update_progress(task_id, log_msg=f"[{username}] Post-login checkpoint! Please solve (Waiting 60s...)")
                        for _ in range(60):
                            time.sleep(1)
                            if "challenge" not in browser.current_url and "checkpoint" not in browser.current_url:
                                break
                    human_delay(2, 5)

                    # Check if login actually succeeded
                    current_url = browser.current_url
                    if "login" in current_url and "challenge" not in current_url:
                        # Still on login page — check for error messages
                        error_msgs = browser.find_elements(By.CSS_SELECTOR, "#slfErrorAlert, [role='alert'], p[data-testid='login-error-message']")
                        if error_msgs:
                            err_text = error_msgs[0].text[:80]
                            _update_progress(task_id, failed=1, log_msg=f"[{username}] Login error: {err_text}")
                            browser.quit()
                            return
                        # Give it more time
                        human_delay(3, 5)

                _update_progress(task_id, log_msg=f"[{username}] Login page passed")

                # Dismiss "Save Login Info" popup (try multiple selectors)
                try:
                    not_now_selectors = [
                        "//button[contains(text(), 'Not Now')]",
                        "//button[contains(text(), 'Not now')]",
                        "//button[contains(text(), 'not now')]",
                        "//div[@role='button' and contains(text(), 'Not')]",
                        "//button[text()='Save Info']",
                    ]
                    for sel in not_now_selectors:
                        try:
                            not_now = WebDriverWait(browser, 3).until(
                                EC.element_to_be_clickable((By.XPATH, sel))
                            )
                            not_now.click()
                            _update_progress(task_id, log_msg=f"[{username}] Dismissed save-login popup")
                            human_delay(1, 3)
                            break
                        except TimeoutException:
                            continue
                except Exception:
                    pass

                # Dismiss notifications popup
                try:
                    not_now_selectors2 = [
                        "//button[contains(text(), 'Not Now')]",
                        "//button[contains(text(), 'Not now')]",
                        "//button[contains(text(), 'Cancel')]",
                    ]
                    for sel in not_now_selectors2:
                        try:
                            btn = WebDriverWait(browser, 3).until(
                                EC.element_to_be_clickable((By.XPATH, sel))
                            )
                            btn.click()
                            human_delay(1, 2)
                            break
                        except TimeoutException:
                            continue
                except Exception:
                    pass

                _update_progress(task_id, log_msg=f"[{username}] Login successful")

            except Exception as e:
                _update_progress(task_id, failed=1, log_msg=f"[{username}] Login phase failed: {str(e)[:80]}")
                browser.quit()
                return

            # Phase 2: Navigate to target (force English)
            _update_progress(task_id, log_msg=f"[{username}] Navigating to target...")
            # Append hl=en to force English UI
            target_with_lang = target_url
            if '?' in target_url:
                target_with_lang += '&hl=en'
            else:
                target_with_lang += '?hl=en'
            browser.get(target_with_lang)
            human_delay(3, 6)

            # Wait for post to load
            try:
                WebDriverWait(browser, 15).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "article, header"))
                )
            except TimeoutException:
                _update_progress(task_id, failed=1, log_msg=f"[{username}] Target page didn't load")
                browser.quit()
                return

            # Phase 3: Simulate viewing
            view_duration_min = config.get('view_duration_min', 8)
            view_duration_max = config.get('view_duration_max', 25)

            if config.get('scroll_simulation', True):
                human_scroll(browser, min_scrolls=3, max_scrolls=7)

            view_time = random.uniform(view_duration_min, view_duration_max)
            _update_progress(task_id, log_msg=f"[{username}] Viewing post ({view_time:.0f}s)...")
            time.sleep(view_time)

            if random.random() < 0.6:
                human_scroll(browser, min_scrolls=1, max_scrolls=3)

            # Phase 4: Optionally like the post
            liked = 0
            if config.get('auto_like', False):
                try:
                    like_selectors = [
                        "//*[local-name()='svg' and @aria-label='Like']",
                        "//*[local-name()='svg' and @aria-label='like']",
                        "//span[@class and text()='Like']",
                        "//div[@role='button']//span[text()='Like']",
                        "//*[local-name()='svg'][contains(@aria-label,'Like')]",
                    ]
                    clicked = False
                    for selector in like_selectors:
                        elems = browser.find_elements(By.XPATH, selector)
                        if elems:
                            parent = elems[0]
                            for _ in range(3):
                                try:
                                    parent = parent.find_element(By.XPATH, '..')
                                    if parent.tag_name == 'button' or parent.get_attribute('role') == 'button':
                                        parent.click()
                                        clicked = True
                                        break
                                except Exception:
                                    continue
                            if not clicked:
                                elems[0].click()
                                clicked = True
                            break
                    if clicked:
                        _update_progress(task_id, log_msg=f"[{username}] Liked post!")
                        _increment_stat('total_likes', 1)
                        liked = 1
                        cooldown_after_action("like")
                    else:
                        _update_progress(task_id, log_msg=f"[{username}] Like button not found")
                except Exception as e:
                    _update_progress(task_id, log_msg=f"[{username}] Like attempt: {str(e)[:50]}")

            # Phase 5: Browse a bit more
            if random.random() < 0.5:
                human_scroll(browser, min_scrolls=1, max_scrolls=2)
                human_delay(2, 5)

            # Success!
            _update_progress(task_id, completed=1, log_msg=f"[{username}] View boost completed!")
            _increment_stat('total_views', 1)
            _increment_stat('total_sessions', 1)
            _update_account_stats(username, increment_views=1, increment_likes=liked)

        except Exception as e:
            _update_progress(task_id, failed=1, log_msg=f"[{username}] Error: {str(e)[:80]}")
        finally:
            try:
                browser.quit()
            except Exception:
                pass

    except ImportError as e:
        _update_progress(task_id, failed=1, log_msg=f"[{username}] Selenium not available: {e}")
    except Exception as e:
        _update_progress(task_id, failed=1, log_msg=f"[{username}] Worker crashed: {str(e)[:80]}")
    finally:
        # Clean up proxy auth extension temp files
        if proxy_ext_path:
            try:
                import shutil
                shutil.rmtree(os.path.dirname(proxy_ext_path), ignore_errors=True)
            except Exception:
                pass


class BotManager:
    def __init__(self):
        self.storage = Storage()
        self.active_processes = {}  # task_id -> Process
        self.task_status = {}       # task_id -> status dict (in-memory for live tracking)
        self._lock = threading.Lock()
        self.rotator = _proxy_rotator
        # Sync rotator with stored proxies on startup
        self.rotator.set_proxies(self.get_proxies())

    # --- ACCOUNT MANAGEMENT ---

    def get_accounts(self):
        return self.storage.get('accounts') or []

    def update_accounts(self, accounts):
        self.storage.set('accounts', accounts)

    def add_account(self, username, password, proxy=None):
        accounts = self.get_accounts()
        if any(a['username'] == username for a in accounts):
            return {"status": "error", "message": "Account already exists"}
        account = {
            "username": username,
            "password": password,
            "proxy": proxy or "",
            "status": "Active",
            "added_at": datetime.now().isoformat(),
            "total_views": 0,
            "total_likes": 0,
        }
        accounts.append(account)
        self.update_accounts(accounts)
        return {"status": "success", "message": "Account added"}

    def remove_accounts(self, usernames):
        accounts = self.get_accounts()
        new_accounts = [a for a in accounts if a['username'] not in usernames]
        removed = len(accounts) - len(new_accounts)
        self.update_accounts(new_accounts)
        return {"status": "success", "message": f"Removed {removed} accounts"}

    # --- PROXY MANAGEMENT ---

    def get_proxies(self):
        return self.storage.get('proxies') or []

    def update_proxies(self, proxies):
        self.storage.set('proxies', proxies)
        self.rotator.set_proxies(proxies)

    def add_proxy(self, proxy_url):
        proxies = self.get_proxies()
        # Normalize proxy URL
        proxy_url = proxy_url.strip()
        if not proxy_url.startswith(('http://', 'https://', 'socks4://', 'socks5://')):
            proxy_url = 'http://' + proxy_url
        if any(p == proxy_url for p in proxies):
            return {"status": "error", "message": "Proxy already exists"}
        proxies.append(proxy_url)
        self.update_proxies(proxies)
        return {"status": "success", "message": "Proxy added"}

    def remove_proxy(self, proxy_url):
        proxies = self.get_proxies()
        proxy_url = proxy_url.strip()
        proxies = [p for p in proxies if p.strip() != proxy_url]
        self.update_proxies(proxies)
        return {"status": "success", "message": "Proxy removed"}

    def remove_proxies_bulk(self, proxy_urls):
        """Remove multiple proxies at once."""
        proxies = self.get_proxies()
        # Resilience: strip both sides of comparison
        to_remove = set(url.strip() for url in proxy_urls)
        new_proxies = [p for p in proxies if p.strip() not in to_remove]
        removed = len(proxies) - len(new_proxies)
        self.update_proxies(new_proxies)
        return {"status": "success", "message": f"Removed {removed} proxies"}

    def check_proxy_health(self, proxy_url):
        """Test if a proxy can reach Instagram. Returns (is_up, latency_ms, reason)."""
        try:
            import requests as req
            from instapy.anti_detect import get_random_user_agent
            proxies = {"http": proxy_url, "https": proxy_url}
            headers = {
                "User-Agent": get_random_user_agent(),
                "Accept-Language": "en-US,en;q=0.9",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            }
            start = time.time()
            response = req.get(
                "https://www.instagram.com",
                proxies=proxies,
                headers=headers,
                timeout=12,
                allow_redirects=True
            )
            latency = round((time.time() - start) * 1000)
            if response.status_code == 200:
                return True, latency, "OK"
            else:
                return False, latency, f"HTTP {response.status_code}"
        except req.exceptions.ProxyError as e:
            return False, None, "Proxy Error"
        except req.exceptions.ConnectTimeout:
            return False, None, "Connect Timeout"
        except req.exceptions.ReadTimeout:
            return False, None, "Read Timeout"
        except req.exceptions.ConnectionError:
            return False, None, "Connection Failed"
        except Exception as e:
            return False, None, str(e)[:40]

    def check_all_proxies(self):
        """Check health of all proxies and return detailed results."""
        proxies = self.get_proxies()
        if not proxies:
            return {"score": 0, "details": []}
        results = []
        for p in proxies:
            is_up, latency, reason = self.check_proxy_health(p)
            results.append({
                "url": p,
                "status": "Online" if is_up else "Offline",
                "latency": latency,
                "reason": reason
            })
        healthy = sum(1 for r in results if r['status'] == 'Online')
        score = (healthy / len(proxies) * 100) if proxies else 0
        return {"score": score, "details": results}

    # --- CONFIG ---

    def get_config(self):
        return self.storage.get('config') or {}

    def update_config(self, config):
        current = self.get_config()
        current.update(config)
        self.storage.set('config', current)

    # --- TASK TRACKING ---

    def get_tasks(self):
        return self.storage.get('tasks') or {}

    def update_tasks(self, tasks):
        self.storage.set('tasks', tasks)

    def create_task(self, task_type, target_url, worker_count, accounts_used):
        task_id = str(uuid.uuid4())[:8]
        task = {
            "id": task_id,
            "type": task_type,
            "target_url": target_url,
            "worker_count": worker_count,
            "accounts_used": accounts_used,
            "status": "running",
            "progress": 0,
            "completed": 0,
            "failed": 0,
            "started_at": datetime.now().isoformat(),
            "finished_at": None,
            "log": [],
        }
        tasks = self.get_tasks()
        tasks[task_id] = task
        self.update_tasks(tasks)
        self.task_status[task_id] = task
        return task_id

    def update_task_progress(self, task_id, completed=0, failed=0, log_msg=None):
        with self._lock:
            tasks = self.get_tasks()
            task = tasks.get(task_id)
            if not task:
                return
            task["completed"] = task.get("completed", 0) + completed
            task["failed"] = task.get("failed", 0) + failed
            task["progress"] = round((task["completed"] + task["failed"]) / max(task["worker_count"], 1) * 100)
            if log_msg:
                task.setdefault("log", []).append(f"[{datetime.now().strftime('%H:%M:%S')}] {log_msg}")
            if task["progress"] >= 100:
                task["status"] = "completed"
                task["finished_at"] = datetime.now().isoformat()
            tasks[task_id] = task
            self.update_tasks(tasks)
            self.task_status[task_id] = task

    def get_task_status(self, task_id):
        if task_id in self.task_status:
            return self.task_status[task_id]
        tasks = self.get_tasks()
        return tasks.get(task_id)

    # --- STATS ---

    def get_stats(self):
        stats = self.storage.get('stats') or {"total_views": 0, "total_likes": 0, "total_sessions": 0}
        accounts = self.get_accounts()
        proxies = self.get_proxies()
        active = len([p for p in self.active_processes.values() if p.is_alive()])
        return {
            "total_views": stats.get("total_views", 0),
            "total_likes": stats.get("total_likes", 0),
            "total_sessions": stats.get("total_sessions", 0),
            "active_threads": active,
            "accounts_count": len(accounts),
            "proxy_count": len(proxies),
        }

    def increment_stat(self, key, amount=1):
        self.storage.incr(key, amount)

    # --- VERIFY ACCOUNT ---

    def verify_login(self, username, password, proxy=None):
        """Verify an account can log in. Returns True/False."""
        print(f"[Verify] Checking {username}...")
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC
            from instapy.anti_detect import get_stealth_chrome_options, apply_stealth_settings

            from utils.proxy_auth import setup_proxy_for_chrome

            options = Options()
            options = get_stealth_chrome_options(options)
            proxy_ext_path = None
            if proxy:
                proxy_ext_path = setup_proxy_for_chrome(options, proxy)

            browser = webdriver.Chrome(options=options)
            apply_stealth_settings(browser)

            browser.get('https://www.instagram.com/accounts/login/')
            time.sleep(3)

            try:
                user_input = WebDriverWait(browser, 10).until(
                    EC.presence_of_element_located((By.NAME, "username"))
                )
                pass_input = browser.find_element(By.NAME, "password")
                user_input.clear()
                user_input.send_keys(username)
                time.sleep(1)
                pass_input.clear()
                pass_input.send_keys(password)

                login_btn = WebDriverWait(browser, 10).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']"))
                )
                login_btn.click()
                time.sleep(5)

                # Check if login succeeded
                current_url = browser.current_url
                page_source = browser.page_source.lower()
                success = (
                    'accounts/onetap' in current_url or
                    'challenge' in current_url or
                    'save login info' in page_source or
                    'not now' in page_source or
                    '/accounts/login/' not in current_url
                )
                browser.quit()
                return success
            except Exception as e:
                print(f"[Verify] Element error for {username}: {e}")
                browser.quit()
                return False
        except Exception as e:
            print(f"[Verify] Failed for {username}: {e}")
            return False

    # --- VIEW BOOSTING ENGINE ---


    # --- BOOST LAUNCHERS ---

    def launch_view_boost(self, target_url, worker_count=1, account_usernames=None, auto_like=False):
        """
        Launch a view boost campaign.
        - Multi-account mode: each worker uses a different account + proxy
        - Single-account mode: one account rotates through multiple proxies
        """
        accounts = self.get_accounts()
        proxies = self.get_proxies()
        config = self.get_config()
        config['auto_like'] = auto_like

        # Filter to active accounts
        active_accounts = [a for a in accounts if a.get('status', 'Active') == 'Active']
        if not active_accounts:
            return {"status": "error", "message": "No active accounts available"}

        # Determine which accounts to use
        if account_usernames:
            selected = [a for a in active_accounts if a['username'] in account_usernames]
        else:
            selected = active_accounts[:worker_count]

        if not selected:
            return {"status": "error", "message": "No matching active accounts"}

        # Create task
        task_id = self.create_task(
            task_type="view_boost",
            target_url=target_url,
            worker_count=worker_count,
            accounts_used=[a['username'] for a in selected]
        )

        # Launch workers
        stagger = config.get('stagger_workers', True)
        rotation_mode = config.get('rotation_mode', 'round_robin')
        launched = 0

        for i in range(worker_count):
            account = selected[i % len(selected)]  # Round-robin if fewer accounts than workers
            proxy = account.get('proxy', '')

            # If no proxy assigned to account, use the rotator
            if not proxy and proxies:
                proxy = self.rotator.next(mode=rotation_mode) or ''

            # Stagger worker launches to avoid detection
            if stagger and i > 0:
                delay = random.uniform(5, 15)
                time.sleep(delay)

            p = multiprocessing.Process(
                target=_view_boost_worker_func,
                args=(task_id, account['username'], account['password'], proxy, target_url, config),
                daemon=True
            )
            p.start()
            self.active_processes[f"{task_id}_{i}"] = p
            launched += 1

        return {
            "status": "success",
            "task_id": task_id,
            "message": f"Launched {launched} workers for view boost",
            "workers": launched
        }

    def launch_single_account_boost(self, target_url, username, proxy_count=1, auto_like=False):
        """
        Launch view boost using a SINGLE account with MULTIPLE proxies.
        Each proxy creates a separate session, appearing as different users.
        """
        accounts = self.get_accounts()
        account = next((a for a in accounts if a['username'] == username), None)
        if not account:
            return {"status": "error", "message": "Account not found"}
        if account.get('status') != 'Active':
            return {"status": "error", "message": "Account is not active"}

        proxies = self.get_proxies()
        if not proxies:
            return {"status": "error", "message": "No proxies available for rotation"}

        config = self.get_config()
        config['auto_like'] = auto_like

        # Select proxies to use
        selected_proxies = proxies[:proxy_count]

        task_id = self.create_task(
            task_type="single_account_boost",
            target_url=target_url,
            worker_count=len(selected_proxies),
            accounts_used=[username]
        )

        launched = 0
        for i, proxy in enumerate(selected_proxies):
            if config.get('stagger_workers', True) and i > 0:
                delay = random.uniform(8, 20)
                time.sleep(delay)

            p = multiprocessing.Process(
                target=_view_boost_worker_func,
                args=(task_id, account['username'], account['password'], proxy, target_url, config),
                daemon=True
            )
            p.start()
            self.active_processes[f"{task_id}_sa_{i}"] = p
            launched += 1

        return {
            "status": "success",
            "task_id": task_id,
            "message": f"Launched {launched} proxy-rotated sessions for {username}",
            "workers": launched
        }

    def launch_like_boost(self, target_url, worker_count=1, account_usernames=None):
        """Launch a like boost campaign (view + like)."""
        return self.launch_view_boost(target_url, worker_count, account_usernames, auto_like=True)

    # --- BOT CONTROL ---

    @staticmethod
    def _kill_process_tree(process):
        """Kill a process and ALL its children (Chrome, chromedriver, etc.).
        On Windows, process.terminate() only kills the Python worker but leaves
        Chrome and chromedriver running as zombie processes."""
        pid = process.pid
        if pid is None:
            return
        try:
            # Try psutil first (best cross-platform approach)
            import psutil
            parent = psutil.Process(pid)
            children = parent.children(recursive=True)
            for child in children:
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass
            parent.kill()
            parent.wait(timeout=5)
            return
        except ImportError:
            pass
        except Exception:
            pass

        # Fallback: platform-specific kill
        if sys.platform == 'win32':
            try:
                # taskkill /T kills the entire process tree
                subprocess.run(
                    ['taskkill', '/F', '/T', '/PID', str(pid)],
                    capture_output=True, timeout=10
                )
                return
            except Exception:
                pass
        else:
            try:
                os.killpg(os.getpgid(pid), signal.SIGKILL)
                return
            except Exception:
                pass

        # Last resort: plain terminate
        try:
            process.terminate()
            process.join(timeout=5)
        except Exception:
            pass

    def stop_task(self, task_id):
        """Stop all workers for a given task."""
        stopped = 0
        keys_to_remove = []
        for key, process in self.active_processes.items():
            if key.startswith(task_id) and process.is_alive():
                self._kill_process_tree(process)
                stopped += 1
                keys_to_remove.append(key)

        for key in keys_to_remove:
            del self.active_processes[key]

        # Update task status
        tasks = self.get_tasks()
        if task_id in tasks:
            tasks[task_id]['status'] = 'stopped'
            tasks[task_id]['finished_at'] = datetime.now().isoformat()
            self.update_tasks(tasks)
            if task_id in self.task_status:
                self.task_status[task_id]['status'] = 'stopped'

        return {"status": "success", "message": f"Stopped {stopped} workers"}

    def stop_all(self):
        """Stop all running workers and update task statuses."""
        stopped = 0
        task_ids_affected = set()
        for key, process in list(self.active_processes.items()):
            if process.is_alive():
                self._kill_process_tree(process)
                stopped += 1
            # Extract task_id from key.
            # Key format: "{task_id}_{i}" or "{task_id}_sa_{i}"
            # task_id is always the first 8 characters (UUID[:8] which is hex + hyphens)
            if len(key) >= 8:
                task_ids_affected.add(key[:8])
        self.active_processes.clear()

        # Update all affected tasks to stopped
        tasks = self.get_tasks()
        for task_id in task_ids_affected:
            if task_id in tasks:
                tasks[task_id]['status'] = 'stopped'
                tasks[task_id]['finished_at'] = datetime.now().isoformat()
                if task_id in self.task_status:
                    self.task_status[task_id]['status'] = 'stopped'
        self.update_tasks(tasks)

        return {"status": "success", "message": f"Stopped {stopped} workers"}

    def get_active_bots(self):
        """Return list of active worker info."""
        active = []
        keys_to_remove = []
        for key, process in self.active_processes.items():
            if process.is_alive():
                # Parse task_id from key: "abc123_0" or "abc123_sa_0"
                # Task IDs are 8 chars, so first 8 chars of key
                task_id = key[:8] if len(key) >= 8 else key.split('_')[0]
                active.append({
                    "key": key,
                    "task_id": task_id,
                    "pid": process.pid,
                })
            else:
                keys_to_remove.append(key)
        for key in keys_to_remove:
            del self.active_processes[key]
        return active

    def cleanup_dead_processes(self):
        """Remove finished processes from tracking."""
        keys_to_remove = [k for k, p in self.active_processes.items() if not p.is_alive()]
        for key in keys_to_remove:
            del self.active_processes[key]
        return len(keys_to_remove)