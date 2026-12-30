# MrAlgoX

Start with `docs/status.md`. The master prompt's hard rules override convenience.

- Never place a live order, enter credentials or turn on live trading.
- No regulatory, tax, lot, margin or time value as a literal: use `rules/`.
- Money is integer paise. Floats stay inside `server/mralgox/pricing.py` and the scenario grid.
- Name the skills in play (`.claude/skills/`) before each task and plan in five lines or fewer.
- Test first for money, pricing, orders and risk. Record design choices in `docs/decisions/`.
- Never report a result without its period, sample size, costs and interval.
- Update `docs/status.md` with every change.
