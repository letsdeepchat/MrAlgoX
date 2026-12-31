# Status

Last updated 2026-12-31.

**Goal now:** run the algorithm on live prices in simulation and see what it earns after costs.

## Works, with tests

- Dated rules for lots, session times, holidays to the end of 2027, costs, margins and limits.
- Pricing on the implied forward, H001 proposals, the risk gate and simulated multi-leg fills.
- Angel One's charges, including brokerage on legs held to expiry.
- Restart from the journal, identical replay, recording, results page.
- Android app builds in shadow and live flavours. It shows only "not connected".

## Not tested yet

- **Upstox with a real token.** The client follows the documentation and is tested against invented answers. The SENSEX key
  `BSE_INDEX|SENSEX` is not confirmed by the pages read. `mralgox check` tests both indices.
- The Docker image on a real server. CI builds it and runs the demo inside it.
- The app on a real phone.

## Waiting on the account holder

1. Risk capital and an Upstox Analytics Token in `server/.env`.
2. The letter to Angel One about simulation, storage, sign-in and automatic exits. A yes could let its feed replace Upstox.
3. Approval of the plan and `rules/` to close Phase 0.
4. Consider making the repository private.

## Next

1. First live session: compare recorded quotes with the exchange screen, then fix what the real feed shows.
2. Ten recorded sessions with under 0.1% missing, and a data-quality report.
3. Phone pairing, then the Today screen fed from the shadow run.
4. Validation pipeline for H001 with walk-forward tests, once there is enough recorded data.

## Known limits

- Shadow margin is an estimate, not the broker's figure.
- The settlement average uses the index level, not constituent volumes.
- Costs are Angel One's. Its per-minute and per-hour order limits come from a third party, and no daily or modification limit was found.
- `rules/events.yaml` runs to 31 March 2027. After that every entry is blocked until it is extended.
- The BSE holiday list has not been compared with NSE's.
- Phase 0 items not done: broker read-only connection, server hosting, developer verification, named test phone.
