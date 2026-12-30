---
name: event-nlp
description: Changing the event calendar, news classification or entry veto.
---

# event-nlp

Hard rules in section 2 of the master prompt override everything here.

## Rules

- It can block or shrink a trade. It can never create or enlarge one.
- Store when news was first seen, not its publication time.
- Outside the calendar's covered dates every entry is blocked.
- Report missed events against hours blocked, compared with calendar rules alone.

## Commands

Run from the repository root.

```
cd server && uv run pytest tests/test_risk.py
```

## Pass check

A test shows no input makes the gate more permissive.
