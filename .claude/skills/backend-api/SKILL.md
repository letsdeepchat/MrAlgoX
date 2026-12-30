---
name: backend-api
description: Adding or changing server endpoints, the stream, the database or app authentication.
---

# backend-api

Hard rules in section 2 of the master prompt override everything here.

## Rules

- OpenAPI and Protobuf in `contracts/` are the source. The Kotlin client is generated.
- Check the approval signature before the risk gate runs.
- The API never returns broker secrets and never re-serves live data to anyone but the account holder.
- Read the provider's documentation before coding. If it disagrees with the prompt, follow it and say so.
- Data clients allow named GET paths only.

## Commands

Run from the repository root.

```
cd server && uv run mypy
cd server && uv run pytest tests/test_io.py
```

## Pass check

Contract tests pass against the real Android client.
