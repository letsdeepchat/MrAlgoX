---
name: realtime-charts
description: Working on the live stream, charts or the option-chain grid.
---

# realtime-charts

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Stream only while the screen is visible. No foreground service for prices.
- Conflate to at most 4 updates a second per visible row; drop old ticks, never queue them.
- Draw on Compose Canvas.
- Keep the receive time with every value, so age can be shown and checked.
- After a reconnect, ask for a full snapshot before applying updates.

## Commands

Run from the repository root.

```
cd android && ./gradlew :benchmark:connectedCheck   # exists from Phase 2
```

## Pass check

Under 1% of frames miss their deadline while replaying an expiry-day feed on the named phone.
