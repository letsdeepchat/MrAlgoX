"""Defined-risk structures: what is proposed, what it can lose, and what it holds."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum

from mralgox.costs import option_fill
from mralgox.market import Contract, Side
from mralgox.rules import RuleBook


def intrinsic(contract: Contract, level: int) -> int:
    return max(0, level - contract.strike if contract.right == "CE" else contract.strike - level)


@dataclass(frozen=True, slots=True)
class Leg:
    """One side of a structure with the worst price it may trade at."""

    contract: Contract
    side: Side
    quantity: int
    limit: int

    @property
    def sign(self) -> int:
        return 1 if self.side == "BUY" else -1


@dataclass(frozen=True, slots=True)
class Proposal:
    id: str
    strategy: str
    underlying: str
    expiry: date
    lots: int
    legs: tuple[Leg, ...]
    created_at: datetime

    @property
    def unprotected(self) -> bool:
        """True unless every short option has as many longs of the same right and expiry."""
        for right in ("CE", "PE"):
            net = sum(leg.sign * leg.quantity for leg in self.legs if leg.contract.right == right)
            if net < 0:
                return True
        return any(leg.contract.expiry != self.expiry for leg in self.legs)

    @property
    def credit(self) -> int:
        """Net premium received at the limit prices. Negative for a debit."""
        return -sum(leg.sign * leg.quantity * leg.limit for leg in self.legs)

    def _payoff(self, level: int) -> int:
        return self.credit + sum(
            leg.sign * leg.quantity * intrinsic(leg.contract, level) for leg in self.legs
        )

    def round_trip_costs(self, rules: RuleBook, on: date) -> int:
        """Entry at the limits, then exit of every leg after a scenario-sized move past the outer strike.

        Taxes grow with the premium sold, so a large move costs more to exit even when the loss is capped.
        """
        shift = rules.decimal("scenario_spot_shift", "account", on)
        strikes = [leg.contract.strike for leg in self.legs]
        entry = sum(self._leg_cost(rules, on, leg, leg.side, leg.limit) for leg in self.legs)
        exits = []
        for level in (int(min(strikes) * (1 - shift)), int(max(strikes) * (1 + shift))):
            exits.append(
                sum(
                    self._leg_cost(
                        rules,
                        on,
                        leg,
                        "SELL" if leg.side == "BUY" else "BUY",
                        max(leg.limit, intrinsic(leg.contract, level)),
                    )
                    for leg in self.legs
                )
            )
        return entry + max(exits)

    @staticmethod
    def _leg_cost(rules: RuleBook, on: date, leg: Leg, side: Side, price: int) -> int:
        return option_fill(rules, on, leg.contract.exchange, side, leg.quantity * price).total

    def max_loss(self, rules: RuleBook, on: date) -> int:
        """Largest loss at expiry, costs included. Undefined for unprotected structures."""
        if self.unprotected:
            raise ValueError("an unprotected structure has no maximum loss")
        # The payoff is linear between strikes, so its minimum is at a strike or at zero.
        worst = min(self._payoff(level) for level in [0, *(leg.contract.strike for leg in self.legs)])
        return max(0, -worst) + self.round_trip_costs(rules, on)


class Phase(StrEnum):
    OPENING_LONGS = "opening_longs"
    OPENING_SHORTS = "opening_shorts"
    OPEN = "open"
    CLOSING_SHORTS = "closing_shorts"
    CLOSING_LONGS = "closing_longs"
    CLOSED = "closed"
    UNRESOLVED = "unresolved"


@dataclass(slots=True)
class Structure:
    """State of one structure, rebuilt only by applying journal events."""

    proposal: Proposal
    max_loss: int
    phase: Phase = Phase.OPENING_LONGS
    phase_since: datetime | None = None
    limits: list[int] = field(default_factory=list)
    opened: list[int] = field(default_factory=list)
    closed: list[int] = field(default_factory=list)
    cash: int = 0
    costs: int = 0
    credit_received: int = 0
    slippage: int = 0
    chased: bool = False
    exit_reason: str = ""
    last_value: int = 0
    closed_at: datetime | None = None

    def __post_init__(self) -> None:
        count = len(self.proposal.legs)
        self.limits = self.limits or [leg.limit for leg in self.proposal.legs]
        self.opened = self.opened or [0] * count
        self.closed = self.closed or [0] * count

    def held(self, index: int) -> int:
        return self.opened[index] - self.closed[index]

    @property
    def flat(self) -> bool:
        return all(self.held(i) == 0 for i in range(len(self.proposal.legs)))

    @property
    def at_risk(self) -> bool:
        """False once closed, or once only long options wait for a buyer or for expiry."""
        shorts_flat = all(self.held(i) == 0 for i, leg in enumerate(self.proposal.legs) if leg.side == "SELL")
        return not (self.done or (self.phase is Phase.CLOSING_LONGS and shorts_flat))

    @property
    def done(self) -> bool:
        return self.phase is Phase.CLOSED

    @property
    def net(self) -> int:
        """Profit or loss after costs. Final once closed, marked at the exit side before that."""
        return self.cash - self.costs + (0 if self.done else self.last_value)

    @property
    def unprotected_shorts(self) -> int:
        """Short quantity without a long held against it. Must be zero at every moment."""
        gap = 0
        for right in ("CE", "PE"):
            net = sum(
                leg.sign * self.held(i)
                for i, leg in enumerate(self.proposal.legs)
                if leg.contract.right == right
            )
            gap += max(0, -net)
        return gap
