# 0008: Angel One replaces Zerodha for orders; Upstox stays for data

Date: 2026-12-31. The account holder has an Angel One account, not a Zerodha one.
This replaces the Zerodha parts of 0003 and 0005.

## Orders, much later

Angel One is the planned broker. No order code exists, and none is written before the Phase 5 gate.

- [Orders need a registered static IP, and market and IOC orders are barred](https://www.angelone.in/news/market-updates/what-s-changing-in-angel-one-s-smartapi-access-from-april-1-2026).
- [Placing, changing and cancelling share 9 a second, and everyone is signed out at midnight](https://smartapi.angelbroking.com/smartapi/forum/topic/5254/important-updates-to-smartapi-in-compliance-with-sebi-guidelines/36).
- [Brokerage is also charged on options that expire, are exercised or are assigned](https://www.angelone.in/exchange-transaction-charges).
  The simulation now charges it.

## Live prices: why not Angel One yet

Its stream lists both NSE and BSE options with five levels of depth, so coverage looks sufficient. Two things stop it:

1. **Permission is unconfirmed.** The SmartAPI terms could not be read; the developer site refused access. The
   [general terms](https://www.angelone.in/terms-and-conditions) bar entering website and app content into a database and
   leave API use to those unread terms. The [forum](https://smartapi.angelone.in/smartapi/forum/topic/1120/how-to-test-the-logic-before-using-it-on-live-market-is-there-something-like-a-paper-trading-option-or-something)
   shows no permission for simulation on live data. No ban was found either.
2. **Sign-in.** The [API login](https://github.com/angel-one/smartapi-python) sends the client code, PIN and one-time code through
   our program, and the session it returns can place orders. The master prompt says not to script the login. The browser sign-in is
   [reported not to work with new API keys](https://smartapi.angelone.in/smartapi/forum/topic/5516/redirect-issue).

Upstox [allows private paper trading and storage](https://upstox.com/developer/api-documentation/api-usage-policy/), and its
[data token](https://upstox.com/developer/api-documentation/analytics-token/) is read-only.

**What would change this:** SmartAPI terms or a written reply that allow private simulation and storage, plus a browser sign-in
that works with new keys. The browser sign-in is needed before live orders too.
