"""Recorded market data: one compressed line per chain per poll, never edited afterwards."""

from __future__ import annotations

import gzip
import json
from collections.abc import Iterator
from datetime import date, datetime
from itertools import groupby
from pathlib import Path
from typing import Any

from mralgox.market import Chain, Contract, Level, Quote


def _levels(levels: tuple[Level, ...]) -> list[list[int]]:
    return [[level.price, level.quantity] for level in levels]


def encode(chain: Chain) -> dict[str, Any]:
    return {
        "underlying": chain.underlying,
        "expiry": chain.expiry.isoformat(),
        "spot": chain.spot,
        "received_at": chain.received_at.isoformat(),
        "contracts": [
            [c.key, c.symbol, c.exchange, c.strike, c.right, c.lot_size, c.tick] for c in chain.contracts
        ],
        "quotes": {
            key: [
                _levels(q.bids),
                _levels(q.asks),
                q.at.isoformat(),
                q.last_trade_at.isoformat() if q.last_trade_at else None,
                q.open_interest,
            ]
            for key, q in chain.quotes.items()
        },
    }


def decode(row: dict[str, Any]) -> Chain:
    expiry = date.fromisoformat(row["expiry"])
    return Chain(
        underlying=row["underlying"],
        expiry=expiry,
        spot=row["spot"],
        received_at=datetime.fromisoformat(row["received_at"]),
        contracts=tuple(
            Contract(key, symbol, row["underlying"], exchange, expiry, strike, right, lot, tick)
            for key, symbol, exchange, strike, right, lot, tick in row["contracts"]
        ),
        quotes={
            key: Quote(
                tuple(Level(*level) for level in bids),
                tuple(Level(*level) for level in asks),
                datetime.fromisoformat(at),
                datetime.fromisoformat(traded) if traded else None,
                interest,
            )
            for key, (bids, asks, at, traded, interest) in row["quotes"].items()
        },
    )


class Recorder:
    """Appends to one file per day. Each poll is its own gzip member, so a crash loses at most one poll."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory

    def write(self, now: datetime, chains: dict[str, Chain]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        lines = "".join(
            json.dumps({"tick": now.isoformat(), **encode(chain)}, separators=(",", ":")) + "\n"
            for chain in chains.values()
        )
        with (self._directory / f"{now:%Y-%m-%d}.jsonl.gz").open("ab") as file:
            file.write(gzip.compress(lines.encode(), 6))


def play(path: Path) -> Iterator[tuple[datetime, dict[str, Chain]]]:
    """The recorded polls, in order, exactly as the engine first saw them."""
    with gzip.open(path, "rt", encoding="utf-8") as file:
        rows = (json.loads(line) for line in file)
        for tick, group in groupby(rows, key=lambda row: row["tick"]):
            chains = [decode(row) for row in group]
            yield datetime.fromisoformat(tick), {c.underlying: c for c in chains}
