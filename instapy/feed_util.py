"""Module that handles the like features on the feed"""
import re
from math import ceil
from re import findall

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import NoSuchElementException

from .time_util import sleep
import random

# Modern Instagram uses SVG aria-labels for like buttons, not CSS sprite classes
LIKE_ARIA_LABEL = 'Like'
UNLIKE_ARIA_LABEL = 'Unlike'


def get_like_on_feed(browser, amount):
    '''
        browser - the selenium browser element
        amount - total amount of likes to perform

        --------------------------------------
        The function takes in the total amount of likes to perform
        and then sends buttons to be liked, if it has run out of like
        buttons it will perform a scroll
    '''

    likes_performed = 0

    while likes_performed <= amount:
        # Get like buttons using modern selectors (Selenium 4 style)
        like_buttons = []
        abort = False

        try:
            # Modern Instagram uses SVG with aria-label="Like"
            like_buttons = browser.find_elements(
                By.XPATH,
                "//*[local-name()='svg' and @aria-label='Like']/ancestor::button | "
                "//span[text()='Like']/ancestor::button"
            )
        except Exception as e:
            print('Unable to find the like buttons: {}'.format(e))
            abort = True

        if abort:
            break

        if not like_buttons:
            # No more like buttons visible, try scrolling
            browser.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            sleep(2)
            # Try once more after scroll
            try:
                like_buttons = browser.find_elements(
                    By.XPATH,
                    "//*[local-name()='svg' and @aria-label='Like']/ancestor::button"
                )
            except Exception:
                break
            if not like_buttons:
                break

        for button in like_buttons:
            likes_performed += 1
            if not (likes_performed <= amount):
                print('Performed the required number of likes')
                return
            yield button

        print('---> Total Likes up till now ->', likes_performed)
        browser.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        sleep(random.uniform(1.5, 3.0))
