# 0004: The shadow run stores state in a hash-chained file, not PostgreSQL

Date: 2026-12-31

One process, one account and simulated orders do not need a database server. Every event goes into an append-only
file where each entry carries the hash of the one before it. State is rebuilt from that file at start, so the audit log
and the state cannot disagree.

PostgreSQL arrives with the API and phone approvals, when a second writer exists. The events map to one table.
