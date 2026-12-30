---
name: execution-oms
description: Changing order states, fills, multi-leg handling, stops or reconciliation.
---

# execution-oms

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Longs fill before shorts on entry; shorts close before longs on exit. Unprotected short quantity is zero at every tick.
- A timeout means unknown, not rejected. Look the tag up before sending anything again.
- Limit orders only; the broker bars market and IOC orders from algorithms. Stay inside `rules/broker.yaml`.
- A missed leg is chased or unwound, whichever loses less.
- The broker's record wins a mismatch, and a mismatch blocks entries.
- No live order code before the Phase 5 gate.

## Commands

Run from the repository root.

```
cd server && uv run pytest tests/test_engine.py
```

## Pass check

Every fault test in section 9 of the master prompt ends with no unexplained position.
