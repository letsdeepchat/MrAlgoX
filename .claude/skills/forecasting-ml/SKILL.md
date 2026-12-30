---
name: forecasting-ml
description: Building or changing a volatility, range or mispricing model.
---

# forecasting-ml

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Add the hypothesis to `research/registry/` before the first run, with features, target, costs and pass mark.
- Name the baseline first: HAR-RV and implied variance for volatility, option-implied probability for ranges.
- One horizon per model. Seconds-scale depth features never feed an hours-ahead forecast.
- HMM states use filtered probabilities only, refit on past data.
- Count every variant tried, including failures.
- No short-horizon direction models.

## Commands

Run from the repository root.

```
cd server && uv run pytest
```

## Pass check

Beats its named baseline out of sample, after costs, with calibrated intervals.
