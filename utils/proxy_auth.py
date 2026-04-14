"""
Proxy Auth Helper for Chrome
Creates a temporary Chrome extension to handle authenticated proxy connections.
Chrome's --proxy-server flag does NOT support user:pass@host:port format.
"""

import json
import os
import zipfile
import tempfile


def parse_proxy_url(proxy_url):
    """
    Parse proxy URL into components.
    Supports: http://user:pass@host:port, http://host:port, host:port
    Returns: (scheme, host, port, username, password)
    """
    url = proxy_url.strip()
    scheme = "http"
    if "://" in url:
        scheme, url = url.split("://", 1)

    username = password = None
    if "@" in url:
        auth, hostport = url.rsplit("@", 1)
        if ":" in auth:
            username, password = auth.split(":", 1)
    else:
        hostport = url

    if ":" in hostport:
        host, port = hostport.rsplit(":", 1)
    else:
        host = hostport
        port = "3128"

    return scheme, host, port, username, password


def has_auth(proxy_url):
    """Check if proxy URL contains authentication credentials."""
    return "@" in proxy_url


def create_proxy_auth_extension(proxy_url):
    """
    Create a Chrome extension (.zip) that handles proxy authentication.
    Returns the path to the .zip file. Caller should clean up when done.
    Returns None if proxy has no auth (use --proxy-server flag instead).
    """
    scheme, host, port, username, password = parse_proxy_url(proxy_url)

    if not username or not password:
        return None

    manifest_json = json.dumps({
        "version": "1.0.0",
        "manifest_version": 2,
        "name": "Proxy Auth",
        "permissions": [
            "proxy", "tabs", "unlimitedStorage", "storage",
            "<all_urls>", "webRequest", "webRequestBlocking"
        ],
        "background": {
            "scripts": ["background.js"]
        },
        "minimum_chrome_version": "22.0.0"
    })

    background_js = """
    var config = {
        mode: "fixed_servers",
        rules: {
            singleProxy: {
                scheme: "%s",
                host: "%s",
                port: parseInt(%s)
            },
            bypassList: ["localhost"]
        }
    };

    chrome.proxy.settings.set({value: config, scope: "regular"}, function() {});

    function callbackFn(details) {
        return {
            authCredentials: {
                username: "%s",
                password: "%s"
            }
        };
    }

    chrome.webRequest.onAuthRequired.addListener(
        callbackFn,
        {urls: ["<all_urls>"]},
        ['blocking']
    );
    """ % (scheme, host, port, username, password)

    ext_dir = tempfile.mkdtemp(prefix="proxy_auth_")
    ext_path = os.path.join(ext_dir, "proxy_auth.zip")

    with zipfile.ZipFile(ext_path, 'w') as zp:
        zp.writestr("manifest.json", manifest_json)
        zp.writestr("background.js", background_js)

    return ext_path


def get_simple_proxy_arg(proxy_url):
    """
    For non-authenticated proxies, return the --proxy-server string.
    """
    scheme, host, port, _, _ = parse_proxy_url(proxy_url)
    return f"{scheme}://{host}:{port}"


def setup_proxy_for_chrome(options, proxy_url):
    """
    Configure Chrome options with proxy support.
    Handles both authenticated and simple proxies.
    Returns: ext_path (str or None) - path to temp extension for cleanup.
    """
    if not proxy_url:
        return None

    if has_auth(proxy_url):
        ext_path = create_proxy_auth_extension(proxy_url)
        if ext_path:
            options.add_extension(ext_path)
        return ext_path
    else:
        options.add_argument(f'--proxy-server={get_simple_proxy_arg(proxy_url)}')
        return None
