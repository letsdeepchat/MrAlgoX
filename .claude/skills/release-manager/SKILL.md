---
name: release-manager
description: Signing, versioning, registering or shipping a build.
---

# release-manager

Hard rules in section 2 of the master prompt override everything here.

## Rules

- The signing key and its passwords stay outside the repository.
- Shadow and live have different packages, names, icons and colours.
- Register the app and key for developer verification before Phase 2.
- If anyone but the account holder will use the app, stop and re-plan against section 3.
- Keep the last build ready to reinstall.

## Commands

Run from the repository root.

```
cd android && ./gradlew :app:assembleShadowRelease
```

## Pass check

A signed build installs on a clean certified device.
