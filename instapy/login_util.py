from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.common.action_chains import ActionChains
import time

def login_user(browser, username, password):
    """Logins the user with the given username and password using robust selectors"""
    browser.get('https://www.instagram.com')
    wait = WebDriverWait(browser, 15)

    try:
        # Wait for the username input to be present and interactable
        user_input = wait.until(EC.element_to_be_clickable((By.NAME, "username")))
        pass_input = browser.find_element(By.NAME, "password")

        # Use ActionChains for more human-like typing or direct send_keys
        user_input.clear()
        user_input.send_keys(username)
        time.sleep(1) # Small delay for bot evasion
        pass_input.clear()
        pass_input.send_keys(password)

        # Find the login button - usually type=submit within the form
        login_button = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']")))
        login_button.click()

        time.sleep(5) # Wait for page load after login

        # Check for successful login by verifying if 'Log in' button is gone or if nav elements exist
        try:
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "svg[aria-label='Home'], svg[aria-label='Search']")))
            return True
        except TimeoutException:
            # Maybe it asked to save info or notification
            if "save login info" in browser.page_source.lower() or "not now" in browser.page_source.lower():
                return True
            return False

    except TimeoutException:
        print("Login page did not load or elements not found.")
        return False
    except Exception as e:
        print(f"Error during login: {e}")
        return False
