# Setup guide

About 25 minutes for the core, plus 10 minutes each for the optional extras.

## 1. Make the Discord bot

1. Go to <https://discord.com/developers/applications> → **New Application**, name it
   "Price Checker".
2. **General Information**: copy the **Application ID** and the **Public Key** somewhere for
   the next steps.
3. **Bot** → **Reset Token** → copy the **token**. Treat it like a password: anyone with it can
   post as your bot.
4. **OAuth2** → **URL Generator**: tick **bot** and **applications.commands**, then under bot
   permissions tick **View Channels** and **Send Messages**. Open the URL at the bottom and add
   the bot to your server.
5. In Discord: **User Settings** → **Advanced** → turn on **Developer Mode**. Now you can
   right-click to copy ids:
   - your `#prices` channel → **Copy Channel ID**
   - your server icon → **Copy Server ID**
   - your own name → **Copy User ID**

## 2. Give GitHub the bot token

On <https://github.com/damienta/price-checker/settings/secrets/actions>:

1. **Secrets** tab → **New repository secret**: `DISCORD_BOT_TOKEN`, the bot token.
2. **Variables** tab → **New repository variable**: `DISCORD_CHANNEL_ID`, the channel id.
3. Once the bot works you can delete the old `DISCORD_WEBHOOK_URL` secret. While it's still
   there, it's used only if the bot isn't set up.

If a "Save prices to the repo" step ever fails with a permissions error, go to
**Settings → Actions → General → Workflow permissions**, choose **Read and write permissions**
and save.

## 3. Make a GitHub token for the bot

The bot starts GitHub Actions and reads the data files, so it needs its own token.

1. GitHub → your avatar → **Settings** → **Developer settings** → **Personal access tokens** →
   **Fine-grained tokens** → **Generate new token**.
2. Repository access: **Only select repositories** → `damienta/price-checker`.
3. Repository permissions → **Contents: Read and write**. Nothing else.
4. Expiry: up to a year. Put a reminder in your calendar to renew it.

## 4. Deploy the bot to Cloudflare (free)

In a terminal:

```bash
cd C:\Coding\price-checker\bot
npx wrangler@4 login
npx wrangler@4 deploy
```

It prints the bot's address, like `https://price-checker-bot.<your-name>.workers.dev`.
Then give it its secrets. Each command asks you to paste the value:

```bash
npx wrangler@4 secret put DISCORD_PUBLIC_KEY
npx wrangler@4 secret put GITHUB_TOKEN
npx wrangler@4 secret put OWNER_ID
npx wrangler@4 secret put CHANNEL_ID
```

`OWNER_ID` is your Discord user id and `CHANNEL_ID` the `#prices` channel id from step 1. The
bot ignores commands from anyone else, and from any other channel.

## 5. Connect Discord to the bot

1. Developer portal → your app → **General Information** → **Interactions Endpoint URL**: paste
   the address from step 4 and **Save Changes**. Discord tests it first; if it won't save, check
   `DISCORD_PUBLIC_KEY`.
2. Register the slash commands. In PowerShell, from the `bot` folder:

   ```powershell
   $env:DISCORD_APP_ID = "<application id>"
   $env:DISCORD_BOT_TOKEN = "<bot token>"
   $env:DISCORD_GUILD_ID = "<server id>"
   npm run register
   ```

   Run this again whenever `bot/src/commands.js` changes.

## 6. Try it

In `#prices`, type:

- `/status`: alerts on or off, and when prices were last checked
- `/prices`: today's best prices
- `/check`: checks everything now and replies in a minute or two

Prices are checked every 3 hours. You only get a message when something changes:

| Alert | When |
|---|---|
| 🔥 Hit target | The best price reaches your target (once each time it crosses) |
| 📉 Dropped | It falls £10 or 5%, whichever is smaller, since the last alert |
| 🆕 Deal | A new HotUKDeals post for something you track |
| 🔍 Claude | The Claude routine found it cheaper somewhere the script can't check |
| ⚠️ Broken | No price at all for an item for 3 days |

