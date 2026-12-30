# 0006: Record our own history; do not buy any yet

Date: 2026-12-31

[NSE's price list](https://nsearchives.nseindia.com//web/mediaattachment/2026-03/NSE_Pricing_file_-_Domestic_clients_20260309171343.pdf)
puts historical F&O order and trade data at ₹12.5 lakh a year, and trades alone at ₹1.1 lakh. Trades alone carry no bid or
ask, which section 7 requires for fills. Broker history has candles only.

The shadow run therefore records five-level books from its first day, and `replay` reads them back. The recorder's format is
the import format for licensed data if it is bought later. See [data sources](../data-sources.md).
