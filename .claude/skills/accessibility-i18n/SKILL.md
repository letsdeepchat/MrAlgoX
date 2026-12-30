---
name: accessibility-i18n
description: Changing visible text, number formats, colours or touch targets.
---

# accessibility-i18n

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Pair profit and loss colours with a sign and an arrow.
- Format money only with `Paise.format`, which groups as ₹12,34,567.
- All text is in string resources, ready for Hindi.
- Layouts work at 200% font size. Touch targets are at least 48 dp.
- Read prices to TalkBack as words with their age.

## Commands

Run from the repository root.

```
cd android && ./gradlew :core:model:test lintShadowDebug
```

## Pass check

The core flow completes with TalkBack at 200% font size.
