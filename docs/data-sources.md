# Historical data sources

Checked 2026-12-31. The fill rule needs bid and ask for both indices, including expired contracts.

| Source | Bid and ask | Expired options | Price | Verdict |
| --- | --- | --- | --- | --- |
| Our own recording from Upstox | Five levels, every 2 seconds | From the first day we run | Free | **Chosen** |
| [NSE order and trade data](https://nsearchives.nseindia.com//web/mediaattachment/2026-03/NSE_Pricing_file_-_Domestic_clients_20260309171343.pdf) | Can be rebuilt from orders | Yes, NSE only | ₹12,50,000 a year plus tax | Too expensive for one account |
| NSE trade data, same list | No | Yes, NSE only | ₹1,10,000 a year plus tax | Fails the fill rule |
| [Upstox expired candles](https://upstox.com/developer/api-documentation/get-expired-historical-candle-data/) | No | Yes | Needs Upstox Plus; price not found | Useful for volatility, not for fills |
| [Dhan expired options](https://github.com/dhan-oss/dhanhq-skills/blob/main/skills/dhanhq/references/market-data.md) | No | Up to 5 years, near the money | Not checked | Useful for volatility, not for fills |
| Angel One SmartAPI | Five levels live; none found for history | Not checked | Free | Not used until its terms and sign-in are settled, see [0008](decisions/0008-angel-one-for-orders.md) |
| [Kite Connect](https://support.zerodha.com/category/trading-and-markets/charts-and-orders/charts/articles/historical-data-for-expired-f-o-contract) | No | No | ₹500 a month | Not usable |
| [TrueData](https://truedata.in/market-data-apis) | Not stated for history | Not stated | On request | Worth one email |

BSE's own price list has not been checked.
