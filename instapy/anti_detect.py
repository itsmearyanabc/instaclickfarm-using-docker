"""
Anti-Detection Module for InstaPy Click Farm
Provides user-agent rotation, viewport randomization, human-like delays,
and fingerprint masking to prevent account bans.
"""

import random
import time

# Pool of realistic user agents (Chrome on various platforms)
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15",
    "Mozilla/5.0 (Linux; Android 14; SM-S928B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_3 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (X11; Linux x86_64; rv:124.0) Gecko/20100101 Firefox/124.0",
]

VIEWPORTS = [
    (1920, 1080), (1366, 768), (1536, 864), (1440, 900),
    (1280, 720), (1600, 900), (1280, 800), (1024, 768),
    (360, 640), (375, 667), (375, 812), (414, 896),
    (390, 844), (393, 851),
]

# Only English variants — non-English languages break button selectors
# ("Not Now", "Like", etc. won't be found in Japanese/Chinese/etc.)
LANGUAGES = [
    "en-US", "en-GB", "en-CA", "en-AU",
]


def get_random_user_agent():
    return random.choice(USER_AGENTS)


def get_random_viewport():
    return random.choice(VIEWPORTS)


def get_random_language():
    return random.choice(LANGUAGES)


def human_delay(min_sec=2.0, max_sec=6.0):
    """Sleep for a human-like random duration using beta distribution."""
    raw = random.betavariate(2.0, 2.0)
    delay = min_sec + raw * (max_sec - min_sec)
    time.sleep(delay)
    return delay


def human_scroll(browser, min_scrolls=2, max_scrolls=5):
    """Simulate human-like scrolling with natural pauses."""
    num_scrolls = random.randint(min_scrolls, max_scrolls)
    for _ in range(num_scrolls):
        scroll_amount = random.randint(200, 600)
        browser.execute_script(f"window.scrollBy(0, {scroll_amount});")
        human_delay(0.5, 1.5)
    if random.random() < 0.4:
        scroll_up = random.randint(100, 300)
        browser.execute_script(f"window.scrollBy(0, -{scroll_up});")
        human_delay(0.3, 1.0)


def human_type(element, text):
    """Type text character by character with random delays."""
    for char in text:
        element.send_keys(char)
        delay = random.uniform(0.03, 0.12)
        if random.random() < 0.05:
            delay += random.uniform(0.2, 0.5)
        time.sleep(delay)


def apply_stealth_settings(browser):
    """Apply stealth JS patches to avoid bot detection."""
    stealth_js = """
    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
    Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
    Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
    window.chrome = { runtime: {} };
    const originalQuery = window.navigator.permissions.query;
    window.navigator.permissions.query = (parameters) => (
        parameters.name === 'notifications' ?
            Promise.resolve({ state: Notification.permission }) :
            originalQuery(parameters)
    );
    const getParameter = WebGLRenderingContext.prototype.getParameter;
    WebGLRenderingContext.prototype.getParameter = function(parameter) {
        if (parameter === 37445) return 'Intel Inc.';
        if (parameter === 37446) return 'Intel Iris OpenGL Engine';
        return getParameter.call(this, parameter);
    };
    delete window.cdc_adoQpoasnfa76pfcZLmcfl_Array;
    delete window.cdc_adoQpoasnfa76pfcZLmcfl_Promise;
    delete window.cdc_adoQpoasnfa76pfcZLmcfl_Symbol;
    """
    try:
        browser.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {'source': stealth_js})
    except Exception:
        try:
            browser.execute_script(stealth_js)
        except Exception:
            pass


def get_stealth_chrome_options(options):
    """Configure Chrome options for stealth mode."""
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)
    options.add_experimental_option("prefs", {
        "profile.default_content_setting_values.notifications": 2,
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
    })
    options.add_argument(f"--user-agent={get_random_user_agent()}")
    options.add_argument("--disable-blink-features=AutomationControlled")
    # NOTE: Do NOT add --disable-extensions — it blocks the proxy auth extension
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--lang=en-US")
    return options


def random_session_delay():
    """Wait before starting a new session to avoid pattern detection."""
    delay = random.uniform(3.0, 12.0)
    time.sleep(delay)
    return delay


def cooldown_after_action(action_type="view"):
    """Apply cooldown after an action to prevent rate limiting."""
    cooldowns = {
        "view": (3.0, 8.0),
        "like": (5.0, 15.0),
        "follow": (10.0, 30.0),
        "comment": (15.0, 45.0),
    }
    min_s, max_s = cooldowns.get(action_type, (3.0, 8.0))
    return human_delay(min_s, max_s)