"""PriceSpy UK product pages: the individual shops, not just the lowest price.

PriceSpy's structured data only gives "lowest price across N shops", which hides who's
selling. The page also server-renders its first few shop offers, cheapest first. Each one
has the shop's logo (alt text = shop name) and a screen-reader label ending in the price:

    <img alt="OnBuy" ...> ... <a href="https://pricespy.co.uk/go-to-shop/..." data-test="OfferClickoutButton">
      <span class="sr-only">OnBuy, Apple AirPods Pro 3 ..., £174.99</span>

We read those, and keep each link so a click goes to that shop rather than the PriceSpy page. If PriceSpy changes its markup, `extract_offers` falls back to the
structured-data lowest price, so the item doesn't go dark.
"""

from __future__ import annotations

import html as html_lib
import re

from price_checker.matching import condition_from_title, parse_price
from price_checker.models import Offer

# Each shop's row. PriceSpy renamed this marker in December 2026; both are accepted.
_ROW = re.compile(r'data-sentry-component="OfferListItemTopLeft"|data-test="OfferListItem"')
_LOGO = re.compile(r'<img[^>]*\salt="([^"]+)"')
# The clickout link (PriceSpy's redirect to that shop's page) and its screen-reader label.
_LABEL = re.compile(
    r'<a[^>]*?href="([^"]+)"[^>]*data-test="OfferClickoutButton"[^>]*>\s*<span class="sr-only">(.*?)</span>',
    re.DOTALL,
)
_PRICE_AT_END = re.compile(r",\s*(£[\d,]+(?:\.\d+)?)\s*$")
_OUT_OF_STOCK = re.compile(r"out of stock|not in stock|sold out", re.IGNORECASE)


def is_pricespy(url: str) -> bool:
    return "pricespy.co.uk/" in url


def shop_offers(page: str, url: str, item_id: str = "") -> list[Offer]:
    offers = []
    rows = _ROW.split(page)[1:]
    for row in rows:
        logo = _LOGO.search(row)
        label = _LABEL.search(row)
        if not logo or not label:
            continue
        shop = html_lib.unescape(logo.group(1)).strip()
        link = html_lib.unescape(label.group(1))
        text = html_lib.unescape(label.group(2)).strip()
        price_match = _PRICE_AT_END.search(text)
        price = parse_price(price_match.group(1)) if price_match else None
        if not shop or price is None:
            continue
        # The label is "Shop, listing title, £price".
        title = text[: price_match.start()].removeprefix(shop).strip(" ,")
        offers.append(
            Offer(
                item_id=item_id,
                source="PriceSpy",
                price=price,
                url=link if link.startswith("https://") else url,
                seller=shop,
                title=title,
                in_stock=False if _OUT_OF_STOCK.search(row[:6000]) else True,
                condition=condition_from_title(title),
            )
        )
    return offers
