"""
Instagram Account Creator - Core Logic
Uses Selenium to automate the signup process.
Handles authenticated proxies via Chrome extension.
"""

import time
import random
import json
import os
import sys
import zipfile
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils.identity import generate_identity
from utils.tempmail import TempMail


DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
ACCOUNTS_FILE = DATA_DIR / "created_accounts.txt"
LOG_FILE = DATA_DIR / "creation_log.json"
SCREENSHOT_DIR = DATA_DIR / "debug_screenshots"
SCREENSHOT_DIR.mkdir(exist_ok=True)


def load_log():
    if LOG_FILE.exists():
        with open(LOG_FILE, "r") as f:
            return json.load(f)
    return []


def save_log(entries):
    with open(LOG_FILE, "w") as f:
        json.dump(entries, f, indent=2)


def append_account(username, password, email, proxy=""):
    """Append successfully created account to txt file."""
    with open(ACCOUNTS_FILE, "a") as f:
        f.write(f"{username}:{password}:{email}\n")


def human_type(element, text, delay_min=0.05, delay_max=0.18):
    """Type each character with a random delay."""
    for char in text:
        element.send_keys(char)
        time.sleep(random.uniform(delay_min, delay_max))


def human_delay(min_sec=1.5, max_sec=4.0):
    time.sleep(random.uniform(min_sec, max_sec))


def parse_proxy(proxy_url):
    """
    Parse proxy URL into components.
    Supports: http://user:pass@host:port, http://host:port, host:port
    Returns: (scheme, host, port, username, password)
    """
    url = proxy_url.strip()
    scheme = "http"
    if "://" in url:
        scheme, url = url.split("://", 1)

    username = password = None
    if "@" in url:
        auth, hostport = url.rsplit("@", 1)
        if ":" in auth:
            username, password = auth.split(":", 1)
    else:
        hostport = url

    if ":" in hostport:
        host, port = hostport.rsplit(":", 1)
    else:
        host = hostport
        port = "3128"

    return scheme, host, port, username, password


def create_proxy_auth_extension(scheme, host, port, username, password):
    """
    Create a Chrome extension (.zip) that handles proxy authentication.
    This is the ONLY reliable way to use authenticated proxies in Chrome.
    """
    manifest_json = json.dumps({
        "version": "1.0.0",
        "manifest_version": 2,
        "name": "Proxy Auth",
        "permissions": [
            "proxy",
            "tabs",
            "unlimitedStorage",
            "storage",
            "<all_urls>",
            "webRequest",
            "webRequestBlocking"
        ],
        "background": {
            "scripts": ["background.js"]
        },
        "minimum_chrome_version": "22.0.0"
    })

    background_js = """
    var config = {
        mode: "fixed_servers",
        rules: {
            singleProxy: {
                scheme: "%s",
                host: "%s",
                port: parseInt(%s)
            },
            bypassList: ["localhost"]
        }
    };

    chrome.proxy.settings.set({value: config, scope: "regular"}, function() {});

    function callbackFn(details) {
        return {
            authCredentials: {
                username: "%s",
                password: "%s"
            }
        };
    }

    chrome.webRequest.onAuthRequired.addListener(
        callbackFn,
        {urls: ["<all_urls>"]},
        ['blocking']
    );
    """ % (scheme, host, port, username, password)

    # Create temp directory for the extension
    ext_dir = tempfile.mkdtemp(prefix="proxy_auth_")
    ext_path = os.path.join(ext_dir, "proxy_auth.zip")

    with zipfile.ZipFile(ext_path, 'w') as zp:
        zp.writestr("manifest.json", manifest_json)
        zp.writestr("background.js", background_js)

    return ext_path


