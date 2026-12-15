import assert from "node:assert/strict";
import { afterEach, beforeEach, test } from "node:test";

import worker from "../src/index.js";
import { COMMANDS, RUN_ON_GITHUB } from "../src/commands.js";

const { privateKey, publicKey } = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
const toHex = (buf) => Buffer.from(buf).toString("hex");
const PUBLIC_KEY = toHex(await crypto.subtle.exportKey("raw", publicKey));
const ENV = { DISCORD_PUBLIC_KEY: PUBLIC_KEY, GITHUB_TOKEN: "gh", GITHUB_REPO: "me/repo", OWNER_ID: "42", CHANNEL_ID: "7" };

const DATA = {
  "watchlist.json": { items: [{ id: "airpods-pro-3", name: "Apple AirPods Pro 3", target_price: 160 },
                              { id: "airpods-4-anc", name: "Apple AirPods 4 ANC", target_price: 100 }] },
  "latest.json": { checked_at: "2026-12-15T09:00:00+00:00", items: {
    "airpods-pro-3": { best: { price: 174, source: "PriceSpy", seller: "Joybuy", url: "https://x.test/j", trust: "unverified" } },
    "airpods-4-anc": { best: { price: 99, source: "Argos", seller: "", url: "https://argos.test/a", trust: "trusted" } },
  } },
};

let calls;
beforeEach(() => {
  calls = [];
  globalThis.fetch = async (url, init = {}) => {
    calls.push({ url: String(url), init });
    if (String(url).endsWith("/dispatches")) return new Response(null, { status: 204 });
    const file = String(url).match(/contents\/data\/([^?]+)/)?.[1];
    if (file && DATA[file]) return new Response(JSON.stringify(DATA[file]));
    return new Response("not found", { status: 404 });
  };
});
afterEach(() => delete globalThis.fetch);

async function send(interaction, { sign = true } = {}) {
  const body = JSON.stringify(interaction);
  const timestamp = "1700000000";
  const signature = toHex(await crypto.subtle.sign({ name: "Ed25519" }, privateKey, new TextEncoder().encode(timestamp + body)));
  const headers = { "x-signature-timestamp": timestamp, "x-signature-ed25519": sign ? signature : "00".repeat(64) };
  const res = await worker.fetch(new Request("https://bot.test/", { method: "POST", body, headers }), ENV);
  return { status: res.status, body: res.status === 200 ? await res.json() : null };
}

const command = (name, options = [], extra = {}) => ({
  type: 2, channel_id: "7", member: { user: { id: "42" } }, data: { name, options }, ...extra,
});

test("rejects requests Discord didn't sign", async () => {
  assert.equal((await send({ type: 1 }, { sign: false })).status, 401);
  assert.deepEqual((await send({ type: 1 })).body, { type: 1 });
});

test("only the owner, only in the price channel", async () => {
  const stranger = await send(command("prices", [], { member: { user: { id: "99" } } }));
  assert.match(stranger.body.data.content, /only takes commands from its owner/);
  assert.equal(stranger.body.data.flags & 64, 64);
  const elsewhere = await send(command("prices", [], { channel_id: "8" }));
  assert.match(elsewhere.body.data.content, /<#7>/);
  assert.equal(calls.length, 0);
});

test("/add starts the GitHub Action with the options", async () => {
  const { body } = await send(command("add", [{ name: "url", value: "https://pricespy.co.uk/product.php?p=1" }, { name: "target", value: 90 }]));
  assert.match(body.data.content, /^⏳ Reading/);
  const [call] = calls;
  assert.equal(call.url, "https://api.github.com/repos/me/repo/dispatches");
  assert.equal(call.init.headers.authorization, "Bearer gh");
  assert.deepEqual(JSON.parse(call.init.body), {
    event_type: "discord-command",
    client_payload: { command: "add", options: { url: "https://pricespy.co.uk/product.php?p=1", target: 90 }, channel_id: "7" },
  });
});

test("/prices answers from the data files", async () => {
  const { body } = await send(command("prices"));
  const text = body.data.content;
  assert.match(text, /\*\*Apple AirPods Pro 3\*\*: \*\*£174\.00\*\* at \[Joybuy \(via PriceSpy\)\]\(<https:\/\/x\.test\/j>\) ⚠️ unverified · £14\.00 above target/);
  assert.match(text, /\*\*Apple AirPods 4 ANC\*\*: \*\*£99\.00\*\* at \[Argos\]\(<https:\/\/argos\.test\/a>\) · 🔥 under your £100\.00 target/);
  assert.match(text, /<t:1797325200:R>/);
});

test("/status shows alerts on and the last check", async () => {
  const { body } = await send(command("status"));
  assert.match(body.data.content, /Alerts are \*\*on\*\*/);
  assert.match(body.data.content, /Tracking \*\*2\*\* items/);
});

test("autocomplete suggests matching items", async () => {
  const { body } = await send({ type: 4, member: { user: { id: "42" } }, channel_id: "7",
    data: { name: "remove", options: [{ name: "item", value: "4 a", focused: true }] } });
  assert.deepEqual(body, { type: 8, data: { choices: [{ name: "Apple AirPods 4 ANC", value: "airpods-4-anc" }] } });
});

test("a GitHub failure is reported, not swallowed", async () => {
  globalThis.fetch = async () => new Response("bad", { status: 401 });
  const { body } = await send(command("stop"));
  assert.match(body.data.content, /GitHub said 401/);
});

test("every command that changes data has a definition", () => {
  const names = new Set(COMMANDS.map((c) => c.name));
  for (const name of RUN_ON_GITHUB) assert.ok(names.has(name), name);
});
