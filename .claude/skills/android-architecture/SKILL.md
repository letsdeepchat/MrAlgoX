---
name: android-architecture
description: Adding a module, dependency, view model, navigation route or database table to the app.
---

# android-architecture

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Domain and model modules are pure Kotlin through `mralgox.kotlin.library`; Android imports cannot compile there.
- Feature modules never depend on each other.
- State flows down as immutable UI state and events flow up.
- The server owns the truth. Room is a cache and may be deleted at any time.
- Versions live only in `gradle/libs.versions.toml`. No alpha, beta or release candidates.
- Every screen restores after process death.

## Commands

Run from the repository root.

```
cd android && ./gradlew :core:model:test :app:assembleShadowDebug :app:assembleLiveDebug
```

## Pass check

Both flavours build, module rules hold, and each changed screen has a process-death test.
