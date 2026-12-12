"""Free Amazon US price lookup for Restockr.

No Keepa key and no other paid API. The product page is read with the same
Chrome-like HTTPS request as the rest of Restockr. Only the **New** buy-box
price counts. A used offer, a third-party offer, or a price we could not
parse is not a price: callers get ``PriceUnavailable`` and must not alert
and must not treat the miss as $0.

Order:

1. Amazon product page (``/dp/ASIN``) — New buy-box ``priceAmount``, checked
   against the visible price when that price is present.
2. Amazon's New-offer list (the pinned New offer only).
3. CamelCamelCamel's current Amazon price, and only when that row is labeled
   Amazon. CamelCamelCamel often answers with a bot check; that is a miss.
"""
from __future__ import annotations

import json
import re

_ASIN_RE = re.compile(r"^[A-Z0-9]{10}$")
_ASIN_IN_URL_RE = re.compile(
    r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})(?:[/?#]|$)",
    re.I,
)
_CCC_AMAZON_RE = re.compile(
    r"(?is)<t[hd][^>]*>\s*Amazon\s*</t[hd]>\s*<t[hd][^>]*>\s*"
    r"(?:<[^>]*>\s*){0,8}\$(\d+)\.(\d{2})"
)


class PriceUnavailable(Exception):
    """The Amazon price could not be read. Never a price of zero."""


def money_cents(amount) -> int | None:
    """Dollars to integer cents, or None when the value is missing or not positive.

    Zero, negatives, booleans, and unparseable text are None so a missing
    price cannot be compared as $0.
    """
    if amount is None or isinstance(amount, bool):
        return None
    if isinstance(amount, str):
        text = amount.strip().replace("$", "").replace(",", "").replace("US", "")
        text = text.strip()
        if not re.fullmatch(r"\d+(?:\.\d+)?", text):
            return None
        amount = float(text)
    if isinstance(amount, (int, float)):
        if amount <= 0:
            return None
        cents = int(round(float(amount) * 100))
        return cents if cents > 0 else None
    return None


def cents_to_dollars(cents: int) -> float:
    return cents / 100.0


def normalize_asin(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip().upper()
    if _ASIN_RE.fullmatch(text):
        return text
    return None


def asin_from_url(url: str | None) -> str | None:
    if not url:
        return None
    match = _ASIN_IN_URL_RE.search(str(url))
    if not match:
        return None
    return normalize_asin(match.group(1))


def _title(html: str) -> str:
    match = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(1)).strip()


def looks_like_interstitial(
    title: str,
    html: str,
    status_code: int = 200,
    final_url: str = "",
) -> bool:
    """True for captchas, bot checks, and HTTP errors. Not a price."""
    if status_code >= 400:
        return True
    url = (final_url or "").lower()
    if "validatecaptcha" in url or "/errors/" in url:
        return True
    heading = (title or "").lower()
    body = (html or "").lower()
    if "robot check" in heading or "robot check" in body:
        return True
    if "validatecaptcha" in body or "opfcaptcha" in body:
        return True
    if "enter the characters you see" in body:
        return True
    if "api-services-support@amazon.com" in body:
        return True
    if "sorry! something went wrong" in heading:
        return True
    if "just a moment" in heading or "attention required" in heading:
        return True
    if "cf-browser-verification" in body or "challenge-platform" in body:
        return True
    return False


def looks_like_amazon_block(
    title: str,
    html: str,
    status_code: int = 200,
    final_url: str = "",
) -> bool:
    """Amazon block, plus a short page that has no price markup at all."""
    if looks_like_interstitial(title, html, status_code, final_url):
        return True
    body = (html or "").lower()
    if (
        len(html or "") < 20000
        and "priceamount" not in body
        and "a-price-whole" not in body
    ):
        return True
    return False


def availability_label(raw: str | None) -> str | None:
    if not raw:
        return None
    text = re.sub(r"\s+", " ", str(raw)).strip(" .")
    if not text:
        return None
    low = text.lower()
    if low == "in stock":
        return "In stock"
    if "currently unavailable" in low or low == "out of stock":
        return "Out of stock"
    if len(text) > 80:
        return text[:77].rstrip() + "..."
    return text


def _first_availability(html: str) -> str | None:
    match = re.search(
        r"primary-availability-message[^>]*>\s*([^<]+)",
        html or "",
        re.I,
    )
    return match.group(1) if match else None


def _list_price_dollars(html: str) -> float | None:
    found: list[int] = []
    for match in re.finditer(r"List Price:\s*\$(\d+)\.(\d{2})", html or "", re.I):
        cents = int(match.group(1)) * 100 + int(match.group(2))
        if cents > 0 and cents not in found:
            found.append(cents)
    if len(found) == 1:
        return cents_to_dollars(found[0])
    return None


def _image_url(html: str) -> str | None:
    match = re.search(r'"hiRes"\s*:\s*"(https:[^"\\]+)"', html or "")
    if not match:
        match = re.search(r'"hiRes"\s*:\s*"(https:\\?/\\?/[^"]+)"', html or "")
    if not match:
        return None
    url = match.group(1).replace("\\/", "/")
    if url.startswith(
        ("https://m.media-amazon.com/", "https://images-na.ssl-images-amazon.com/")
    ):
        return url
    return None


def _apex_prices_cents(html: str) -> list[int]:
    found: list[int] = []
    for match in re.finditer(
        r'apex-pricetopay-value\b[^>]*>.*?a-price-whole">(\d+).*?a-price-fraction">(\d{2})',
        html or "",
        re.S | re.I,
    ):
        cents = int(match.group(1)) * 100 + int(match.group(2))
        if cents > 0 and cents not in found:
            found.append(cents)
    return found


def _buybox_groups(html: str) -> list[list]:
    groups: list[list] = []
    key = '"desktop_buybox_group_1"'
    start = 0
    decoder = json.JSONDecoder()
    text = html or ""
    while True:
        idx = text.find(key, start)
        if idx < 0:
            break
        start = idx + len(key)
        bracket = text.find("[", idx, idx + 40)
        if bracket < 0:
            continue
        try:
            options, _end = decoder.raw_decode(text[bracket:])
        except json.JSONDecodeError:
            continue
        if isinstance(options, list):
            groups.append(options)
    return groups


def _new_option_cents(options: list) -> list[int]:
    found: list[int] = []
    for opt in options:
        if not isinstance(opt, dict):
            continue
        if str(opt.get("buyingOptionType") or "").upper() != "NEW":
            continue
        cents = money_cents(opt.get("priceAmount"))
        if cents is None or cents in found:
            continue
        found.append(cents)
    return found


def parse_product_html(
    html: str,
    asin: str,
    status_code: int = 200,
    final_url: str = "",
) -> dict:
    """Parse the New buy-box price from an Amazon product page.

    Raises PriceUnavailable when the page is blocked, the New price is
    missing, or the visible prices disagree. A used price alone is a miss.
    """
    title = _title(html)
    if looks_like_amazon_block(title, html, status_code, final_url):
        raise PriceUnavailable("Amazon product page was blocked or incomplete")
    if asin not in (html or ""):
        raise PriceUnavailable("Amazon product page did not mention the ASIN")
    new_prices: list[int] = []
    for group in _buybox_groups(html):
        for cents in _new_option_cents(group):
            if cents not in new_prices:
                new_prices.append(cents)
    apex = _apex_prices_cents(html)
    if len(new_prices) > 1:
        raise PriceUnavailable("Amazon buy box listed more than one New price")
    if len(new_prices) == 1:
        chosen = new_prices[0]
        # Used offers are rendered next to the buy box. The New price only
        # has to appear among the visible prices, not be the only one.
        if apex and chosen not in apex:
            raise PriceUnavailable(
                "Amazon buy box price did not match the price on the page"
            )
    elif len(apex) == 1:
        chosen = apex[0]
    elif len(apex) > 1:
        raise PriceUnavailable(
            "Amazon page showed more than one price and no New buy-box price"
        )
    else:
        raise PriceUnavailable("Amazon page had no New price")
    if chosen <= 0:
        raise PriceUnavailable("Amazon page had no positive New price")
    return {
        "amount": cents_to_dollars(chosen),
        "list_price": _list_price_dollars(html),
        "availability": availability_label(_first_availability(html)),
        "image_url": _image_url(html),
    }


def _unique_cents(pairs: list[tuple[str, str]]) -> list[int]:
    found: list[int] = []
    for dollars, fraction in pairs:
        cents = int(dollars) * 100 + int(fraction)
        if cents > 0 and cents not in found:
            found.append(cents)
    return found


def parse_offers_html(
    html: str,
    asin: str,
    status_code: int = 200,
    final_url: str = "",
) -> dict:
    """Pinned New offer only. Later New or Used rows are ignored."""
    title = _title(html)
    if looks_like_interstitial(title, html, status_code, final_url):
        raise PriceUnavailable("Amazon offers page was blocked")
    if asin not in (html or "") and asin not in (final_url or ""):
        raise PriceUnavailable("Amazon offers page did not mention the ASIN")
    heading = re.search(
        r'id="aod-offer-heading"[^>]*>\s*<span[^>]*>\s*New\s*</span>',
        html or "",
        re.I,
    )
    if not heading:
        raise PriceUnavailable("Amazon offers page had no pinned New offer")
    rest = html[heading.end() :]
    nxt = re.search(r'id="aod-offer-heading"', rest, re.I)
    window = rest[: nxt.start()] if nxt else rest[:8000]
    savings = _unique_cents(
        re.findall(r"\$(\d+)\.(\d{2})\s+with\s+\d+\s+percent savings", window, re.I)
    )
    labeled = _unique_cents(re.findall(r"price\s+\$(\d+)\.(\d{2})", window, re.I))
    if savings and labeled:
        if savings != labeled or len(savings) != 1:
            raise PriceUnavailable("Amazon New offer prices did not agree")
        chosen = savings[0]
    elif len(savings) == 1:
        chosen = savings[0]
    elif len(labeled) == 1:
        chosen = labeled[0]
    elif len(savings) > 1 or len(labeled) > 1:
        raise PriceUnavailable("Amazon New offer listed more than one price")
    else:
        raise PriceUnavailable("Amazon New offer had no price")
    return {
        "amount": cents_to_dollars(chosen),
        "list_price": _list_price_dollars(window),
        "availability": None,
        "image_url": None,
    }


def parse_camel_html(
    html: str,
    asin: str,
    status_code: int = 200,
    final_url: str = "",
) -> dict:
    """Current CamelCamelCamel Amazon row only, not Used or 3rd Party."""
    title = _title(html)
    if looks_like_interstitial(title, html, status_code, final_url):
        raise PriceUnavailable("CamelCamelCamel was blocked")
    if asin not in (html or "") and asin not in (final_url or ""):
        raise PriceUnavailable("CamelCamelCamel page did not mention the ASIN")
    found: list[int] = []
    for match in _CCC_AMAZON_RE.finditer(html or ""):
        cents = int(match.group(1)) * 100 + int(match.group(2))
        if cents > 0 and cents not in found:
            found.append(cents)
    if len(found) > 1:
        raise PriceUnavailable("CamelCamelCamel showed more than one Amazon price")
    if len(found) != 1:
        raise PriceUnavailable("CamelCamelCamel page had no current Amazon price")
    return {
        "amount": cents_to_dollars(found[0]),
        "list_price": None,
        "availability": None,
        "image_url": None,
    }


def _checked(found: dict, source: str) -> dict:
    if money_cents(found.get("amount")) is None:
        raise PriceUnavailable(f"{source} did not return a positive price")
    out = dict(found)
    out["source"] = source
    out["ambiguous"] = False
    return out


def fetch_amazon_us_price(get, asin: str) -> dict:
    """Try the product page, then New offers, then CamelCamelCamel.

    ``get(url, timeout)`` returns ``(status_code, final_url, html)``.
    Raises PriceUnavailable when every source misses. The return value's
    ``amount`` is always a positive dollar figure.
    """
    asin = normalize_asin(asin) or ""
    if not asin:
        raise PriceUnavailable("Invalid ASIN")
    errors: list[str] = []

    def attempt(label: str, url: str, timeout: int, parse, source: str):
        try:
            result = get(url, timeout)
        except PriceUnavailable as exc:
            errors.append(f"{label}: {exc}")
            return None
        except Exception as exc:
            errors.append(f"{label}: {type(exc).__name__}")
            return None
        if not isinstance(result, tuple) or len(result) != 3:
            errors.append(f"{label}: unexpected response")
            return None
        status, final, html = result
        try:
            status_code = int(status or 0)
        except (TypeError, ValueError):
            status_code = 0
        try:
            found = parse(html or "", asin, status_code, str(final or ""))
        except PriceUnavailable as exc:
            errors.append(f"{label}: {exc}")
            return None
        return _checked(found, source)

    found = attempt(
        "product page",
        f"https://www.amazon.com/dp/{asin}",
        30,
        parse_product_html,
        "Amazon US",
    )
    if found:
        return found
    found = attempt(
        "offers",
        "https://www.amazon.com/gp/product/ajax/aodAjaxMain/ref=dp_aod_NEW_mbc"
        f"?asin={asin}&pc=dp&experienceId=aodAjaxMain",
        20,
        parse_offers_html,
        "Amazon US offers",
    )
    if found:
        return found
    found = attempt(
        "CamelCamelCamel",
        f"https://camelcamelcamel.com/product/{asin}",
        15,
        parse_camel_html,
        "CamelCamelCamel",
    )
    if found:
        return found
    detail = "; ".join(errors) if errors else "no source returned a price"
    raise PriceUnavailable(f"No trustworthy Amazon price ({detail})")
