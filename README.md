# MrAlgoX

Research and shadow trading for NIFTY and SENSEX index options, inside strict risk limits.

**Nothing here can send a real order.** The shadow run trades in simulation on live quotes, fills at the real
bid and ask plus slippage, charges every cost at Angel One's rates, and reports the net result. The first strategy has not passed
validation, so its results test the system and say nothing yet about future profit.

## See it work now, on invented prices

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which installs Python for you.

```
git clone https://github.com/letsdeepchat/MrAlgoX.git
cd MrAlgoX/server
uv run mralgox demo
```

## Run it on live prices

1. Get an Upstox account, used only for prices, and open its Developer Apps page. An Angel One account cannot supply
   them yet; [this is why](docs/decisions/0008-angel-one-for-orders.md). On the Analytics tab, choose **Generate Token**.
   The token is free, lasts a year and is read-only.
2. In `server`, copy `.env.example` to `.env`. Fill in your risk capital and the token. Never share this file.
3. Check the setup: `uv run mralgox check`
4. Before 09:15 IST on a trading day, start it: `uv run mralgox shadow`
5. Open the page it names, `data/shadow/report.html`. It refreshes itself every 15 seconds.

Leave the computer awake until the market closes at 15:45. If it stops, start it again and it carries on.
Quotes are recorded under `data/shadow/tape` for later research.

| Command | What it does |
| --- | --- |
| `uv run mralgox report` | Prints results so far, after every charge |
| `uv run mralgox pause` | Cancels simulated entries in progress and blocks new ones |
| `uv run mralgox resume` | Allows entries again |
| `uv run mralgox replay <tape> <new folder>` | Runs the same engine over recorded days |
| `uv run mralgox settle <id> <level>` | Enters an expiry settlement value missed while stopped |

## What the first strategy does

[H001](research/registry/H001-expiry-iron-condor.yaml) sells a call spread and a put spread on the nearest weekly
expiry, outside the range that option prices imply. Each index gets at most one filled trade a day, one lot.
It takes profit at half the credit, stops out at 1.5 times the credit, and closes before the expiry settlement window.
It often does nothing, and the page says why.

## Where things are

| Folder | Contents |
| --- | --- |
| `server/` | Engine, risk gate, costs, pricing, data client, tests |
| `rules/` | Dated lot sizes, taxes, session times and limits, each with its source |
| `research/registry/` | Every hypothesis, logged before its first run |
| `android/` | The app, `com.mralgox.trade`. It builds, but shows only a "not connected" screen until pairing exists |
| `docs/` | [Status](docs/status.md), [decisions](docs/decisions/), [threat model](docs/threat-model.md), [data sources](docs/data-sources.md) |