def create_account(proxy=None, status_callback=None):
    """
    Main account creation function.
    Returns dict: {success, username, password, email, error}
    """

    def log(msg):
        if status_callback:
            status_callback(msg)
        print(f"[Creator] {msg}")

    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait, Select
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.common.exceptions import TimeoutException, NoSuchElementException
    except ImportError:
        return {"success": False, "error": "Selenium not installed. Run: pip install selenium"}

    # 1. Generate identity
    identity = generate_identity()
    log(f"Identity: {identity['full_name']} (@{identity['username']})")

    # 2. Create temp email
    mail = TempMail()
    try:
        email = mail.create_inbox()
        log(f"Temp email: {email}")
    except Exception as e:
        return {"success": False, "error": f"Temp email failed: {e}"}

    # 3. Setup browser
    options = Options()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument("--disable-extensions-except")  # Allow our proxy ext
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1366,768")
    options.add_argument(
        "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
    options.add_experimental_option("prefs", {
        "profile.default_content_setting_values.notifications": 2,
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
    })

    proxy_ext_path = None
    if proxy:
        scheme, host, port, username, password = parse_proxy(proxy)
        if username and password:
            # Authenticated proxy — needs extension
            log(f"Using authenticated proxy: {host}:{port} (user: {username[:4]}***)")
            proxy_ext_path = create_proxy_auth_extension(scheme, host, port, username, password)
            options.add_extension(proxy_ext_path)
        else:
            # Simple proxy — use flag
            log(f"Using proxy: {host}:{port}")
            options.add_argument(f"--proxy-server={scheme}://{host}:{port}")

    browser = None
    try:
        browser = webdriver.Chrome(options=options)
        browser.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        })

        # 4. Open signup page
        log("Opening Instagram signup...")
        browser.get("https://www.instagram.com/accounts/emailsignup/")
        human_delay(4, 7)

        # Debug: log current URL and page title
        log(f"Page loaded: {browser.current_url}")
        log(f"Title: {browser.title}")

        # Accept cookies if prompted (multiple selectors)
        try:
            cookie_selectors = [
                "//button[contains(text(), 'Allow')]",
                "//button[contains(text(), 'Accept')]",
                "//button[contains(text(), 'essential')]",
                "//button[contains(text(), 'Only allow essential cookies')]",
                "//button[contains(text(), 'Decline')]",
            ]
            for sel in cookie_selectors:
                try:
                    cookie_btn = WebDriverWait(browser, 3).until(
                        EC.element_to_be_clickable((By.XPATH, sel))
                    )
                    cookie_btn.click()
                    log("Dismissed cookie popup")
                    human_delay(1, 2)
                    break
                except TimeoutException:
                    continue
        except Exception:
            pass

        # 5. Fill email — try multiple selectors
        log("Looking for signup form...")
        email_field = None
        email_selectors = [
            (By.NAME, "emailOrPhone"),
            (By.CSS_SELECTOR, "input[name='emailOrPhone']"),
            (By.CSS_SELECTOR, "input[aria-label*='email' i]"),
            (By.CSS_SELECTOR, "input[aria-label*='phone' i]"),
            (By.CSS_SELECTOR, "input[aria-label*='Mobile' i]"),
            (By.CSS_SELECTOR, "input[type='email']"),
            (By.XPATH, "//input[@name='emailOrPhone']"),
            (By.XPATH, "//input[contains(@aria-label, 'email') or contains(@aria-label, 'Email')]"),
            (By.XPATH, "//input[contains(@aria-label, 'Mobile') or contains(@aria-label, 'mobile')]"),
            (By.XPATH, "//input[contains(@aria-label, 'Phone') or contains(@aria-label, 'phone')]"),
        ]

        for by, selector in email_selectors:
            try:
                email_field = WebDriverWait(browser, 5).until(
                    EC.presence_of_element_located((by, selector))
                )
                if email_field and email_field.is_displayed():
                    log(f"Found email field via: {selector}")
                    break
                email_field = None
            except TimeoutException:
                continue

        if not email_field:
            # Last resort: find all visible input fields
            log("Standard selectors failed. Searching all inputs...")
            all_inputs = browser.find_elements(By.CSS_SELECTOR, "input[type='text'], input[type='email'], input:not([type])")
            visible_inputs = [inp for inp in all_inputs if inp.is_displayed()]
            log(f"Found {len(visible_inputs)} visible input fields")

            if visible_inputs:
                email_field = visible_inputs[0]
                log(f"Using first visible input: name={email_field.get_attribute('name')} aria-label={email_field.get_attribute('aria-label')}")
            else:
                # Save screenshot for debugging
                ss_path = str(SCREENSHOT_DIR / f"fail_{datetime.now().strftime('%H%M%S')}.png")
                browser.save_screenshot(ss_path)
                log(f"Screenshot saved: {ss_path}")
                page_text = browser.page_source[:500]
                log(f"Page preview: {page_text[:200]}")
                return {
                    "success": False,
                    "username": identity["username"],
                    "password": identity["password"],
                    "email": email,
                    "error": f"Could not find signup form. URL: {browser.current_url}"
                }

        log("Filling email...")
        email_field.clear()
        human_type(email_field, email)
        human_delay(0.5, 1.5)

        # 6. Fill full name
        log("Filling full name...")
        name_field = None
        name_selectors = [
            (By.NAME, "fullName"),
            (By.CSS_SELECTOR, "input[name='fullName']"),
            (By.CSS_SELECTOR, "input[aria-label*='name' i]"),
            (By.CSS_SELECTOR, "input[aria-label*='Full' i]"),
        ]
        for by, selector in name_selectors:
            try:
                name_field = WebDriverWait(browser, 5).until(
                    EC.presence_of_element_located((by, selector))
                )
                if name_field and name_field.is_displayed():
                    break
                name_field = None
            except TimeoutException:
                continue

        if name_field:
            name_field.clear()
            human_type(name_field, identity["full_name"])
            human_delay(0.5, 1.5)
        else:
            log("Full name field not found — skipping")

        # 7. Fill username
        log(f"Setting username: {identity['username']}")
        uname_field = None
        uname_selectors = [
            (By.NAME, "username"),
            (By.CSS_SELECTOR, "input[name='username']"),
            (By.CSS_SELECTOR, "input[aria-label*='Username' i]"),
        ]
        for by, selector in uname_selectors:
            try:
                uname_field = WebDriverWait(browser, 5).until(
                    EC.presence_of_element_located((by, selector))
                )
                if uname_field and uname_field.is_displayed():
                    break
                uname_field = None
            except TimeoutException:
                continue

        if uname_field:
            uname_field.clear()
            human_type(uname_field, identity["username"])
            human_delay(1, 2.5)

            # Check if username taken
            try:
                taken = browser.find_element(By.XPATH, "//*[contains(text(), 'not available') or contains(text(), 'taken')]")
                identity["username"] = identity["username"][:22] + str(random.randint(100, 999))
                uname_field.clear()
                human_type(uname_field, identity["username"])
                human_delay(1, 2)
            except NoSuchElementException:
                pass
        else:
            log("Username field not found — skipping")

        # 8. Fill password
        log("Setting password...")
        pwd_field = None
        pwd_selectors = [
            (By.NAME, "password"),
            (By.CSS_SELECTOR, "input[name='password']"),
            (By.CSS_SELECTOR, "input[type='password']"),
            (By.CSS_SELECTOR, "input[aria-label*='Password' i]"),
        ]
        for by, selector in pwd_selectors:
            try:
                pwd_field = WebDriverWait(browser, 5).until(
                    EC.presence_of_element_located((by, selector))
                )
                if pwd_field and pwd_field.is_displayed():
                    break
                pwd_field = None
            except TimeoutException:
                continue

        if pwd_field:
            pwd_field.clear()
            human_type(pwd_field, identity["password"])
            human_delay(0.5, 1.5)
        else:
            log("Password field not found")
            ss_path = str(SCREENSHOT_DIR / f"nopwd_{datetime.now().strftime('%H%M%S')}.png")
            browser.save_screenshot(ss_path)
            return {
                "success": False, "error": "Could not find password field",
                "username": identity["username"], "password": identity["password"], "email": email
            }

        # 9. Submit signup form
        log("Submitting signup form...")
        try:
            submit_btn = WebDriverWait(browser, 10).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']"))
            )
            submit_btn.click()
        except TimeoutException:
            # Try any button with "Sign up" text
            try:
                signup_btn = browser.find_element(By.XPATH, "//button[contains(text(), 'Sign up') or contains(text(), 'Next')]")
                signup_btn.click()
            except Exception:
                log("Submit button not found")
        human_delay(3, 5)

        # 10. Birthday page
        log("Checking for birthday page...")
        try:
            month_select = WebDriverWait(browser, 8).until(EC.presence_of_element_located(
                (By.CSS_SELECTOR, "select[title='Month:'], select[aria-label='Month:'], select[title='Month']")
            ))
            Select(month_select).select_by_value(identity["birthday"]["month"])
            human_delay(0.3, 0.8)

            day_select = browser.find_element(By.CSS_SELECTOR,
                "select[title='Day:'], select[aria-label='Day:'], select[title='Day']")
            Select(day_select).select_by_value(identity["birthday"]["day"])
            human_delay(0.3, 0.8)

            year_select = browser.find_element(By.CSS_SELECTOR,
                "select[title='Year:'], select[aria-label='Year:'], select[title='Year']")
            Select(year_select).select_by_value(identity["birthday"]["year"])
            human_delay(0.5, 1.5)

            next_btn = WebDriverWait(browser, 5).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']"))
            )
            next_btn.click()
            log("Birthday submitted")
            human_delay(3, 5)
        except TimeoutException:
            log("No birthday page — continuing")

        # 11. Wait for verification code
        log("Waiting for verification email (up to 120 seconds)...")
        code = mail.wait_for_code(timeout=120, poll_interval=5)

        if not code:
            ss_path = str(SCREENSHOT_DIR / f"nocode_{datetime.now().strftime('%H%M%S')}.png")
            browser.save_screenshot(ss_path)
            log(f"No code received. Screenshot: {ss_path}")
            return {
                "success": False,
                "username": identity["username"],
                "password": identity["password"],
                "email": email,
                "error": "No verification code received (timeout 120s)"
            }

        log(f"Got verification code: {code}")

        # 12. Enter verification code
        try:
            code_selectors = [
                "input[name='email_confirmation_code']",
                "input[aria-label*='code' i]",
                "input[aria-label*='Confirmation' i]",
                "input[placeholder*='code' i]",
                "input[name='confirmationCode']",
            ]
            code_field = None
            for sel in code_selectors:
                try:
                    code_field = WebDriverWait(browser, 5).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, sel))
                    )
                    if code_field and code_field.is_displayed():
                        break
                    code_field = None
                except TimeoutException:
                    continue

            if code_field:
                code_field.clear()
                human_type(code_field, code, delay_min=0.1, delay_max=0.3)
                human_delay(0.5, 1.5)
                confirm_btn = WebDriverWait(browser, 8).until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']"))
                )
                confirm_btn.click()
                human_delay(4, 7)
                log("Verification code submitted")
            else:
                log("Code input field not found — account may be created anyway")
        except Exception as e:
            log(f"Code entry error: {str(e)[:60]}")

        # 13. Check success
        current_url = browser.current_url
        success = (
            "accounts/emailsignup" not in current_url and
            "challenge" not in current_url
        ) or "onetap" in current_url

        ss_path = str(SCREENSHOT_DIR / f"result_{datetime.now().strftime('%H%M%S')}.png")
        browser.save_screenshot(ss_path)

        if success:
            log(f"✅ Account created: {identity['username']}")
            append_account(identity["username"], identity["password"], email, proxy or "")
            return {
                "success": True,
                "username": identity["username"],
                "password": identity["password"],
                "email": email,
                "error": None
            }
        else:
            log(f"Signup unclear. URL: {current_url}. Screenshot: {ss_path}")
            return {
                "success": False,
                "username": identity["username"],
                "password": identity["password"],
                "email": email,
                "error": f"Signup may have failed. Final URL: {current_url}"
            }

    except Exception as e:
        # Save debug screenshot
        try:
            if browser:
                ss_path = str(SCREENSHOT_DIR / f"crash_{datetime.now().strftime('%H%M%S')}.png")
                browser.save_screenshot(ss_path)
                log(f"Crash screenshot: {ss_path}")
        except Exception:
            pass

        return {
            "success": False,
            "error": f"{type(e).__name__}: {str(e)[:100]}",
            "username": identity.get("username", ""),
            "password": identity.get("password", ""),
            "email": email if "email" in dir() else ""
        }
    finally:
        try:
            if browser:
                browser.quit()
        except Exception:
            pass
        try:
            mail.delete_inbox()
        except Exception:
            pass
        # Clean up proxy extension temp file
        if proxy_ext_path:
            try:
                import shutil
                shutil.rmtree(os.path.dirname(proxy_ext_path), ignore_errors=True)
            except Exception:
                pass
