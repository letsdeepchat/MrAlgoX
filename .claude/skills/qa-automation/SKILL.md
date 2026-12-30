---
name: qa-automation
description: Adding tests, fixtures or CI steps, or a check fails.
---

# qa-automation

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Write the test first for money, pricing, orders and risk.
- Never skip, weaken or delete a test to get a green build.
- Test generated inputs for anything with arithmetic.
- Every bug gets a test that failed before the fix.
- Fixtures with invented numbers say so.
- Report what passed, what failed and what was not run.

## Commands

Run from the repository root.

```
cd server && uv run ruff check .
cd server && uv run ruff format --check .
cd server && uv run mypy
cd server && uv run pytest
cd android && ./gradlew ktlintCheck lintShadowDebug :core:model:test
```

## Pass check

Every gate that exists runs on every push.
