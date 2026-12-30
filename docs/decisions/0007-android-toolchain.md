# 0007: Android versions held back or left out

Date: 2026-12-31

- **Kotlin 2.4.21, not 2.5.0.** Hilt 2.61 cannot read Kotlin 2.5 metadata yet.
- **No detekt.** Its stable release predates this Kotlin version and its replacement is still alpha. ktlint and Android Lint
  run with warnings as errors instead.
- **compileSdk 37.2, targetSdk 37.** Current Compose needs at least 37.1 to compile.
