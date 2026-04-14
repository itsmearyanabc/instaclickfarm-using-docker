"""
Like Utility for InstaPy - Updated with modern Selenium selectors
Handles liking posts with anti-detection measures.
"""

import re
import random
import time
from math import ceil
from re import findall

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException


def get_links_for_tag(browser, tag, amount, media=None):
    """Fetches links for a given tag."""
    if media is None:
        media = ['', 'Post', 'Video']
    elif media == 'Photo':
        media = ['', 'Post']
    else:
        media = [media]

    browser.get('https://www.instagram.com/explore/tags/'
                + (tag[1:] if tag[:1] == '#' else tag))
    _sleep(2)

    body_elem = browser.find_element(By.TAG_NAME, 'body')
    _sleep(2)

    # Scroll to load more
    abort = True
    try:
        load_button = body_elem.find_element(
            By.CSS_SELECTOR, 'a[href*="/explore/tags/"]'
        )
    except NoSuchElementException:
        print('Load button not found, working with current images!')
    else:
        abort = False
        body_elem.send_keys(Keys.END)
        _sleep(2)
        try:
            load_button.click()
        except Exception:
            pass

    body_elem.send_keys(Keys.HOME)
    _sleep(1)

    # Get links
    main_elem = browser.find_element(By.TAG_NAME, 'main')
    link_elems = main_elem.find_elements(By.TAG_NAME, 'a')
    total_links = len(link_elems)
    links = [link_elem.get_attribute('href') for link_elem in link_elems
             if link_elem.text in media]
    filtered_links = len(links)

    while (filtered_links < amount) and not abort:
        amount_left = amount - filtered_links
        new_per_page = ceil(12 * filtered_links / max(total_links, 1))
        if new_per_page == 0:
            new_per_page = 1
        new_needed = int(ceil(amount_left / new_per_page))
        if new_needed > 12:
            new_needed = 12

        for i in range(new_needed):
            before_load = total_links
            body_elem.send_keys(Keys.END)
            _sleep(1)
            body_elem.send_keys(Keys.HOME)
            _sleep(1)
            link_elems = main_elem.find_elements(By.TAG_NAME, 'a')
            total_links = len(link_elems)
            abort = (before_load == total_links)
            if abort:
                break

        links = [link_elem.get_attribute('href') for link_elem in link_elems
                 if link_elem.text in media]
        filtered_links = len(links)

    return links[:amount]


def like_image(browser):
    """
    Likes the currently opened post.
    Updated with modern selectors for current Instagram UI.
    Returns True if liked, False if already liked or failed.
    """
    try:
        # Try multiple selectors for the like button (Instagram updates UI frequently)
        like_selectors = [
            "//span[text()='Like']",
            "//button[contains(@class, '_acan')]",
            "//div[@role='button']//span[text()='Like']",
            "//section//button//span[@aria-label='Like']",
            "//button//div//span[@aria-label='Like']",
            "//*[local-name()='svg' and @aria-label='Like']",
        ]

        unlike_selectors = [
            "//span[text()='Unlike']",
            "//button[contains(@class, '_acan') and contains(@class, '_acap')]",
            "//div[@role='button']//span[text()='Unlike']",
            "//*[local-name()='svg' and @aria-label='Unlike']",
        ]

        # Check if already liked
        for selector in unlike_selectors:
            try:
                unlike_elems = browser.find_elements(By.XPATH, selector)
                if unlike_elems:
                    print('--> Already Liked!')
                    return False
            except Exception:
                continue

        # Try to find and click like button
        for selector in like_selectors:
            try:
                like_elems = browser.find_elements(By.XPATH, selector)
                if like_elems:
                    # Try clicking the parent button
                    parent = like_elems[0]
                    for _ in range(3):  # Try up to 3 levels up
                        try:
                            parent = parent.find_element(By.XPATH, '..')
                            if parent.tag_name == 'button' or parent.get_attribute('role') == 'button':
                                parent.click()
                                print('--> Image Liked!')
                                _sleep(random.uniform(1.5, 3.0))
                                return True
                        except Exception:
                            continue

                    # Direct click as fallback
                    like_elems[0].click()
                    print('--> Image Liked!')
                    _sleep(random.uniform(1.5, 3.0))
                    return True
            except Exception:
                continue

        # Try CSS selector approach
        try:
            like_btn = browser.find_element(
                By.CSS_SELECTOR,
                'button[type="button"] span[dir="auto"]'
            )
            like_btn.click()
            print('--> Image Liked (CSS fallback)!')
            _sleep(random.uniform(1.5, 3.0))
            return True
        except Exception:
            pass

        print('--> Like button not found!')
        return False

    except Exception as e:
        print(f'--> Like error: {str(e)[:60]}')
        return False


