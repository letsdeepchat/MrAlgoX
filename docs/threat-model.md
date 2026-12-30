# Threat model

Scope: phone, server, broker, market data and the approval path. "Now" is the shadow run. "Before live" must exist, with its test,
before the Phase 5 gate.

| Threat | Now | Before live | Test |
| --- | --- | --- | --- |
| A bug or prompt sends a real order | No order code exists; the data token is read-only | Server-side switch, off by default, plus biometric approval | `test_no_module_outside_risk_can_make_a_pass`, `test_the_client_cannot_reach_an_order_path` |
| An order skips the risk gate | Entries need a `RiskPass`, which only the gate makes | The same type guards the order manager | `test_a_pass_cannot_be_forged` |
| Broker secrets leak through the phone | The app holds none and allows no backup | Session tokens only, hardware-backed key | Scan of the APK, logs and backups |
| Secrets leak through Git | `.env` is ignored; CI scans every push | Encrypted secrets on the server | CI secret scan |
| The token leaks through logs or errors | It is a secret type and never formatted into errors | Same | `test_bad_answers_become_data_errors`, `test_blank_settings_mean_unset` |
| Stale, frozen or crossed quotes drive a trade | Four separate checks block entries | Same, on the executing broker's book | `test_bad_data_rejects`, `test_a_feed_that_answers_with_old_prices_is_not_traded` |
| The clock is wrong | Quotes from the future block entries | NTP monitoring | `test_bad_data_rejects` |
| A crash loses or repeats a position | State is rebuilt from the journal | Broker reconciliation before the first signal | `test_restart_mid_position_continues_exactly` |
| Someone edits the results | Each entry is chained to the last by hash | Latest hash copied off the server daily | `test_a_damaged_journal_is_refused` |
| The broker session can place orders, even when used only for data | No Angel One session exists | The holder signs in daily; order paths sit behind the live switch | A data client cannot reach an order path |
| A stolen or cloned phone approves a trade | No approvals exist | Signature over exact legs, limits, expiry and a one-time number; device revocation | Replayed, altered and expired approvals all fail |
| Traffic is intercepted | Cleartext is blocked in the app; the server uses HTTPS | Certificate pinning with a backup pin | Connection to a wrong certificate fails |
| A dependency is compromised | Locked versions with hashes; CI audits them | Same | CI audit |

The hash chain shows edits to earlier entries. It cannot show that someone rewrote the whole file, which is why the latest hash
must be copied elsewhere before live trading.
