# 0003: Live data comes from Upstox, orders later go through Zerodha

Date: 2026-12-31. The Zerodha part is replaced by [0008](0008-angel-one-for-orders.md).

| | Upstox | Zerodha Kite Connect |
| --- | --- | --- |
| Paper trading on live data | [Allowed for private use](https://upstox.com/developer/api-documentation/api-usage-policy/) | [Barred for "virtual/mock trading apps"](https://kite.trade/terms/) |
| Storing data | Allowed for private use, no retention limit | Barred without permission, section 4(b) |
| Sign-in | [Read-only token, one year](https://upstox.com/developer/api-documentation/analytics-token/) | Every trading day |
| Static IP for data | Not needed | Not needed |
| Cost of data | Free | ₹500 a month |

The Upstox token cannot place orders, which suits a run that must never place one.
The master prompt names Zerodha first and DhanHQ later. Zerodha stays first for orders.

Risk: quotes from one broker and orders at another can differ by moments. Before live trading, the order path must
price from the executing broker's own book.
