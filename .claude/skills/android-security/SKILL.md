---
name: android-security
description: Touching keys, biometrics, network config, backups, logs or crash reports in the app, or the threat model.
---

# android-security

Hard rules in section 2 of the master prompt override everything here.

## Rules

- The app holds a session with our server and nothing else. No broker key, secret or token.
- Approval keys are hardware-backed, need a biometric for each use and never leave the phone.
- A signature covers exact legs, limits, expiry time and a one-time number.
- Cleartext stays blocked. Pin the certificate with a backup pin.
- App data stays out of backups. Approval and position screens block screenshots.
- Update `docs/threat-model.md` in the same change.

## Commands

Run from the repository root.

```
cd android && ./gradlew lintShadowDebug
unzip -p android/app/build/outputs/apk/shadow/release/*.apk | strings | grep -iE 'api_secret|access_token|upstox|angel|smartapi'
```

## Pass check

The APK, logs, backups and crash reports contain no broker secret.
