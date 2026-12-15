"""Alerts: after each check, decide whether anything is worth a Discord message.

Nothing is posted unless one of these happens (see docs/adr/0015):

- 🔥 an item reaches its target price (once each time it crosses below the target)
- 📉 the best price falls by at least £10 or 5%, whichever is smaller, since the last alert
- 🆕 a HotUKDeals post for a tracked item that wasn't seen before
- 🔍 the Claude routine found it cheaper somewhere the script doesn't check
- ⚠️ no price at all for an item for 3 days

What has already been announced is kept per item in data/alert_state.json, so the same
price or deal never alerts twice.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from price_checker.findings import Finding
from price_checker.models import CheckError, Item, Offer
from price_checker.store import lowest_since

FILE = "alert_state.json"
DROP_POUNDS = 10.0
DROP_FRACTION = 0.05
BROKEN_AFTER = timedelta(days=3)


def money(value: float) -> str:
    return f"£{value:,.2f}"


def link(label: str, url: str) -> str:
    # <url> stops Discord from unfurling a preview for every link.
    return f"[{label}](<{url}>)" if url else label


def drop_needed(price: float) -> float:
    """How far the price must fall from the last alerted price to alert again."""
    return min(DROP_POUNDS, price * DROP_FRACTION)


def load_state(base: Path) -> dict[str, Any]:
    path = base / FILE
    if not path.exists():
        return {"items": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_state(base: Path, state: dict[str, Any]) -> None:
    (base / FILE).write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build_alerts(
    items: list[Item],
    latest: dict[str, Any],
    state: dict[str, Any],
    now: datetime,
    history: list[dict[str, str]] | None = None,
    findings: list[Finding] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Returns the alert lines (empty when there's nothing to say) and the updated state."""
    entries = latest.get("items", {})
    old = state.get("items", {})
    new_state: dict[str, Any] = {"items": {}}
    lines: list[str] = []
    for item in items:
        entry = entries.get(item.id)
        st = dict(old.get(item.id, {}))
        if entry:
            lines += _price_alerts(item, entry, st, now, history or [])
            lines += _deal_alerts(item, entry, st, now)
            lines += _finding_alerts(item, entry, st, [f for f in findings or [] if f.item_id == item.id])
        new_state["items"][item.id] = st
    return lines, new_state


def format_message(lines: list[str]) -> str:
    return "## 🔔 Price alert\n" + "\n".join(lines)


def _price_alerts(
    item: Item, entry: dict[str, Any], st: dict[str, Any], now: datetime, history: list[dict[str, str]]
) -> list[str]:
    best = Offer.from_dict(entry["best"]) if entry.get("best") else None
    if best is None:
        return _broken_alert(item, entry, st, now)
    st.pop("no_price_since", None)
    st.pop("broken_alerted", None)

    price = best.price
    target = item.target_price
    below = target is not None and price <= target
    was_below = st.get("below_target", False)
    alerted = st.get("alerted_price")
    st["below_target"] = below

    if below and not was_below:
        kind = "🔥"
        headline = f"hit your target: **{money(price)}**"
    elif alerted is not None and price <= alerted - drop_needed(alerted) + 0.005:
        kind = "📉"
        headline = f"dropped to **{money(price)}**"
    else:
        # First sighting, no real change, or a rise: remember the price without alerting, so a
        # later drop is measured from where the price actually is.
        if alerted is None or price > alerted:
            st["alerted_price"] = price
        return []

    st["alerted_price"] = price
    notes = []
    if alerted is not None and price < alerted:
        notes.append(f"was {money(alerted)}")
    if target is not None:
        notes.append(f"target {money(target)}")
    earlier = [r for r in history if r.get("checked_at") != entry.get("checked_at")]
    low = lowest_since(earlier, item, 30, now)
    if low is not None and price < low:
        notes.append("lowest in 30 days")
    if best.trust == "unverified":
        notes.append("⚠️ unverified shop, check reviews")
    line = f"{kind} **{item.name}** {headline} at {link(best.where(), best.url)}"
    return [line + (" · " + " · ".join(notes) if notes else "")]


def _broken_alert(item: Item, entry: dict[str, Any], st: dict[str, Any], now: datetime) -> list[str]:
    since = st.get("no_price_since")
    if since is None:
        st["no_price_since"] = now.isoformat(timespec="seconds")
        return []
    if st.get("broken_alerted") or now - datetime.fromisoformat(since) < BROKEN_AFTER:
        return []
    st["broken_alerted"] = True
    errors = [CheckError.from_dict(e) for e in entry.get("errors", [])]
    why = "; ".join(f"{e.source}: {e.reason}" for e in errors[:3]) or "no prices found anywhere"
    return [f"⚠️ **{item.name}** hasn't had a price for 3 days ({why})"]


def _deal_alerts(item: Item, entry: dict[str, Any], st: dict[str, Any], now: datetime) -> list[str]:
    deals = [Offer.from_dict(o) for o in entry.get("offers", []) if o.get("kind") == "deal"]
    seen_until = st.get("deals_seen_until")
    newest = max((d.posted_at for d in deals if d.posted_at), default=None)
    if seen_until is None:
        # First time this item is checked: mark what's already there as seen, don't announce it.
        st["deals_seen_until"] = newest or now.isoformat(timespec="seconds")
        return []
    lines = []
    for deal in sorted(deals, key=lambda d: d.posted_at):
        if deal.posted_at and deal.posted_at > seen_until:
            where = f" at {deal.seller}" if deal.seller else ""
            lines.append(
                f"🆕 **{item.name}** deal: {money(deal.price)}{where} · {link(deal.title[:90], deal.url)}"
            )
    if newest and newest > seen_until:
        st["deals_seen_until"] = newest
    return lines


def _finding_alerts(
    item: Item, entry: dict[str, Any], st: dict[str, Any], findings: list[Finding]
) -> list[str]:
    best = (entry.get("best") or {}).get("price")
    seen = list(st.get("findings_seen", []))
    lines = []
    for f in findings:
        if f.kind != "cheaper" or f.price is None or (best is not None and f.price >= best):
            continue
        key = f"{f.seller}|{f.price}|{f.url}"
        if key in seen:
            continue
        seen.append(key)
        note = f" · {f.note}" if f.note else ""
        lines.append(f"🔍 Claude found **{item.name}** for **{money(f.price)}** at {link(f.seller or 'link', f.url)}{note}")
    if seen:
        st["findings_seen"] = seen[-20:]
    return lines
