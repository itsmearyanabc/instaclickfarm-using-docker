"""Module which handles the clarifai api and checks
the image for invalid content"""
try:
    from clarifai.rest import ClarifaiApp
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
    """Checks the clarifai tags if it contains one (or all) search tags """
    if full_match:
        return all([tag in clarifai_tags for tag in search_tags])
    else:
        return any((tag in clarifai_tags for tag in search_tags))


def get_imagelink(browser):
    """Gets the imagelink from the given webpage open in the browser"""
    return browser.find_element_by_xpath('//img[@class = "_icyx7"]') \
        .get_attribute('src')
