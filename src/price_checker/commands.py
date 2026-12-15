"""What the Discord slash commands do. Each returns the text to post back in the channel.

The Cloudflare Worker in bot/ receives the command from Discord and starts the
discord-command workflow, which runs `price-checker discord-command` and calls these.
/prices and /status are answered by the Worker straight from the data files instead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import urlparse

from price_checker import alerts, settings, store
from price_checker.checker import run_check
from price_checker.http import Fetcher, FetchError
from price_checker.issue import DEFAULT_EXCLUDES
from price_checker.models import Item, Offer
from price_checker.sources import build_sources
from price_checker.sources.pages import extract_offers, product_name, site_name
from price_checker.trust import ShopTrust

# Without a target, suggest this far under today's best price.
DEFAULT_TARGET_DISCOUNT = 0.10
# Ignore anything under this share of today's price: accessories and scams.
MIN_PRICE_SHARE = 0.4
STOP_CHOICES = {"1d": 1, "3d": 3, "1w": 7, "2w": 14, "forever": None}


@dataclass
class Result:
    text: str
    ok: bool = True


def money(value: float) -> str:
    return f"£{value:,.2f}"


def run(command: str, options: dict, now: datetime, fetcher: Fetcher | None = None) -> Result:
    handlers = {
        "add": lambda: add(options.get("url", ""), options.get("target"), options.get("name"), now, fetcher),
        "remove": lambda: remove(options.get("item", "")),
        "target": lambda: set_target(options.get("item", ""), options.get("price")),
        "stop": lambda: stop(options.get("for", "forever"), now),
        "start": lambda: start(),
        "check": lambda: check(now, fetcher),
    }
    handler = handlers.get(command)
    if handler is None:
        return Result(f"I don't know the command `/{command}`.", ok=False)
    return handler()


# --- /add --------------------------------------------------------------------


def add(
    url: str,
    target: float | None,
    name: str | None,
    now: datetime,
    fetcher: Fetcher | None = None,
) -> Result:
    url = url.strip()
    if urlparse(url).scheme not in ("http", "https") or not urlparse(url).netloc:
        return Result("That doesn't look like a link. Try `/add url:https://pricespy.co.uk/product.php?p=...`", ok=False)
    items = store.load_watchlist()
    for existing in items:
        if url in existing.urls:
            if target is not None:
                return set_target(existing.id, target)
            return Result(f"Already tracking **{existing.name}** from that link.")

    fetcher = fetcher or Fetcher()
    try:
        page = fetcher.get_text(url)
    except FetchError as exc:
        return Result(
            f"❌ Couldn't read {site_name(url)}: {exc}.\n"
            "Try the product's PriceSpy or PriceRunner page instead; those list most UK shops.",
            ok=False,
        )
    offers = extract_offers(page, url)
    name = (name or "").strip() or product_name(page)
    if not offers:
        return Result(f"❌ {site_name(url)} loaded, but I couldn't find a price on it. "
                      "Try its PriceSpy or PriceRunner page.", ok=False)
    if not name:
        return Result("❌ I couldn't work out the product's name. Add it with `name:`.", ok=False)

    cheapest = min(o.price for o in offers)
    item = Item(
        id=_new_id(name, items),
        name=name,
        target_price=target,
        exclude=list(DEFAULT_EXCLUDES),
        min_price=round(cheapest * MIN_PRICE_SHARE, 2),
        urls=[url],
        added=date.today().isoformat(),
    )
    store.save_watchlist([*items, item])
    best = _check_items([item], now, fetcher)[item.id]

    lines = [f"✅ Now tracking **{item.name}**"]
    if best:
        lines.append(f"Best price right now: **{money(best.price)}** at {_where(best)}")
        if target is None:
            item.target_price = math.floor(best.price * (1 - DEFAULT_TARGET_DISCOUNT))
            _save_item(item)
            lines.append(f"Target: **{money(item.target_price)}**, 10% under today's best. "
                         f"Change it with `/target`.")
        else:
            lines.append(f"Target: **{money(target)}**")
            if best.price <= target:
                lines.append("🔥 It's already at or under your target.")
    else:
        lines.append("No price yet. I'll keep checking.")
    _seed_alerts(item, now)
    lines.append("I'll only message you when it hits the target, drops £10 or 5%, or a new deal appears.")
    return Result("\n".join(lines))


def _new_id(name: str, items: list[Item]) -> str:
    base = store.slugify(name)[:50].rstrip("-") or "item"
    taken = {i.id for i in items}
    candidate, n = base, 2
    while candidate in taken:
        candidate, n = f"{base}-{n}", n + 1
    return candidate


# --- /remove, /target --------------------------------------------------------


def remove(ref: str) -> Result:
    item = store.remove_item(ref)
    if item is None:
        return Result(_not_found(ref), ok=False)
    return Result(f"🗑️ Stopped tracking **{item.name}**. Its price history is kept, so the chart "
                  "comes back if you add it again.")


def set_target(ref: str, price: float | None) -> Result:
    if price is None or price <= 0:
        return Result("Give a target price in pounds, e.g. `/target item:AirPods price:150`.", ok=False)
    items = store.load_watchlist()
    item = store.find_item(items, ref)
    if item is None:
        return Result(_not_found(ref), ok=False)
    old = item.target_price
    item.target_price = float(price)
    store.save_watchlist(items)
    best = (store.load_latest().get("items", {}).get(item.id) or {}).get("best")
    # Re-arm the "hit your target" alert against the new target.
    state = alerts.load_state(store.data_dir())
    st = state.setdefault("items", {}).setdefault(item.id, {})
    st["below_target"] = bool(best and best["price"] <= price)
    alerts.save_state(store.data_dir(), state)

    was = f" (was {money(old)})" if old else ""
    lines = [f"🎯 Target for **{item.name}** is now **{money(price)}**{was}."]
    if best:
        if best["price"] <= price:
            lines.append(f"🔥 It's already there: **{money(best['price'])}** at {_where(Offer.from_dict(best))}.")
        else:
            lines.append(f"Best right now is {money(best['price'])}, {money(best['price'] - price)} to go.")
    return Result("\n".join(lines))


def _not_found(ref: str) -> str:
    names = ", ".join(f"**{i.name}**" for i in store.load_watchlist()) or "nothing yet"
    return f"Nothing on the watchlist matches `{ref}`. Tracking: {names}."


# --- /stop, /start ---------------------------------------------------------


def stop(choice: str, now: datetime) -> Result:
    days = STOP_CHOICES.get(choice or "forever")
    settings.pause(store.data_dir(), now, days)
    if days is None:
        return Result("🔕 Alerts are off until you run `/start`. Prices are still checked and the "
                      "website still updates.")
    label = {1: "1 day", 3: "3 days", 7: "1 week", 14: "2 weeks"}[days]
    return Result(f"🔕 Alerts are off for {label}. They come back on by themselves, or run `/start`.")


def start() -> Result:
    settings.resume(store.data_dir())
    return Result("🔔 Alerts are back on.")


# --- /check ------------------------------------------------------------------


def check(now: datetime, fetcher: Fetcher | None = None) -> Result:
    """Check everything now. The reply lists every item; alerts follow as normal."""
    items = store.load_watchlist()
    if not items:
        return Result("Nothing tracked yet. Add something with `/add`.")
    bests = _check_items(items, now, fetcher)
    lines = ["**Prices right now**"]
    for item in items:
        best = bests.get(item.id)
        if best is None:
            lines.append(f"• **{item.name}**: no price found")
            continue
        target = item.target_price
        status = " 🔥" if target is not None and best.price <= target else ""
        to_go = f" · target {money(target)}" if target is not None else ""
        lines.append(f"• **{item.name}**: **{money(best.price)}** at {_where(best)}{to_go}{status}")
    return Result("\n".join(lines))


# --- helpers -----------------------------------------------------------------


def _check_items(items: list[Item], now: datetime, fetcher: Fetcher | None) -> dict[str, Offer | None]:
    base = store.data_dir()
    sources = build_sources(fetcher or Fetcher(), items, base)
    run_ = run_check(items, sources, now=now, trust=ShopTrust.load(base / "shops.json"))
    store.append_history(run_)
    latest = store.save_latest(items, run_)
    return {
        i.id: Offer.from_dict(latest["items"][i.id]["best"]) if latest["items"][i.id]["best"] else None
        for i in items
    }


def _save_item(item: Item) -> None:
    items = [item if i.id == item.id else i for i in store.load_watchlist()]
    store.save_watchlist(items)


def _seed_alerts(item: Item, now: datetime) -> None:
    """Record today's price as already announced, so the next check doesn't alert about it."""
    base = store.data_dir()
    state = alerts.load_state(base)
    _, seeded = alerts.build_alerts([item], store.load_latest(base), {"items": {}}, now)
    state.setdefault("items", {})[item.id] = seeded["items"][item.id]
    alerts.save_state(base, state)


def _where(offer: Offer) -> str:
    label = f"[{offer.where()}](<{offer.url}>)" if offer.url else offer.where()
    return label + (" ⚠️ unverified" if offer.trust == "unverified" else "")
