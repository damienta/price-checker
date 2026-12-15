// The price checker's Discord bot: a Cloudflare Worker that receives slash commands.
//
// Discord sends each command here as an HTTPS request (an "interaction"). The Worker:
//   1. checks Discord's signature, so nobody else can call it
//   2. only accepts commands from you (OWNER_ID), in your price channel (CHANNEL_ID)
//   3. answers /prices and /status itself, from the data files in the repo
//   4. for anything that changes data, starts the discord-command GitHub Action and replies
//      "on it"; the Action posts the result in the channel when it's done
//
// Secrets (wrangler secret put NAME): DISCORD_PUBLIC_KEY, GITHUB_TOKEN, OWNER_ID, CHANNEL_ID.
// GITHUB_REPO is set in wrangler.toml. See docs/SETUP.md.

import { RUN_ON_GITHUB } from "./commands.js";

const PING = 1;
const COMMAND = 2;
const AUTOCOMPLETE = 4;
const REPLY = 4;
const AUTOCOMPLETE_RESULT = 8;
const EPHEMERAL = 64; // only you can see the reply
const SUPPRESS_EMBEDS = 4; // no link previews

export default {
  async fetch(request, env) {
    if (request.method !== "POST") return new Response("Price checker bot is running.");
    const body = await request.text();
    if (!(await verify(request, body, env.DISCORD_PUBLIC_KEY))) {
      return new Response("Bad request signature", { status: 401 });
    }
    const interaction = JSON.parse(body);
    if (interaction.type === PING) return json({ type: PING });

    const userId = interaction.member?.user?.id ?? interaction.user?.id;
    if (userId !== env.OWNER_ID) {
      if (interaction.type === AUTOCOMPLETE) return json({ type: AUTOCOMPLETE_RESULT, data: { choices: [] } });
      return reply("This bot only takes commands from its owner.", true);
    }
    if (interaction.type === AUTOCOMPLETE) return json({ type: AUTOCOMPLETE_RESULT, data: { choices: await itemChoices(env, interaction) } });
    if (interaction.type !== COMMAND) return reply("I don't handle that.", true);
    if (env.CHANNEL_ID && interaction.channel_id !== env.CHANNEL_ID) {
      return reply(`Use price commands in <#${env.CHANNEL_ID}>.`, true);
    }

    const name = interaction.data.name;
    const options = Object.fromEntries((interaction.data.options ?? []).map((o) => [o.name, o.value]));
    try {
      if (name === "prices") return reply(await prices(env));
      if (name === "status") return reply(await status(env));
      if (RUN_ON_GITHUB.has(name)) {
        await dispatch(env, { command: name, options, channel_id: interaction.channel_id });
        return reply(acknowledge(name, options));
      }
      return reply(`I don't know /${name}.`, true);
    } catch (err) {
      console.error(err);
      return reply(`⚠️ Something went wrong: ${err.message}`, true);
    }
  },
};

// --- Discord ------------------------------------------------------------------

export async function verify(request, body, publicKey) {
  const signature = request.headers.get("x-signature-ed25519");
  const timestamp = request.headers.get("x-signature-timestamp");
  if (!signature || !timestamp || !publicKey) return false;
  try {
    const key = await crypto.subtle.importKey("raw", hex(publicKey), { name: "Ed25519" }, false, ["verify"]);
    return await crypto.subtle.verify({ name: "Ed25519" }, key, hex(signature), new TextEncoder().encode(timestamp + body));
  } catch {
    return false;
  }
}

function hex(text) {
  const bytes = new Uint8Array(text.length / 2);
  for (let i = 0; i < bytes.length; i++) bytes[i] = parseInt(text.substr(i * 2, 2), 16);
  return bytes;
}

function json(data) {
  return new Response(JSON.stringify(data), { headers: { "content-type": "application/json" } });
}

function reply(content, ephemeral = false) {
  const flags = SUPPRESS_EMBEDS | (ephemeral ? EPHEMERAL : 0);
  return json({ type: REPLY, data: { content: content.slice(0, 2000), flags, allowed_mentions: { parse: [] } } });
}

function acknowledge(name, options) {
  switch (name) {
    case "add":
      return `⏳ Reading <${options.url}> and checking prices. I'll post here in about a minute.`;
    case "remove":
      return "⏳ Removing it. I'll confirm here in a moment.";
    case "target":
      return `⏳ Setting the target to £${Number(options.price).toFixed(2)}…`;
    case "stop":
      return "⏳ Pausing alerts…";
    case "start":
      return "⏳ Turning alerts back on…";
    case "check":
      return "⏳ Checking every price now. Results in a minute or two.";
    default:
      return "⏳ On it…";
  }
}

