"""Post to Discord.

The bot (DISCORD_BOT_TOKEN + DISCORD_CHANNEL_ID) is the normal way: the same bot answers the
slash commands, so alerts and replies come from one name. A webhook (DISCORD_WEBHOOK_URL)
still works on its own if the bot isn't set up.
"""

from __future__ import annotations

import os
import sys
import time

import httpx

LIMIT = 2000  # Discord's maximum message length
SUPPRESS_EMBEDS = 1 << 2


def split_message(text: str, limit: int = LIMIT) -> list[str]:
    """Split on line breaks so no message is over Discord's limit."""
    chunks: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit:
            chunks.append(current)
            current = line
        else:
            current = candidate
    if current.strip():
        chunks.append(current)
    return chunks


API = "https://discord.com/api/v10"


def post(webhook_url: str, text: str, client: httpx.Client | None = None) -> None:
    _send(webhook_url, {}, text, {"username": "Price Checker"}, client)


def post_as_bot(token: str, channel_id: str, text: str, client: httpx.Client | None = None) -> None:
    _send(f"{API}/channels/{channel_id}/messages", {"Authorization": f"Bot {token}"}, text, {}, client)


def send(text: str, channel_id: str | None = None, client: httpx.Client | None = None) -> bool:
    """Post with the bot if it's configured, else the webhook. Returns whether anything was sent.

    Not being configured is a warning, not an error: the check itself worked.
    """
    token = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    channel = (channel_id or os.environ.get("DISCORD_CHANNEL_ID", "")).strip()
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if token and channel:
        post_as_bot(token, channel, text, client)
        return True
    if webhook:
        post(webhook, text, client)
        return True
    # In GitHub Actions the ::warning:: prefix shows it on the run's summary page.
    prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") else ""
    print(f"{prefix}Discord isn't set up (no DISCORD_BOT_TOKEN and DISCORD_CHANNEL_ID, or "
          "DISCORD_WEBHOOK_URL), so nothing was sent. See docs/SETUP.md.", file=sys.stderr)
    return False


def _send(url: str, headers: dict[str, str], text: str, extra: dict, client: httpx.Client | None) -> None:
    client = client or httpx.Client(timeout=20.0)
    for chunk in split_message(text):
        payload = {
            "content": chunk,
            "flags": SUPPRESS_EMBEDS,
            "allowed_mentions": {"parse": []},
            **extra,
        }
        for _ in range(3):
            response = client.post(url, json=payload, headers=headers)
            if response.status_code == 429:
                time.sleep(float(response.json().get("retry_after", 1)))
                continue
            response.raise_for_status()
            break
        else:
            raise RuntimeError("Discord kept rate limiting us")
