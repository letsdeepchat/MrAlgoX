# Dated rules

Every regulatory, exchange, broker and tax value the code uses lives here. None of them appears as a literal in code.

Each entry carries:

| Field | Meaning |
| --- | --- |
| `id`, `key` | What the rule is and which thing it applies to |
| `value` | Always a string or a list of strings, so money and rates stay exact |
| `basis` | `trade_date` or `expiry_date`: which date selects the entry |
| `from`, `to` | First and last date it applies, inclusive. No `to` means still in force |
| `status` | `verified` against a primary source or the broker, `secondary` from a third party, `owner` set by the account holder, `placeholder` from the master prompt |
| `source` | Link, or who set it |
| `checked` | Date the source was last read |

A lookup with no matching entry raises an error. It never falls back to the nearest value.
`secondary` and `placeholder` entries must be re-checked before live trading.
