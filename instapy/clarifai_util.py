"""Module which handles the clarifai api and checks
the image for invalid content"""
from selenium.webdriver.common.by import By

try:
    from clarifai.rest import ClarifaiApp  # type: ignore[import-not-found]
except ImportError:
    ClarifaiApp = None


def check_image(browser, clarifai_id, clarifai_secret, img_tags, full_match=False):
    """Uses the link to the image to check for invalid content in the image"""
    if ClarifaiApp is None:
        print("Clarifai library not found. Please install it to use image checking.")
        return True, []

    # In v2, Clarifai switched to API Keys, but we can still init with ID/Secret
    app = ClarifaiApp(client_id=clarifai_id, client_secret=clarifai_secret)
    model = app.public_models.general_model

    img_link = get_imagelink(browser)
    result = model.predict_by_url(url=img_link)

    # Extract tags from v2 response format
    clarifai_tags = [concept['name'] for concept in result['outputs'][0]['data']['concepts']]

    for (tags, should_comment, comments) in img_tags:
        if should_comment:
            if given_tags_in_result(tags, clarifai_tags, full_match):
                return True, comments
        else:
            if given_tags_in_result(tags, clarifai_tags, full_match):
                print('Inappropriate content in Image, not commenting')
                return False, []

    return True, []


def given_tags_in_result(search_tags, clarifai_tags, full_match=False):
    """Checks the clarifai tags if it contains one (or all) search tags"""
    if full_match:
        return all([tag in clarifai_tags for tag in search_tags])
    else:
        return any((tag in clarifai_tags for tag in search_tags))


def get_imagelink(browser):
    """Gets the imagelink from the given webpage open in the browser"""
    # Try modern selectors first (Instagram updated CSS classes frequently)
    selectors = [
        (By.CSS_SELECTOR, 'article img[srcset]'),
        (By.CSS_SELECTOR, 'article img'),
        (By.CSS_SELECTOR, 'main img[srcset]'),
        (By.CSS_SELECTOR, 'img[style*="object-fit"]'),
    ]
    for by, selector in selectors:
        try:
            elem = browser.find_element(by, selector)
            src = elem.get_attribute('src')
            if src:
                return src
        except Exception:
            continue
    # Legacy fallback
    try:
        return browser.find_element(
            By.XPATH, '//img[@class="_icyx7"]'
        ).get_attribute('src')
    except Exception:
        return ''
