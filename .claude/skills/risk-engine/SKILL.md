---
name: risk-engine
description: Changing a limit, a gate check, the pause switch or sizing.
---

# risk-engine

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Only `risk.py` creates a `RiskPass`, and entries need one. No force flag, debug route or override.
- Fail closed: unknown, missing or stale input rejects the entry.
- Exits that reduce risk stay available when entries are blocked.
- Limits are dated entries in `rules/risk.yaml`. Only the account holder changes them, in writing.
- Size from maximum loss, never from confidence.
- Report every failed check, not only the first.

## Commands

Run from the repository root.

```
cd server && uv run pytest tests/test_risk.py tests/test_io.py
```

## Pass check

A test proves no order path skips the gate.
