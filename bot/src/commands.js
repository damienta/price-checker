// The slash commands, as Discord wants them. `npm run register` sends this list to Discord.
// Option types: 3 = text, 10 = number.

export const COMMANDS = [
  {
    name: "add",
    description: "Track a product from a link (PriceSpy, PriceRunner or a shop page)",
    options: [
      { type: 3, name: "url", description: "Link to the product", required: true },
      { type: 10, name: "target", description: "Alert me at or under this price (£)", min_value: 1 },
      { type: 3, name: "name", description: "What to call it, if the page's name is messy", max_length: 100 },
    ],
  },
  {
    name: "remove",
    description: "Stop tracking something",
    options: [{ type: 3, name: "item", description: "Which item", required: true, autocomplete: true }],
  },
  {
    name: "target",
    description: "Change the price that counts as a deal",
    options: [
      { type: 3, name: "item", description: "Which item", required: true, autocomplete: true },
      { type: 10, name: "price", description: "New target (£)", required: true, min_value: 1 },
    ],
  },
  {
    name: "stop",
    description: "Pause price alerts (checks keep running)",
    options: [
      {
        type: 3,
        name: "for",
        description: "How long (default: until /start)",
        choices: [
          { name: "1 day", value: "1d" },
          { name: "3 days", value: "3d" },
          { name: "1 week", value: "1w" },
          { name: "2 weeks", value: "2w" },
          { name: "Until I /start", value: "forever" },
        ],
      },
    ],
  },
  { name: "start", description: "Turn price alerts back on" },
  { name: "prices", description: "Today's best price for everything you track" },
  { name: "status", description: "Whether alerts are on and when prices were last checked" },
  { name: "check", description: "Check every price now (takes a minute or two)" },
];

// Commands that change data run as a GitHub Action, so the Python code does the work and the
// result is saved to the repo. /prices and /status only read, so the Worker answers them.
export const RUN_ON_GITHUB = new Set(["add", "remove", "target", "stop", "start", "check"]);
