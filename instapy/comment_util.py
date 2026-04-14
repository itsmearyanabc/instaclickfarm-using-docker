# -*- coding: utf-8 -*-
"""Module which handles the commenting features"""
from random import choice

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from .time_util import sleep

try:
    import emoji
    _EMOJI_AVAILABLE = True
except ImportError:
    _EMOJI_AVAILABLE = False


def _process_comment(text):
    """Process emoji in comment text, handling both old and new emoji library APIs."""
    if not _EMOJI_AVAILABLE:
        return text
    try:
        # emoji v2+ API
        text = emoji.demojize(text)
        text = emoji.emojize(text)
    except TypeError:
        try:
            # Fallback for older emoji versions
            text = emoji.demojize(text)
            text = emoji.emojize(text, use_aliases=True)
        except Exception:
            pass
    return text


def comment_image(browser, comments):
    """Posts a random comment on the currently open image."""
    if not comments:
        print(u'--> No comments available to post.')
        return 0

    rand_comment = _process_comment(choice(comments))

    # Try multiple selectors (Instagram updates UI frequently)
    comment_input = None
    selectors = [
        (By.CSS_SELECTOR, 'textarea[placeholder]'),
        (By.XPATH, '//textarea[@placeholder="Add a comment\u2026"]'),
        (By.XPATH, '//textarea[@placeholder="Add a comment..."]'),
        (By.XPATH, '//input[@placeholder="Add a comment\u2026"]'),
        (By.XPATH, '//form//textarea'),
    ]

    for by, selector in selectors:
        try:
            elems = browser.find_elements(by, selector)
            if elems:
                comment_input = elems[0]
                break
        except Exception:
            continue

    if comment_input is None:
        print(u'--> Warning: Comment Action Likely Failed: Comment Element not found')
        return 0

    try:
        # Click to activate the comment box, then type
        comment_input.click()
        sleep(1)
        # Set value via JS + trigger React update
        browser.execute_script(
            "arguments[0].value = arguments[1];",
            comment_input,
            rand_comment + " "
        )
        # Backspace to remove the trailing space and trigger React update
        comment_input.send_keys("\b")
        sleep(0.5)
        comment_input.submit()
    except Exception as e:
        print(u'--> Comment submission error: {}'.format(str(e)[:60]))
        return 0

    print("--> Commented: {}".format(rand_comment.encode('utf-8')))
    sleep(2)

    return 1
