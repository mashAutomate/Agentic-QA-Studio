"""Tour step actions. So far: navigate.

Actions take a plain driver object and plain values. Nothing here runs code from a manifest.
"""

from __future__ import annotations

import re

# Same rule as the manifest schema: one leading slash, no scheme, no host, no whitespace.
_SAFE_PATH = re.compile(r"^/(?!/)[^\s:]*$")
_BASE_URL = re.compile(r"^https?://[^\s/?#]+(:[0-9]+)?$")


class ActionError(ValueError):
    """An action was given input it refuses to use."""


def build_url(base_url: str, path: str) -> str:
    """Join the catalog's base URL and a manifest path. The result can never leave the base host."""
    base = base_url.rstrip("/")
    if not _BASE_URL.match(base):
        raise ActionError("base URL must look like http(s)://host[:port] with no path")
    if not _SAFE_PATH.match(path):
        raise ActionError(f"unsafe navigate path: {path!r} (must start with a single '/', no scheme or host)")
    return base + path


def navigate(driver, base_url: str, path: str) -> str:
    """Open `path` on the app at `base_url`. Returns the URL that was requested."""
    url = build_url(base_url, path)
    driver.get(url)
    return url
