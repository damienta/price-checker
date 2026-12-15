import json
from datetime import datetime, timezone

import httpx
import pytest

from price_checker import alerts, cli, commands, discord, settings, store
from price_checker.http import Fetcher, new_client
from price_checker.models import Item

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
PAGE = """<html><head><title>Ninja Air Fryer AF101 | Shop</title>
<script type="application/ld+json">{"@type":"Product","name":"Ninja Air Fryer AF101",
"offers":{"@type":"Offer","price":"79.00","priceCurrency":"GBP",
"availability":"https://schema.org/InStock"}}</script></head></html>"""


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("PRICE_CHECKER_DATA", str(tmp_path))
    for key in ("DISCORD_BOT_TOKEN", "DISCORD_CHANNEL_ID", "DISCORD_WEBHOOK_URL", "EBAY_CLIENT_ID", "SERPAPI_KEY"):
        monkeypatch.delenv(key, raising=False)
    return tmp_path


def fetcher(page=PAGE, status=200):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(status, text=page)

    return Fetcher(new_client(transport=httpx.MockTransport(handler)), delay=0)


def test_add_reads_the_page_checks_it_and_sets_a_target(data):
    result = commands.add("https://shop.test/af101", None, None, NOW, fetcher())
    assert result.ok
    assert "Now tracking **Ninja Air Fryer AF101**" in result.text
    assert "**£79.00**" in result.text
    [item] = store.load_watchlist()
    assert (item.id, item.target_price, item.min_price) == ("ninja-air-fryer-af101", 71, 31.6)
    assert "Target: **£71.00**" in result.text
    # Today's price counts as already announced, so the next check stays quiet.
    lines, _ = alerts.build_alerts([item], store.load_latest(), alerts.load_state(data), NOW)
    assert lines == []
    # Adding the same link again with a target just updates the target.
    again = commands.add("https://shop.test/af101", 75, None, NOW, fetcher())
    assert "Target for **Ninja Air Fryer AF101** is now **£75.00**" in again.text
    assert len(store.load_watchlist()) == 1


def test_add_explains_unreadable_pages(data):
    assert not commands.add("not a link", None, None, NOW).ok
    result = commands.add("https://shop.test/x", None, None, NOW, fetcher(status=403))
    assert not result.ok and "HTTP 403" in result.text and "PriceSpy" in result.text
    assert store.load_watchlist() == []


def test_remove_by_name_and_target(data):
    store.save_watchlist([Item(id="airpods-pro-3", name="Apple AirPods Pro 3", target_price=160)])
    assert commands.set_target("pro 3", 150).text.startswith("🎯 Target for **Apple AirPods Pro 3** is now **£150.00** (was £160.00)")
    assert store.load_watchlist()[0].target_price == 150
    assert not commands.remove("sony").ok
    assert "Stopped tracking **Apple AirPods Pro 3**" in commands.remove("apple airpods pro 3").text
    assert store.load_watchlist() == []


def test_stop_and_start(data):
    assert "1 week" in commands.run("stop", {"for": "1w"}, NOW).text
    assert not settings.notifications_on(settings.load(data), NOW)
    assert commands.run("start", {}, NOW).text == "🔔 Alerts are back on."
    assert settings.notifications_on(settings.load(data), NOW)
    assert not commands.run("dance", {}, NOW).ok


def test_send_prefers_the_bot(monkeypatch):
    sent = []

    def handler(request):
        sent.append((str(request.url), request.headers.get("authorization"), json.loads(request.content)))
        return httpx.Response(200, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setenv("DISCORD_BOT_TOKEN", "tok")
    monkeypatch.setenv("DISCORD_CHANNEL_ID", "123")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.test/hook")
    assert discord.send("hi", client=client)
    assert discord.send("there", channel_id="456", client=client)
    assert [(u, a) for u, a, _ in sent] == [
        ("https://discord.com/api/v10/channels/123/messages", "Bot tok"),
        ("https://discord.com/api/v10/channels/456/messages", "Bot tok"),
    ]
    assert sent[0][2]["allowed_mentions"] == {"parse": []}


def test_alert_cli_is_quiet_without_changes_and_respects_stop(data, capsys):
    store.save_watchlist([Item(id="a", name="A", target_price=100)])
    best = {"item_id": "a", "source": "S", "price": 120, "url": "u"}
    (data / "latest.json").write_text(json.dumps({"items": {"a": {"best": best, "offers": [best]}}}))
    assert cli.main(["alert", "--post"]) == 0
    assert "Nothing worth an alert" in capsys.readouterr().out

    best["price"] = 90
    (data / "latest.json").write_text(json.dumps({"items": {"a": {"best": best, "offers": [best]}}}))
    settings.pause(data, datetime.now(timezone.utc), None)
    assert cli.main(["alert", "--post"]) == 0
    out = capsys.readouterr().out
    assert "hit your target" in out and "paused" in out
    # Seen while paused, so it isn't announced again after /start.
    settings.resume(data)
    cli.main(["alert", "--post"])
    assert "Nothing worth an alert" in capsys.readouterr().out


def test_discord_command_cli_without_discord_still_runs(data, monkeypatch, capsys):
    monkeypatch.setenv("DISCORD_COMMAND", json.dumps({"command": "stop", "options": {"for": "1d"}, "channel_id": "9"}))
    assert cli.main(["discord-command"]) == 0
    assert "1 day" in capsys.readouterr().out
