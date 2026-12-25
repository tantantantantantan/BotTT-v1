"""Product name and picture from a shop link the customer pastes.

Shops often do not show their page to programs, so the name is read from the
link itself when possible and a missing picture is a normal answer.
"""
import re
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlparse

import requests

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AIClipMaker)"}
MAX_PAGE = 3 * 1024 * 1024
MAX_PICTURE = 15 * 1024 * 1024
NAME_LENGTH = 120


def find_link(text):
    found = re.search(r"https?://\S+", text)
    return found[0] if found else ""


def _shop(url):
    host = (urlparse(url).hostname or "").lower()
    for shop in ("shopee", "lazada"):
        if re.search(rf"(^|\.){shop}\.", host):
            return shop
    return ""


def name_from_link(url):
    """'.../Fish-Oil-i.12.34' -> 'Fish Oil'; '' when the link has no name."""
    last = unquote(urlparse(url).path).rstrip("/").rsplit("/", 1)[-1]
    shop = _shop(url)
    if shop == "shopee":
        found = re.match(r"(.+)-i\.\d+\.\d+$", last)
    elif shop == "lazada":
        found = re.match(r"(?!pdp-)(.+?)-i\d+(-s\d+)?\.html$", last)
    else:
        found = None
    return _clean(found[1].replace("-", " ")) if found else ""


def _clean(text):
    return " ".join(text.split())[:NAME_LENGTH].strip()


def _picture_in_link(url):
    """Shopee puts the chosen picture's id in links copied from its app."""
    if _shop(url) != "shopee":
        return ""
    query = unquote(urlparse(url).query)
    found = re.search(r"image_ids=([a-z]{2})-([\w-]+)", query)
    if not found:
        return ""
    country = found[1]
    return (
        f"https://down-{country}.img.susercontent.com/file/"
        f"{country}-{found[2]}"
    )


class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.found = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            attrs = dict(attrs)
            name = attrs.get("property") or attrs.get("name")
            if name in ("og:title", "og:image") and attrs.get("content"):
                self.found.setdefault(name, attrs["content"])


def _get(session, url, limit):
    if urlparse(url).scheme != "https":
        raise ValueError("not https")
    with session.get(
        url, headers=HEADERS, timeout=15, stream=True
    ) as response:
        response.raise_for_status()
        data = b""
        for chunk in response.iter_content(1 << 16):
            data += chunk
            if len(data) > limit:
                raise ValueError("too large")
        return response, data


def fetch(url, session=None):
    """Return (name, picture bytes); either can be empty."""
    session = session or requests.Session()
    name, picture = name_from_link(url), _picture_in_link(url)
    if not (name and picture):
        try:
            response, page = _get(session, url, MAX_PAGE)
            # A short link leads to the full one.
            shop = _shop(response.url)
            name = name or name_from_link(response.url)
            picture = picture or _picture_in_link(response.url)
            meta = _Meta()
            meta.feed(page.decode("utf-8", "replace"))
            image = urljoin(response.url, meta.found.get("og:image", ""))
            if shop:
                # A blocked shop page carries the shop's own title and logo.
                host = urlparse(image).hostname or ""
                if not re.search(r"susercontent\.com$|slatic\.net$", host):
                    image = ""
            else:
                name = name or _clean(meta.found.get("og:title", ""))
            if "og:image" in meta.found:
                picture = picture or image
        except (requests.RequestException, ValueError):
            pass
    data = b""
    if picture:
        try:
            data = _get(session, picture, MAX_PICTURE)[1]
        except (requests.RequestException, ValueError):
            pass
    return name, data
