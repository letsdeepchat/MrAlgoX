---
name: derivatives-pricing
description: Changing the forward, volatility, Greeks or surface code.
---

# derivatives-pricing

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Price on the forward implied by put-call parity. Never on spot.
- Black-76 with time in trading minutes. Floats stay inside `pricing.py`.
- Solve volatility from the mid only when the quote is two-sided and tight. Otherwise the quote is unusable.
- Between 15:00 and 15:30 on expiry day the payoff is an average, so a point-to-point price is wrong.
- Test surfaces for butterfly and calendar arbitrage and keep raw quotes beside the fit.

## Commands

Run from the repository root.

```
cd server && uv run pytest tests/test_pricing_calendar.py
```

## Pass check

No-arbitrage tests pass and Greeks match finite differences.
