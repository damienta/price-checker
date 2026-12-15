# price-checker

A personal UK price tracker, run from Discord. `/add` a link and it checks UK shops, price
comparison sites and deal communities every 3 hours. It only messages you when something
changes: an item hits your target, drops £10 or 5%, or gets a new deal.

It runs for free on GitHub Actions. There is no server and no database: the watchlist and price
history are JSON and CSV files in [`data/`](data/), committed by each check. The bot is a
free Cloudflare Worker ([`bot/`](bot/)).

**Website:** <https://damienta.github.io/price-checker/> shows today's prices, price history
and a **For you** feed of HotUKDeals deals ranked by what you follow (`web/`, React + Vite).

```
 you in Discord ── /add /remove /target /stop /start /check ──► Cloudflare Worker (bot/)
                                                                     │ checks it's you
          /prices /status answered straight from data/ ◄─────────────┤
                                                                     ▼
                                             GitHub Action "Discord command" ──► data/
                                                                     │
                                                                     └──► reply in Discord

 every 3h  GitHub Action ──► check every source ──► data/latest.json, data/history.csv
                                  │
                                  └──► alert in Discord, only if something changed

 07:15     Claude routine ──► searches by name (incl. Amazon, Argos), finds cheaper prices
 every 3h  GitHub Action ──► HotUKDeals feeds ──► data/feed.json   (For you)
 website (GitHub Pages) ◄── reads data/*.json straight from the repo
```

## For you feed

Edit [`data/interests.json`](data/interests.json) to choose what the feed favours:

```json
{
  "tags": ["headphones", "apple", "lego"],        // HotUKDeals tag slugs, from hotukdeals.com/tag/<slug>
  "categories": ["Electronics", "Gaming"],        // boost these categories
  "keywords": ["OLED", "Switch 2"],               // boost titles containing these
  "muted_categories": ["Groceries"],              // never show
  "muted_merchants": [],
  "muted_words": ["refurbished"]
}
```

Watchlist items count automatically: a deal for something you track goes to the top.

## Price sources

| Source | What it gives | Setup |
|---|---|---|
| **Product pages** (Currys, John Lewis, AO, Richer Sounds, ...) | That shop's price and stock, from the page's schema.org data | none |
| **PriceSpy UK** product pages | Lowest price across every shop PriceSpy tracks, per colour | none |
| **PriceRunner UK** product pages | Cheapest shop and its price | none |
| **HotUKDeals** RSS (per tag, plus "new" and "hot") | Deals and voucher codes people post, often before shops advertise them | none |
| **eBay UK** Browse API | Cheapest new buy-it-now listings delivered to the UK | free eBay developer keys |
| **Google Shopping UK** via SerpApi | Prices from shops not covered above | free SerpApi key (250 searches/month, budgeted automatically) |
| **Claude routine** | Anything else on the web, including Amazon and Argos | a Claude subscription |

The script uses an honest user agent (`price-checker/0.1`), waits between requests to the same
site, and obeys robots.txt, including wildcard rules. That's why it reads PriceRunner product
pages but not its search results, and HotUKDeals feeds but not its search.

## Alerts

Only when something changed since the last check:

```
🔔 Price alert
🔥 AirPods 4 ANC hit your target: £99.00 at Argos · was £107.49 · target £100.00 · lowest in 30 days
📉 Sony WH-1000XM5 dropped to £229.00 at Currys · was £249.00 · target £220.00
🆕 Air fryer deal: £74.99 at Argos · Ninja AF101 with code ...
```

## Discord commands

| Command | Does |
|---|---|
| `/add url:<link> [target:<£>] [name:<text>]` | Track a product; replies with today's best price |
| `/remove item:<name>` | Stop tracking (autocompletes) |
| `/target item:<name> price:<£>` | Change a target |
| `/stop [for:1 day…2 weeks]` / `/start` | Pause and resume alerts; checks keep running |
| `/prices` | Best price for everything, instantly |
| `/status` | Alerts on or off, last check, anything broken |
| `/check` | Check everything now |

## Commands

```bash
uv sync
uv run price-checker add "Sony WH-1000XM5" --target 250 --url https://pricespy.co.uk/product.php?p=... --tag headphones
uv run price-checker probe https://www.currys.co.uk/products/...   # can the script read this page?
uv run price-checker check            # check everything now
uv run price-checker list             # latest prices
uv run price-checker alert            # what would be alerted now (--post sends it)
uv run price-checker digest           # summary of every item
uv run price-checker feed             # rebuild the For you feed
uv run pytest -q

cd web && npm install && npm run dev  # website on localhost, reading your local data/
cd bot && npm test                    # the Discord bot's tests
```

Setup: **[docs/SETUP.md](docs/SETUP.md)**. The Claude routine: [docs/claude-routine.md](docs/claude-routine.md).
Why it's built this way: [docs/adr/](docs/adr/README.md).

> This repo is public, so the watchlist and price history are public too. Secrets (the Discord
> bot token, GitHub token, API keys) live only in GitHub Actions and Cloudflare secrets.
