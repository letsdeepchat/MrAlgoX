# Dependencies

Added only with a reason. Checked for a current release on 2026-12-31.

## Server

| Package | Licence | Why |
| --- | --- | --- |
| httpx | BSD-3-Clause | HTTPS requests to the data provider |
| pydantic, pydantic-settings | MIT | Validates rules and settings at load |
| PyYAML | MIT | Reads the rule files |
| pytest, hypothesis, ruff, mypy, pip-audit | MIT, MPL-2.0, MIT, MIT, Apache-2.0 | Development only |

FastAPI, PostgreSQL, Polars, DuckDB, LightGBM, statsmodels, scikit-learn, MLflow and Numba are in the plan but not installed. Each is
added with the first code that uses it.

## Android

Versions are in `android/gradle/libs.versions.toml`. AndroidX, Compose, Material 3, Hilt, KSP and Kotlin are Apache-2.0. ktlint and its
Gradle plugin are MIT. JUnit 4 is EPL-1.0 and only used in tests.
