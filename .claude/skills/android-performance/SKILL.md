---
name: android-performance
description: Startup, jank, memory or download size is measured or changed.
---

# android-performance

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Measure on the named mid-range phone in a release build. Emulator numbers do not count.
- Budgets: cold start under 1.5 s at P90, event to pixel under 500 ms at P95, under 250 MB after 30 minutes, download under 15 MB.
- Change a budget only with a measurement and a decision record.
- Ship Baseline Profiles for startup and the option chain.

## Commands

Run from the repository root.

```
cd android && ./gradlew :app:assembleShadowRelease
```

## Pass check

Every budget is measured, recorded in `docs/status.md` and enforced in CI.
