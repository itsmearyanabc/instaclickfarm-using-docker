"""
Login Utility with Anti-Detection for InstaPy
Handles Instagram login with human-like behavior and stealth measures.
"""

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import time
import random


def login_user(browser, username, password):
    """
    Log in to Instagram with anti-detection measures.
    Uses human-like typing delays and handles common popups.
    Returns True on success, False on failure.
    """
    browser.get('https://www.instagram.com/accounts/login/')
    _human_delay(2, 4)

    try:
        # Wait for login form
        user_input = WebDriverWait(browser, 15).until(
            EC.element_to_be_clickable((By.NAME, "username"))
        )
        pass_input = browser.find_element(By.NAME, "password")

        # Human-like typing for username
        user_input.clear()
        for char in username:
            user_input.send_keys(char)
            time.sleep(random.uniform(0.04, 0.14))
        
        _human_delay(0.5, 1.5)

        # Human-like typing for password
        pass_input.clear()
        for char in password:
            pass_input.send_keys(char)
            time.sleep(random.uniform(0.03, 0.12))

        _human_delay(0.5, 1.0)

        # Click login button
        login_button = WebDriverWait(browser, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']"))
        )
        login_button.click()

        _human_delay(4, 7)

        # Handle "Save Login Info" popup
        try:
            not_now_btn = WebDriverWait(browser, 6).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'Not Now')]"))
            )
            not_now_btn.click()
            _human_delay(1, 3)
        except TimeoutException:
            pass

        # Handle "Turn on Notifications" popup
        try:
            not_now_notif = WebDriverWait(browser, 4).until(
                EC.element_to_be_clickable((By.XPATH, "//button[contains(text(), 'Not Now')]"))
            )
            not_now_notif.click()
            _human_delay(1, 2)
        except TimeoutException:
            pass

        # Verify login success
        try:
            WebDriverWait(browser, 10).until(
                EC.presence_of_element_located((
                    By.CSS_SELECTOR,
                    "svg[aria-label='Home'], svg[aria-label='Search'], "
                    "a[href='/'], a[href='/explore/']"
                ))
            )
            return True
        except TimeoutException:
            # Check URL as fallback
            current_url = browser.current_url
            if '/accounts/login/' not in current_url:
                return True
            # Check page source for indicators
            page = browser.page_source.lower()
            if 'save login info' in page or 'two factor' in page:
                return True
            return False

    except TimeoutException:
        print("Login page did not load or elements not found.")
        return False
    except Exception as e:
        print(f"Error during login: {e}")
        return False


def _human_delay(min_sec=2.0, max_sec=6.0):
    """Sleep for a human-like random duration."""
    raw = random.betavariate(2.0, 2.0)
    delay = min_sec + raw * (max_sec - min_sec)
    time.sleep(delay)
    return delay