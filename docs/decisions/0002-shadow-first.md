# 0002: Build the shadow run before the rest

Date: 2026-12-31

The account holder's near-term goal is to see the algorithm work on live prices and what it would earn.
So one thin path was built from phases 1, 3 and 4 ahead of their order: live quotes, pricing, one strategy, the risk
gate, simulated fills and a results page.

This does not open any gate. In particular:

- H001 has not passed section 7. Results carry that warning on every report.
- There is no order-sending code. A test fails if any appears in the package.
- Phase 1 still needs ten recorded sessions, and Phase 4 still needs 40 shadow sessions.
