from datetime import datetime, timedelta, timezone

from price_checker import settings
from price_checker.alerts import build_alerts, drop_needed
from price_checker.findings import Finding
from price_checker.models import Item

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
ITEM = Item(id="a", name="AirPods 4 ANC", target_price=100)


def latest(price=None, seller="Argos", trust="trusted", offers=(), errors=()):
    best = None
    if price is not None:
        best = {"item_id": "a", "source": "PriceSpy", "seller": seller, "price": price,
                "url": "https://shop.test/p", "trust": trust}
    return {"items": {"a": {"checked_at": NOW.isoformat(), "best": best,
                            "offers": [best, *offers] if best else list(offers), "errors": list(errors)}}}


def run(prices, item=ITEM):
    """Feed a series of best prices through the alerts, returning the lines each check makes."""
    state, out = {"items": {}}, []
    for i, price in enumerate(prices):
        lines, state = build_alerts([item], latest(price), state, NOW + timedelta(hours=3 * i))
        out.append(lines)
    return out, state


def test_drop_threshold_is_ten_pounds_or_five_percent():
    assert drop_needed(300) == 10
    assert drop_needed(100) == 5


def test_first_check_is_quiet_then_only_real_drops_alert():
    out, state = run([150, 149, 146, 142.5, 150, 139])
    assert out[0] == []          # first sighting
    assert out[1] == out[2] == []  # small moves
    assert out[3][0].startswith("📉 **AirPods 4 ANC** dropped to **£142.50**")
    assert "was £150.00" in out[3][0]
    assert out[4] == []          # rise: no alert, but the baseline moves up to £150
    assert out[5][0].startswith("📉") and "was £150.00" in out[5][0]
    assert state["items"]["a"]["alerted_price"] == 139


def test_target_alerts_once_per_crossing():
    out, _ = run([120, 99, 98, 120, 99.5])
    assert out[1][0].startswith("🔥 **AirPods 4 ANC** hit your target: **£99.00**")
    assert out[2] == []               # still below, tiny change
    assert out[3] == []               # back above
    assert out[4][0].startswith("🔥")  # crossed again


def test_unverified_shop_is_flagged():
    state = {"items": {"a": {"alerted_price": 130, "below_target": False}}}
    [line], _ = build_alerts([ITEM], latest(110, seller="Gadcet", trust="unverified"), state, NOW)
    assert "Gadcet (via PriceSpy)" in line and "unverified shop" in line


def test_new_deals_alert_once_and_existing_ones_are_skipped_at_first():
    def deal(posted, title):
        return {"item_id": "a", "source": "HotUKDeals", "price": 95, "url": "https://hukd.test/d",
                "kind": "deal", "posted_at": posted, "title": title, "seller": "Amazon"}

    old = deal("2026-12-14T10:00:00+00:00", "Old deal")
    lines, state = build_alerts([ITEM], latest(120, offers=[old]), {"items": {}}, NOW)
    assert lines == []
    new = deal("2026-12-15T08:00:00+00:00", "New deal")
    lines, state = build_alerts([ITEM], latest(120, offers=[old, new]), state, NOW)
    assert len(lines) == 1 and "New deal" in lines[0] and "at Amazon" in lines[0]
    lines, _ = build_alerts([ITEM], latest(120, offers=[old, new]), state, NOW)
    assert lines == []


def test_no_price_for_three_days_alerts_once():
    errors = [{"item_id": "a", "source": "PriceSpy", "reason": "HTTP 500"}]
    state = {"items": {}}
    for hours, expect in ((0, 0), (48, 0), (73, 1), (96, 0)):
        lines, state = build_alerts([ITEM], latest(errors=errors), state, NOW + timedelta(hours=hours))
        assert len(lines) == expect
    assert "PriceSpy: HTTP 500" in build_alerts(
        [ITEM], latest(errors=errors), {"items": {"a": {"no_price_since": "2026-12-01T00:00:00+00:00"}}}, NOW
    )[0][0]


def test_claude_finding_cheaper_than_best_alerts_once():
    state = {"items": {"a": {"alerted_price": 120}}}
    finding = Finding("a", "cheaper", 105.0, "Amazon", "https://amazon.test/x", "Prime only")
    lines, state = build_alerts([ITEM], latest(120), state, NOW, findings=[finding])
    assert lines == ["🔍 Claude found **AirPods 4 ANC** for **£105.00** at [Amazon](<https://amazon.test/x>) · Prime only"]
    assert build_alerts([ITEM], latest(120), state, NOW, findings=[finding])[0] == []


def test_removed_items_drop_out_of_the_state():
    _, state = build_alerts([], latest(120), {"items": {"a": {"alerted_price": 1}}}, NOW)
    assert state == {"items": {}}


def test_pause_and_resume(tmp_path):
    assert settings.notifications_on(settings.load(tmp_path), NOW)
    settings.pause(tmp_path, NOW, days=7)
    s = settings.load(tmp_path)
    assert not settings.notifications_on(s, NOW + timedelta(days=6))
    assert settings.notifications_on(s, NOW + timedelta(days=7, minutes=1))
    settings.pause(tmp_path, NOW, days=None)
    assert not settings.notifications_on(settings.load(tmp_path), NOW + timedelta(days=365))
    settings.resume(tmp_path)
    assert settings.notifications_on(settings.load(tmp_path), NOW)
