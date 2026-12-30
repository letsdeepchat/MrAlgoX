---
name: trading-ux
description: Designing or changing any app screen, state, wording or confirmation step.
---

# trading-ux

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Every screen has loading, empty, stale, offline and error states. Write the words for each before the layout.
- No live order goes out on a single tap. An approval shows exact legs, limits, maximum loss, margin and a countdown.
- Data age is always visible. Prices older than 3 seconds in market hours are greyed, labelled and block approval (decision 0005).
- Say 'no edge today' plainly when there is none. Never fill the space with a weaker signal.
- The kill switch has two steps: stop entries now, then a separate choice to close positions.
- Label simulated, unvalidated and synthetic results where the number is shown, not in a footnote.

## Commands

Run from the repository root.

```
cd android && ./gradlew :app:assembleShadowDebug
```

## Pass check

All five states exist on each changed screen, and a test shows no path from one tap to an order.
