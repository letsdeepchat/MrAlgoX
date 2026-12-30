---
name: compose-ui
description: Writing Compose layouts, components or design tokens.
---

# compose-ui

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Material 3 and stable libraries only. No XML layouts, no WebView.
- Colours, type and spacing come from `:core:designsystem`. Feature modules define none.
- Shadow is blue and live is amber in both themes, so the builds never look alike.
- Lay out for phone, foldable and tablet widths from the start.
- Composables take immutable state and send events up. They hold no business logic.

## Commands

Run from the repository root.

```
cd android && ./gradlew ktlintCheck lintShadowDebug
```

## Pass check

Screenshot tests pass on phone, foldable and tablet, in light and dark.
