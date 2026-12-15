# Architecture decision records

Short notes on why the project is built the way it is, so later changes (a frontend, other
users, a database) can be made knowing what each choice was trading off.

| # | Decision | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-files-in-git-not-a-database.md) | Store state as files in git, not a database | Accepted |
| [0003](0003-github-actions-for-scheduling.md) | Run the daily check on GitHub Actions | Accepted; daily digest superseded by 0015 |
| [0004](0004-discord-webhook-for-alerts.md) | Send alerts through a Discord webhook | Superseded by 0015 |
| [0005](0005-structured-data-over-html-scraping.md) | Read prices from structured data, not page HTML | Accepted |
| [0006](0006-respect-robots-and-identify-honestly.md) | Respect robots.txt and identify the bot honestly | Accepted |
| [0007](0007-comparison-sites-as-primary-sources.md) | Use price comparison sites as the main sources | Accepted |
| [0008](0008-optional-api-sources-behind-keys.md) | Keep paid-tier APIs optional and budgeted | Accepted |
| [0009](0009-claude-as-second-opinion.md) | Use Claude as a second opinion, not the main checker | Accepted |
| [0010](0010-how-prices-are-verified.md) | How prices are verified before you're alerted | Accepted |
| [0011](0011-static-site-reading-data-from-github.md) | A static website that reads data straight from GitHub | Accepted |
| [0012](0012-for-you-feed-from-hotukdeals.md) | A "For you" feed built from HotUKDeals RSS | Accepted |
| [0013](0013-shop-trust-levels.md) | Name the real shop, and decide which shops to believe | Accepted |
| [0014](0014-add-items-through-github-issues.md) | Add and remove items from the website through GitHub issues | Accepted |
| [0015](0015-alerts-on-change-and-a-discord-bot.md) | Alert only on change, and run it from a Discord bot | Accepted |

## Adding one

Copy [template.md](template.md) to the next number, e.g. `0011-short-title.md`, and add it to
the table. Write one when a choice would be expensive to reverse, or when someone could
reasonably ask "why didn't you just...?". If a later decision replaces an earlier one, mark the
old one `Superseded by 00NN` rather than deleting it.
