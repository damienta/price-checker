# 0015. Alert only on change, and run it from a Discord bot

- **Status:** Accepted
- **Date:** 2026-12-15
- **Supersedes:** the daily 8am digest in [0003](0003-github-actions-for-scheduling.md) and the
  webhook in [0004](0004-discord-webhook-for-alerts.md)

## Context

A digest every morning is noise when nothing has changed, and most days nothing has. The
"post once a day after 8am" gate also meant a day could go unchecked: on 14 December GitHub
started every scheduled run before 8am UK time, so all of them skipped.

Changing the watchlist meant opening the website and confirming a GitHub issue, or asking
Claude Code. The user wants to do it from Discord, where the alerts already are: `/add <link>`,
`/remove <item>`, `/stop`.

A webhook can only send. Receiving slash commands needs something Discord can call.

## Options considered

- **A full bot (discord.py on a VPS or Fly.io)**: always-on gateway connection. Costs money or
  free-tier juggling, and is one more server to keep alive, for a few commands a week.
- **One AI assistant bot doing everything**: what the user may want eventually, but it needs the
  same always-on host plus per-message API costs. The checking itself is better done by
  predictable code (see 0009).
- **Discord "interactions endpoint" on a Cloudflare Worker**: Discord sends each slash command to
  an HTTPS URL. A Worker is free at this volume, has no server to run, and only wakes up when
  called. Chosen.
- **Have the Worker edit the data itself** (commit through the GitHub API): would duplicate the
  Python logic (reading pages, picking a name, running a first check) in JavaScript.

## Decision

**Alerts.** The check runs every 3 hours, and posts only when something changed (`alerts.py`):

- an item reaches its target (once per crossing)
- the best price falls by £10 or 5%, whichever is smaller, since the last alert
- a new HotUKDeals post for a tracked item, or a cheaper price found by the Claude routine
- no price at all for an item for 3 days

`data/alert_state.json` remembers what has been announced. `data/settings.json` holds the mute
switch; while muted, checks and the website carry on and only the posts stop.

**Commands.** `bot/` is a Cloudflare Worker registered as the Discord application's
interactions endpoint. It verifies Discord's Ed25519 signature and accepts commands only from
the owner's Discord user id, in the price channel. `/prices` and `/status` are answered by the
Worker from the data files. Commands that change data (`/add`, `/remove`, `/target`, `/stop`,
`/start`, `/check`) start the `discord-command` workflow through `repository_dispatch`; the
Python code does the work, `scripts/save-data.sh` commits it, and the bot posts the result in the
channel.

**One sender.** Alerts and replies are both posted by the bot (bot token + channel id). The
webhook still works as a fallback if the bot isn't set up.

The website's Add/Remove buttons (0014) stay as a second way in.

## Consequences

- Quiet days are silent. `/status` and `/prices` answer "is it still working?".
- Commands that change data take 30 to 60 seconds, because they run a GitHub Action. The Worker
  replies straight away so Discord doesn't time out.
- New secrets: a Discord bot token (GitHub), and in Cloudflare the Discord public key, a
  fine-grained GitHub token for this repo only, the owner's user id and the channel id.
- Several workflows can now write `data/` at the same moment. `scripts/save-data.sh` rebuilds on
  the newest `main` instead of merging, so they don't conflict.
- Adding other personal bots later (train delays) can reuse the same Discord application and
  Worker pattern: one bot to talk to, separate code behind each set of commands.
- Revisit if commands need to be instant (move the logic into the Worker), or if a
  conversational assistant is added (the Worker can pass messages to Claude with these
  commands as its tools).