## 7. Add items

From Discord, paste a link (PriceSpy or PriceRunner work best: they list most UK shops):

```
/add url:https://pricespy.co.uk/product.php?p=13854647 target:100
```

The bot reads the page, names the item, checks the price and replies. Leave out `target` and
it sets one 10% under today's best. Then:

- `/target item:AirPods price:95` changes a target (the item name autocompletes)
- `/remove item:AirPods` stops tracking it
- `/stop for:1 week` pauses alerts, `/start` turns them back on

For a thorough setup (several shop links, HotUKDeals tags, search words), open Claude Code in
`C:\Coding\price-checker` and ask, for example:

> Track the Sony WH-1000XM5 in black, alert me under £250.

Claude follows `CLAUDE.md`: it finds the PriceSpy and PriceRunner pages, checks each link with
`price-checker probe`, picks search words and a HotUKDeals tag, runs a first check, then
commits and pushes.

To run the commands yourself you need [uv](https://docs.astral.sh/uv/) installed, then:

```bash
uv sync
uv run price-checker list
```

## 8. Set up the Claude routine

Follow [claude-routine.md](claude-routine.md). It runs at 7:15 on your Claude subscription,
searches each item by name (including Amazon and Argos), double-checks the script's prices and
adds new links it finds. If it finds something cheaper, the next check alerts you with 🔍 Claude.

## 9. Optional: eBay (free)

1. Sign up at <https://developer.ebay.com> with your eBay account.
2. **Hi, <name>** → **Application Keysets** → create a **Production** keyset.
   (eBay may ask you to fill in the "marketplace account deletion" notice. Choosing the
   exemption "I do not persist eBay data" is accurate here: the script keeps prices, not
   eBay user data.)
3. Add two repository secrets: `EBAY_CLIENT_ID` (the **App ID**) and `EBAY_CLIENT_SECRET`
   (the **Cert ID**).

## 10. Optional: Google Shopping (free, 250 searches a month)

1. Sign up at <https://serpapi.com> and copy your API key from the dashboard.
2. Add a repository secret `SERPAPI_KEY`.

The script spends at most about 8 searches a day, rotating through your items, and stops for
the month before reaching the free limit. To change the budget, add a repository **variable**
(same settings page, **Variables** tab) called `SERPAPI_MONTHLY_BUDGET`.

## 11. The website and For you feed

1. Go to <https://github.com/damienta/price-checker/settings/pages>.
2. Under **Build and deployment → Source**, choose **GitHub Actions**.
3. Go to **Actions → Website → Run workflow**. When it finishes, the site is at
   <https://damienta.github.io/price-checker/>.
4. Go to **Actions → For you feed → Run workflow** to fill the feed straight away. After that
   it refreshes itself every few hours.
5. Edit `data/interests.json` (on GitHub with the ✏️ button, or ask Claude) to choose the tags,
   categories and keywords the feed favours, and what to mute.

The site reads prices straight from the repo, so it updates as soon as a check commits. It only
redeploys when the website code changes.

## Good to know

- **Amazon and Argos** block scripts, so they're covered by the Claude routine rather than the
  regular check. For alerts on Amazon specifically, a free [camelcamelcamel](https://uk.camelcamelcamel.com)
  alert works well alongside this.
- **"Couldn't check" lines** mean a site blocked the request or the page changed. If one keeps
  appearing, ask Claude to replace that link.
- **Public repo:** anyone can see what you're tracking and the prices. Making it private keeps
  the Discord alerts and commands working (Actions is free at this usage), but the website would stop
  loading data, because it reads the files from the public repo.
- **If checks stop:** GitHub turns off scheduled workflows in repos with no activity for
  60 days. The data commits should count as activity, but if `/status` shows an old "last
  checked", re-enable **Price check** in the Actions tab.
- **The bot's GitHub token expires** after the time you chose in step 3. When it does,
  commands reply "GitHub said 401": make a new token and run
  `npx wrangler@4 secret put GITHUB_TOKEN` again.
