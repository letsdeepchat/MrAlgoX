---
name: validation-audit
description: Any backtest, shadow or live result is about to be reported or relied on.
---

# validation-audit

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Rebuild the number from raw data with separate code. Do not import the code under review.
- Walk-forward, purged and embargoed by the label horizon. The six-month holdout opens once per strategy.
- Fill at recorded bid and ask plus slippage. Repeat at 1.5 and 2 times cost.
- Shuffled labels must show no edge. Cutting the data at time t must not change a feature at t.
- Report deflated Sharpe, probability of overfitting, block-bootstrap intervals, and results by regime, year and expiry day.
- It can reject any model. Nobody overrides it.

## Commands

Run from the repository root.

```
cd server && uv run mralgox replay data/shadow/tape /tmp/audit
cd server && uv run mralgox report
```

## Pass check

The numbers are reproduced independently, or the result is rejected.
