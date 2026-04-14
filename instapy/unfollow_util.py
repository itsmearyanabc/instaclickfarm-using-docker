"""Module which handles the follow features like unfollowing and following"""
import json
import csv
import os
from .time_util import sleep
from random import randint
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from .util import delete_line_from_file
from .util import scroll_bottom
from .print_log_writer import log_followed_pool


def set_automated_followed_pool(username):
    automatedFollowedPool = []
    try:
        filepath = './logs/' + username + '_followedPool.csv'
        if not os.path.exists(filepath):
            return automatedFollowedPool
        with open(filepath) as followedPoolFile:
            reader = csv.reader(followedPoolFile)
            automatedFollowedPool = [row[0] for row in reader if row]

        print("Number of people followed automatically remaining: {}".format(len(automatedFollowedPool)))

    except BaseException as e:
        print("set_automated_followed_pool error \n", str(e))

    return automatedFollowedPool


def unfollow(browser, username, amount, dont_include, onlyInstapyFollowed, automatedFollowedPool):
    """unfollows the given amount of users"""
    unfollowNum = 0

    browser.get('https://www.instagram.com/' + username)
    sleep(3)

    # Check following count via JS (modern Instagram doesn't expose _sharedData)
    allfollowing = 0
    try:
        # Try finding the following count via modern selectors
        following_elem = browser.find_element(
            By.XPATH,
            "//a[contains(@href, '/following/')]/span | //li[3]//span[@class]"
        )
        text = following_elem.text.strip().replace(',', '').replace('.', '')
        if text:
            allfollowing = int(text.replace('k', '00').replace('m', '00000'))
    except Exception:
        try:
            # Fallback: count via page structure
            stats = browser.find_elements(By.CSS_SELECTOR, 'header section ul li')
            if len(stats) >= 3:
                span = stats[2].find_element(By.TAG_NAME, 'span')
                text = span.text.strip().replace(',', '').replace('.', '')
                allfollowing = int(text) if text.isdigit() else 50
            else:
                allfollowing = 50  # Default so we can attempt to proceed
        except Exception:
            allfollowing = 50

    # throw RuntimeWarning if we are following 0 people
    if allfollowing == 0:
        raise RuntimeWarning('There are 0 people to unfollow')

    # Click following link
    try:
        following_link = browser.find_elements(By.XPATH, '//header/div[2]//li[3]')
        if following_link:
            following_link[0].click()
        else:
            # Try modern selector
            following_btn = browser.find_element(
                By.XPATH, "//a[contains(@href, '/following/')]"
            )
            following_btn.click()
    except BaseException as e:
        print("following_link error \n", str(e))

    sleep(2)

    # find dialog box - try multiple selectors for different Instagram versions
    dialog = None
    dialog_selectors = [
        '/html/body/div[3]/div/div[2]/div/div[2]',
        '//div[@role="dialog"]',
        '//div[contains(@class, "_aano")]',
    ]
    for sel in dialog_selectors:
        try:
            if sel.startswith('//'):
                dialog = browser.find_element(By.XPATH, sel)
            else:
                dialog = browser.find_element(By.XPATH, sel)
            break
        except NoSuchElementException:
            continue

    if dialog is None:
        print("Could not find following dialog, aborting unfollow.")
        return 0

    # scroll down the page
    scroll_bottom(browser, dialog, allfollowing)

    # get persons and unfollow buttons
    person_list_a = dialog.find_elements(By.TAG_NAME, "a")
    person_list = []

    for person in person_list_a:
        if person and hasattr(person, 'text') and person.text:
            person_list.append(person.text)

    follow_buttons = dialog.find_elements(By.TAG_NAME, 'button')
    automatedFollowedPoolLength = len(automatedFollowedPool)

    # unfollow loop
    try:
        hasSlept = False

        for button, person in zip(follow_buttons, person_list):
            if unfollowNum >= amount:
                print("--> Total unfollowNum reached it's amount given ", unfollowNum)
                break

            if onlyInstapyFollowed == True and unfollowNum >= automatedFollowedPoolLength:
                print("--> Total unfollowNum exceeded the pool of automated followed ", unfollowNum)
                break

            if unfollowNum != 0 and hasSlept == False and unfollowNum % 10 == 0:
                print('sleeping for about 10min')
                sleep(600)
                hasSlept = True
                continue

            if person not in dont_include:
                if onlyInstapyFollowed == True and person in automatedFollowedPool:
                    unfollowNum += 1
                    button.click()
                    delete_line_from_file('./logs/' + username + '_followedPool.csv', person + ",\n")

                    print('--> Ongoing Unfollow From InstaPy ' + str(unfollowNum) + ', now unfollowing: {}'.format(
                        person.encode('utf-8')))
                    sleep(15)
                    if hasSlept: hasSlept = False

                    continue

                elif onlyInstapyFollowed != True:
                    unfollowNum += 1
                    button.click()

                    print('--> Ongoing Unfollow ' + str(unfollowNum) + ', now unfollowing: {}'.format(
                        person.encode('utf-8')))
                    sleep(15)
                    if hasSlept: hasSlept = False

                    continue

            else:
                continue

    except BaseException as e:
        print("unfollow loop error \n", str(e))

    return unfollowNum


def follow_user(browser, follow_restrict, login, user_name):
    """Follows the user of the currently opened image"""
    follow_button = None
    try:
        follow_button = browser.find_element(By.XPATH, "//article/header/span/button")
    except NoSuchElementException:
        try:
            follow_button = browser.find_element(By.XPATH, "//header//button[text()='Follow']")
        except NoSuchElementException:
            print('--> Follow button not found')
            return 0

    sleep(2)

    if follow_button.text == 'Follow':
        follow_button.click()
        print('--> Now following')
        log_followed_pool(login, user_name)
        follow_restrict[user_name] = follow_restrict.get(user_name, 0) + 1
        sleep(3)
        return 1

    else:
        print('--> Already following')
        sleep(1)
        return 0


def follow_given_user(browser, acc_to_follow, follow_restrict):
    """Follows a given user."""
    browser.get('https://www.instagram.com/' + acc_to_follow)
    print('--> {} instagram account is opened...'.format(acc_to_follow))
    sleep(3)

    follow_button = None
    try:
        follow_button = browser.find_element(By.XPATH, "//*[contains(text(), 'Follow')]")
    except NoSuchElementException:
        try:
            follow_button = browser.find_element(
                By.CSS_SELECTOR, "button[type='button']"
            )
        except NoSuchElementException:
            print('---> Follow button not found for: {}'.format(acc_to_follow))
            return 0

    if follow_button.text in ('Follow', 'Follow Back'):
        follow_button.click()
        print('---> Now following: {}'.format(acc_to_follow))
        print('*' * 20)
        follow_restrict[acc_to_follow] = follow_restrict.get(acc_to_follow, 0) + 1
        sleep(3)
        return 1
    else:
        print('---> {} is already followed'.format(acc_to_follow))
        print('*' * 20)
        sleep(3)
        return 0


def dump_follow_restriction(followRes):
    """Dumps the given dictionary to a file using the json format"""
    os.makedirs('./logs', exist_ok=True)
    with open('./logs/followRestriction.json', 'w') as followResFile:
        json.dump(followRes, followResFile)


def load_follow_restriction():
    """Loads the saved follow restriction dict. Returns empty dict if file missing."""
    filepath = './logs/followRestriction.json'
    if not os.path.exists(filepath):
        return {}
    try:
        with open(filepath) as followResFile:
            return json.load(followResFile)
    except (json.JSONDecodeError, IOError):
        return {}