def get_tags(browser, url):
    """Gets all the tags from a post URL."""
    browser.get(url)
    _sleep(2)

    try:
        # Try modern approach
        caption = browser.execute_script("""
            try {
                const articles = document.querySelectorAll('article');
                if (articles.length > 0) {
                    const spans = articles[0].querySelectorAll('span');
                    for (const span of spans) {
                        if (span.textContent.includes('#')) {
                            return span.textContent;
                        }
                    }
                }
                return '';
            } catch(e) { return ''; }
        """)
        if caption:
            return findall(r'#\w*', caption)
    except Exception:
        pass

    # Fallback to legacy method
    try:
        graphql = browser.execute_script(
            "return ('graphql' in (window._sharedData?.entry_data?.PostPage?.[0] || {}))"
        )
        if graphql:
            image_text = browser.execute_script(
                "return window._sharedData.entry_data.PostPage[0].graphql.shortcode_media.edge_media_to_caption.edges[0].node.text"
            )
        else:
            image_text = browser.execute_script(
                "return window._sharedData.entry_data.PostPage[0].media.caption.text"
            )
        if image_text:
            return findall(r'#\w*', image_text)
    except Exception:
        pass

    return []


def check_link(browser, link, dont_like, ignore_if_contains, ignore_users, username,
               like_by_followers_upper_limit, like_by_followers_lower_limit):
    """
    Checks if a link is appropriate to like.
    Returns (inappropriate, user_name, is_video, reason).
    """
    browser.get(link)
    _sleep(2)

    # Get user who posted
    user_name = ''
    try:
        user_elem = browser.find_element(By.CSS_SELECTOR, 'article header a[href*="/"]')
        user_name = user_elem.text.strip()
    except Exception:
        try:
            user_elem = browser.find_element(By.XPATH, '//header//a')
            user_name = user_elem.text.strip()
        except Exception:
            pass

    # Check if it's a video
    is_video = False
    try:
        video_elems = browser.find_elements(By.CSS_SELECTOR, 'video')
        if video_elems:
            is_video = True
    except Exception:
        pass

    # Get caption text for checking
    caption_text = ''
    try:
        captions = browser.find_elements(By.CSS_SELECTOR, 'article span, article div[role="button"] span')
        for cap in captions:
            text = cap.text or ''
            if len(text) > 20:
                caption_text = text.lower()
                break
    except Exception:
        pass

    # Check restrictions
    reason = ''

    # Check dont_like tags
    for tag in dont_like:
        if tag.lower() in caption_text:
            reason = f'Inappropriate content: {tag}'
            return True, user_name, is_video, reason

    # Check ignore_if_contains
    for word in ignore_if_contains:
        if word.lower() in caption_text:
            return False, user_name, is_video, ''

    # Check ignore_users
    if user_name in ignore_users:
        reason = f'User {user_name} is in ignore list'
        return True, user_name, is_video, reason

    # Check own posts
    if user_name == username:
        reason = 'Own post'
        return True, user_name, is_video, reason

    return False, user_name, is_video, reason


def get_links_for_location(browser, location, amount, media=None):
    """Fetches links for a given location."""
    if media is None:
        media = ['', 'Post', 'Video']
    elif media == 'Photo':
        media = ['', 'Post']
    else:
        media = [media]

    browser.get('https://www.instagram.com/explore/locations/' + str(location))
    _sleep(2)

    body_elem = browser.find_element(By.TAG_NAME, 'body')
    _sleep(1)

    # Scroll to load more
    try:
        load_button = body_elem.find_element(
            By.CSS_SELECTOR, 'a[href*="/explore/locations/"]'
        )
        body_elem.send_keys(Keys.END)
        _sleep(2)
        try:
            load_button.click()
        except Exception:
            pass
    except NoSuchElementException:
        pass

    body_elem.send_keys(Keys.HOME)
    _sleep(1)

    # Get links
    main_elem = browser.find_element(By.TAG_NAME, 'main')
    link_elems = main_elem.find_elements(By.TAG_NAME, 'a')
    links = [link_elem.get_attribute('href') for link_elem in link_elems
             if link_elem.text in media]

    return links[:amount]


def _sleep(seconds):
    """Sleep with small random jitter for anti-detection."""
    jitter = random.uniform(0, 0.5)
    time.sleep(seconds + jitter)
