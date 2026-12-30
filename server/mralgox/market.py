"""Contracts, quotes and the trading calendar."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from mralgox.rules import RuleBook

IST = ZoneInfo("Asia/Kolkata")
Right = Literal["CE", "PE"]
Side = Literal["BUY", "SELL"]
Exchange = Literal["NSE", "BSE"]


@dataclass(frozen=True, slots=True)
class Contract:
    """One option series. Strike and tick are in paise."""

    key: str
    symbol: str
    underlying: str
    exchange: Exchange
    expiry: date
    strike: int
    right: Right
    lot_size: int
    tick: int


@dataclass(frozen=True, slots=True)
class Level:
    price: int
    quantity: int


@dataclass(frozen=True, slots=True)
class Quote:
    """Book for one contract. Empty levels are dropped, best price first."""

    bids: tuple[Level, ...]
    asks: tuple[Level, ...]
    at: datetime
    last_trade_at: datetime | None = None
    open_interest: int = 0

    @property
    def two_sided(self) -> bool:
        return bool(self.bids and self.asks) and 0 < self.bids[0].price < self.asks[0].price

    @property
    def mid2(self) -> int:
        """Bid plus ask: twice the mid, so it stays an integer."""
        return self.bids[0].price + self.asks[0].price


@dataclass(frozen=True, slots=True)
class Chain:
    """Everything known about one underlying's nearest expiry at one moment."""

    underlying: str
    expiry: date
    spot: int
    received_at: datetime
    contracts: tuple[Contract, ...]
    quotes: dict[str, Quote]

    def contract(self, strike: int, right: Right) -> Contract | None:
        return next((c for c in self.contracts if c.strike == strike and c.right == right), None)

    def quote(self, strike: int, right: Right) -> Quote | None:
        found = self.contract(strike, right)
        return self.quotes.get(found.key) if found else None

    @property
    def strikes(self) -> list[int]:
        return sorted({c.strike for c in self.contracts})

    @property
    def newest_trade(self) -> datetime | None:
        """Last trade anywhere in the chain. A frozen feed shows up here even if it keeps answering."""
        return max((q.last_trade_at for q in self.quotes.values() if q.last_trade_at), default=None)


class Calendar:
    def __init__(self, rules: RuleBook) -> None:
        self._rules = rules

    def is_trading_day(self, day: date) -> bool:
        if day.weekday() >= 5:
            return False
        return day.isoformat() not in self._rules.values("trading_holidays", str(day.year), day)

    def _at(self, day: date, rule_id: str, key: str) -> datetime:
        return datetime.combine(day, self._rules.clock(rule_id, key, day), IST)

    def opens(self, day: date) -> datetime:
        return self._at(day, "session_open", "index_options")

    def closes(self, day: date, expiry: date) -> datetime:
        """When trading in a contract with this expiry stops on this day."""
        key = "index_options_expiring" if day == expiry else "index_options"
        return self._at(day, "session_close", key)

    def is_open(self, now: datetime, expiry: date) -> bool:
        day = now.astimezone(IST).date()
        return self.is_trading_day(day) and self.opens(day) <= now < self.closes(day, expiry)

    def settlement_window(self, day: date) -> tuple[datetime, datetime]:
        start, end = self._rules.values("settlement_window", "index_options", day)
        return (
            datetime.combine(day, time.fromisoformat(start), IST),
            datetime.combine(day, time.fromisoformat(end), IST),
        )

    def _minutes(self, day: date, expiry: date) -> float:
        return (self.closes(day, expiry) - self.opens(day)).total_seconds() / 60

    def trading_minutes_left(self, now: datetime, expiry: date) -> float:
        """Session minutes from now until the contract stops trading."""
        now = now.astimezone(IST)
        total = 0.0
        day = now.date()
        while day <= expiry:
            if self.is_trading_day(day):
                start, end = self.opens(day), self.closes(day, expiry)
                total += max(0.0, (end - max(start, now)).total_seconds() / 60)
            day += timedelta(days=1)
        return total

    def years_left(self, now: datetime, expiry: date) -> float:
        """Time to expiry in years of trading minutes. A year is 252 full sessions."""
        full_session = self._minutes(now.astimezone(IST).date(), date.max)
        return self.trading_minutes_left(now, expiry) / (TRADING_DAYS_PER_YEAR * full_session)


TRADING_DAYS_PER_YEAR = 252  # annualisation convention, not a market rule


def nearest_expiry(contracts: Iterable[Contract], today: date) -> date | None:
    """Expiry comes from the instrument list, never from the weekday."""
    return min((c.expiry for c in contracts if c.expiry >= today), default=None)
