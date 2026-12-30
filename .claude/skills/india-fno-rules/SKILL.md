---
name: india-fno-rules
description: A lot size, tax, margin, expiry, session time, holiday or broker limit is needed, or a circular is published.
---

# india-fno-rules

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Every value is a dated entry in `rules/*.yaml` with a source link. Never a literal in code.
- Close the old entry with `to` and add a new one. Never edit history.
- Prefer the regulator, exchange or broker page. Mark anything else `secondary`.
- If a start date is unknown, start on the day it was read. A missing date must fail, not guess.
- Expiry comes from the instrument list, never from the weekday.
- Extend `events.yaml` and the holiday list before they run out.

## Commands

Run from the repository root.

```
cd server && uv run pytest tests/test_money_rules_costs.py
```

## Pass check

Every value has a source, an effective date and a test.
