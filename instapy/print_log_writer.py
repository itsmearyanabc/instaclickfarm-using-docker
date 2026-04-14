"""Module only used to log the number of followers to a file"""
import os
from datetime import datetime
from selenium.webdriver.common.by import By
from selenium.common.exceptions import NoSuchElementException


def log_follower_num(browser, username):
    """Prints and logs the current number of followers to a separate file"""
    os.makedirs('./logs', exist_ok=True)
    try:
        browser.get('https://www.instagram.com/' + username)
        import time
        time.sleep(3)

        # Modern approach: try multiple selector strategies
        followed_by = None

        # Strategy 1: Try via page's JSON data
        try:
            followed_by = browser.execute_script(
                "return window._sharedData?.entry_data?.ProfilePage?.[0]?.graphql?.user?.edge_followed_by?.count"
            )
        except Exception:
            pass

        # Strategy 2: Try CSS selector on the stats
        if not followed_by:
            try:
                stats = browser.find_elements(By.CSS_SELECTOR, 'header section ul li')
                if len(stats) >= 2:
                    # Followers is the second stat item
                    span = stats[1].find_element(By.TAG_NAME, 'span')
                    text = span.get_attribute('title') or span.text
                    text = text.strip().replace(',', '').replace('.', '')
                    if text.isdigit():
                        followed_by = int(text)
            except Exception:
                pass

        # Strategy 3: Try meta description
        if not followed_by:
            try:
                meta = browser.find_element(By.CSS_SELECTOR, 'meta[name="description"]')
                content = meta.get_attribute('content') or ''
                import re
                match = re.search(r'([\d,]+)\s+Followers', content)
                if match:
                    followed_by = int(match.group(1).replace(',', ''))
            except Exception:
                pass

        with open('./logs/followerNum.txt', 'a') as numFile:
            numFile.write('{:%Y-%m-%d %H:%M} {}\n'.format(datetime.now(), followed_by or 0))

    except Exception as e:
        print(f"[log_follower_num] Error: {e}")


def log_followed_pool(login, followed):
    """Prints and logs the followed user to a separate file"""
    os.makedirs('./logs', exist_ok=True)
    try:
        with open('./logs/' + login + '_followedPool.csv', 'a') as followPool:
            followPool.write(followed + ",\n")
    except BaseException as e:
        print("log_followed_pool error \n", str(e))
