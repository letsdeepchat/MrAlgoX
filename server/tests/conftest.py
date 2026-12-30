from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from mralgox import synthetic
from mralgox.engine import Engine
from mralgox.journal import Journal
from mralgox.market import IST, Calendar, Chain, Contract
from mralgox.rules import RuleBook
from mralgox.strategy import IronCondor, load_parameters

EXPIRY = date(2027, 1, 5)
SPOT = 2_600_000
CAPITAL = 100_000_000  # ₹10 lakh


def at(clock: str, day: date = date(2027, 1, 4)) -> datetime:
    return datetime.combine(day, datetime.strptime(clock, "%H:%M:%S").time(), IST)  # noqa: DTZ007


@pytest.fixture(scope="session")
def rules() -> RuleBook:
    return RuleBook.load()


@pytest.fixture(scope="session")
def calendar(rules: RuleBook) -> Calendar:
    return Calendar(rules)


@pytest.fixture(scope="session")
def listed() -> tuple[Contract, ...]:
    return synthetic.contracts("NIFTY", "NSE", EXPIRY, SPOT, 5_000, 65)


class Market:
    """A synthetic NIFTY market the tests can move and break."""

    def __init__(self, calendar: Calendar, listed: tuple[Contract, ...]) -> None:
        self.calendar, self.listed = calendar, listed

    def chain(self, now: datetime, spot: int = SPOT, vol: float = 0.13, depth: int = 2000) -> Chain:
        return synthetic.chain(self.listed, spot, now, self.calendar, vol, depth)

    def chains(
        self, now: datetime, spot: int = SPOT, vol: float = 0.13, depth: int = 2000
    ) -> dict[str, Chain]:
        return {"NIFTY": self.chain(now, spot, vol, depth)}


@pytest.fixture
def market(calendar: Calendar, listed: tuple[Contract, ...]) -> Market:
    return Market(calendar, listed)


class Rig:
    def __init__(self, rules: RuleBook, market: Market, path: Path) -> None:
        self.rules, self.market, self.path = rules, market, path
        self.capital: int | None = CAPITAL
        self.paused = False
        self.start()

    def start(self) -> None:
        self.journal = Journal(self.path)
        strategy = IronCondor(self.rules, self.market.calendar, load_parameters())
        self.engine = Engine(self.rules, self.journal, strategy, self.capital, lambda: self.paused)

    def restart(self) -> None:
        self.journal.close()
        self.start()

    def run(self, start: datetime, seconds: int, step: int = 2, **market: float) -> datetime:
        now = start
        while now <= start + timedelta(seconds=seconds):
            self.engine.tick(now, self.market.chains(now, **market))  # type: ignore[arg-type]
            for s in self.engine.book.open:
                assert s.unprotected_shorts == 0
            now += timedelta(seconds=step)
        return now

    @property
    def only(self):  # type: ignore[no-untyped-def]
        (structure,) = self.engine.book.structures.values()
        return structure

    def kinds(self) -> list[str]:
        return [e.kind for e in self.journal.entries]


@pytest.fixture
def rig(rules: RuleBook, market: Market, tmp_path: Path) -> Rig:
    return Rig(rules, market, tmp_path / "journal.jsonl")