// --- GitHub -------------------------------------------------------------------

function github(env, path, init = {}) {
  return fetch(`https://api.github.com/repos/${env.GITHUB_REPO}${path}`, {
    ...init,
    headers: {
      authorization: `Bearer ${env.GITHUB_TOKEN}`,
      "user-agent": "price-checker-bot",
      "x-github-api-version": "2022-11-28",
      ...init.headers,
    },
  });
}

async function dispatch(env, payload) {
  const res = await github(env, "/dispatches", {
    method: "POST",
    headers: { accept: "application/vnd.github+json", "content-type": "application/json" },
    body: JSON.stringify({ event_type: "discord-command", client_payload: payload }),
  });
  if (!res.ok) throw new Error(`GitHub said ${res.status}. Is GITHUB_TOKEN still valid?`);
}

// Through the API rather than raw.githubusercontent.com, which can be 5 minutes out of date.
async function readData(env, file, fallback) {
  const res = await github(env, `/contents/data/${file}?ref=main`, { headers: { accept: "application/vnd.github.raw+json" } });
  if (res.status === 404) return fallback;
  if (!res.ok) throw new Error(`couldn't read data/${file} (GitHub said ${res.status})`);
  return res.json();
}

// --- /prices, /status, autocomplete -------------------------------------------

const money = (n) => `£${Number(n).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const when = (iso) => (iso ? `<t:${Math.floor(Date.parse(iso) / 1000)}:R>` : "never");

function shop(best) {
  const label = best.seller && !best.seller.startsWith("cheapest of") && best.seller.toLowerCase() !== best.source.toLowerCase()
    ? `${best.seller} (via ${best.source})`
    : best.source;
  return (best.url ? `[${label}](<${best.url}>)` : label) + (best.trust === "unverified" ? " ⚠️ unverified" : "");
}

export async function prices(env) {
  const [watchlist, latest] = await Promise.all([
    readData(env, "watchlist.json", { items: [] }),
    readData(env, "latest.json", { items: {} }),
  ]);
  if (!watchlist.items.length) return "Nothing tracked yet. Add something with `/add`.";
  const lines = [`**Best prices** · checked ${when(latest.checked_at)}`];
  for (const item of watchlist.items) {
    const best = latest.items?.[item.id]?.best;
    if (!best) {
      lines.push(`• **${item.name}**: no price yet`);
      continue;
    }
    let target = "";
    if (item.target_price != null) {
      target = best.price <= item.target_price
        ? ` · 🔥 under your ${money(item.target_price)} target`
        : ` · ${money(best.price - item.target_price)} above target`;
    }
    lines.push(`• **${item.name}**: **${money(best.price)}** at ${shop(best)}${target}`);
  }
  if (env.SITE_URL) lines.push(`More on the website: <${env.SITE_URL}>`);
  return lines.join("\n");
}

export async function status(env) {
  const [watchlist, latest, settings] = await Promise.all([
    readData(env, "watchlist.json", { items: [] }),
    readData(env, "latest.json", { items: {} }),
    readData(env, "settings.json", { notifications: true }),
  ]);
  const paused = settings.notifications === false && !(settings.paused_until && Date.parse(settings.paused_until) <= Date.now());
  const alertsLine = !paused
    ? "🔔 Alerts are **on**"
    : settings.paused_until
      ? `🔕 Alerts are **paused** until ${when(settings.paused_until)}`
      : "🔕 Alerts are **paused** until you run `/start`";
  const broken = watchlist.items.filter((i) => !latest.items?.[i.id]?.best).map((i) => i.name);
  return [
    alertsLine,
    `Tracking **${watchlist.items.length}** item${watchlist.items.length === 1 ? "" : "s"}, last checked ${when(latest.checked_at)}. Checks run every 3 hours.`,
    broken.length ? `⚠️ No price right now for: ${broken.join(", ")}` : "✅ Every item has a price.",
  ].join("\n");
}

async function itemChoices(env, interaction) {
  const typed = String(interaction.data.options?.find((o) => o.focused)?.value ?? "").toLowerCase();
  const watchlist = await readData(env, "watchlist.json", { items: [] });
  return watchlist.items
    .filter((i) => i.name.toLowerCase().includes(typed) || i.id.includes(typed))
    .slice(0, 25)
    .map((i) => ({ name: i.name.slice(0, 100), value: i.id }));
}
