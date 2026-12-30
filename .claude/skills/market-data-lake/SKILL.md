---
name: market-data-lake
description: Recording, storing, importing or checking market data.
---

# market-data-lake

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Raw data is append-only. Derived tables rebuild from raw and carry a version hash.
- Keep event, receive and usable times. Join features on the usable time only.
- Exclude bad days and list them. Never fill gaps.
- Check for gaps, crossed quotes, zero bids, duplicates and clock skew.
- Do not scrape exchange sites. Check the licence before adding a source (`docs/data-sources.md`).
- Synthetic data has SYNTHETIC in its file name and on screen.

## Commands

Run from the repository root.

```
cd server && uv run mralgox replay data/shadow/tape /tmp/replay
```

## Pass check

Any past decision replays from recorded data only, with identical results.
