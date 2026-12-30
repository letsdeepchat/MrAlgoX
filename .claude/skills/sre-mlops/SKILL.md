---
name: sre-mlops
description: Changing deployment, monitoring, backups, the server or the model registry.
---

# sre-mlops

Hard rules in section 2 of the master prompt override everything here.

## Rules

- No deployment from 09:00 to 16:15 IST on trading days, except for a fault that puts money at risk.
- SSH keys only, one open port, secrets encrypted at rest.
- Keep the previous image. Rolling back is one command.
- Register a primary and a secondary static IP; Angel One allows one change a week.
- A backup counts only after a restore has been rehearsed.
- Drift moves a strategy to shadow on its own. Nothing moves it back without review.

## Commands

Run from the repository root.

```
docker compose -f infra/compose.yaml build
docker compose -f infra/compose.yaml up -d
```

## Pass check

A restore has been rehearsed and rollback is one command.
