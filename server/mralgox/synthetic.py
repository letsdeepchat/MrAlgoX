"""SYNTHETIC quotes for tests and the demo. Never evidence about any strategy.

Prices come from Black-76 around a random walk, so any profit or loss here is an artefact of the generator.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from datetime import date, datetime, timedelta

from mralgox.market import IST, Calendar, Chain, Contract, Exchange, Level, Quote
from mralgox.pricing import black76

LABEL = "SYNTHETIC"


def contracts(
    underlying: str, exchange: Exchange, expiry: date, centre: int, step: int, lot: int, count: int = 60
) -> tuple[Contract, ...]:
    """Strikes in paise around the centre."""
    middle = round(centre / step) * step
    return tuple(
        Contract(
            key=f"{LABEL}|{underlying}|{strike}|{right}",
            symbol=f"{LABEL} {underlying} {strike // 100} {right}",
            underlying=underlying,
            exchange=exchange,
            expiry=expiry,
            strike=strike,
            right=right,
            lot_size=lot,
            tick=5,
        )
        for strike in range(middle - count * step, middle + count * step + 1, step)
        for right in ("CE", "PE")
    )


def chain(
    listed: tuple[Contract, ...],
    spot: int,
    now: datetime,
    calendar: Calendar,
    vol: float = 0.13,
    depth: int = 2000,
) -> Chain:
    """A tidy two-sided book, one or more ticks wide."""
    first = listed[0]
    years = calendar.years_left(now, first.expiry)
    quotes = {}
    for contract in listed:
        fair = black76(spot, contract.strike, years, vol, contract.right)
        half = max(5, 5 * round(fair * 0.004 / 5))
        middle = 5 * round(fair / 5)
        bid, ask = middle - half, middle + half
        quotes[contract.key] = Quote(
            bids=(Level(bid, depth),) if bid > 0 else (),
            asks=(Level(max(ask, 5), depth),),
            at=now,
            last_trade_at=now,
            open_interest=1000,
        )
    return Chain(first.underlying, first.expiry, spot, now, listed, quotes)


def session(
    calendar: Calendar, day: date, listed: tuple[Contract, ...], spot: int, seed: int, step_seconds: int = 5
) -> Iterator[tuple[datetime, dict[str, Chain]]]:
    rng = random.Random(seed)  # noqa: S311 - a repeatable demo, not a secret
    now, end = calendar.opens(day).astimezone(IST), calendar.closes(day, date.max)
    price = float(spot)
    per_step = 0.13 / (252 * 390 * 60 / step_seconds) ** 0.5
    while now <= end:
        price *= 1 + rng.gauss(0, per_step)
        built = chain(listed, 5 * round(price / 5), now, calendar)
        yield now, {built.underlying: built}
        now += timedelta(seconds=step_seconds)
