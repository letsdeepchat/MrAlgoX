---
name: background-alerts
description: Adding push messages, notification channels, background work or the widget.
---

# background-alerts

Hard rules in section 2 of the master prompt override everything here.

## Rules

- Push carries anything urgent; the app never polls in the background for it.
- Lock-screen text shows no position sizes or P&L.
- A critical alert not acknowledged in 60 seconds goes out through a second channel, from the server.
- The widget shows data age and never looks live when it is not.

## Commands

Run from the repository root.

```
cd android && ./gradlew :app:installShadowDebug
adb shell dumpsys deviceidle force-idle
```

## Pass check

A critical alert arrives with the app killed and the phone in Doze.
