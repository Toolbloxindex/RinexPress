"""Verified HTTPS using a current CA bundle when available."""

import ssl
from urllib.request import urlopen

try:
    import certifi
except ImportError:
    context = ssl.create_default_context()
else:
    context = ssl.create_default_context(cafile=certifi.where())


def open_public(url, timeout):
    if not url.startswith("https://"):
        raise ValueError("Expected HTTPS")
    return urlopen(url, timeout=timeout, context=context)
