"""H001: a weekly iron condor outside the straddle-implied range. Unvalidated.

It proposes trades and nothing more. Its parameters live in the hypothesis registry.
"""

from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from mralgox.market import IST, Calendar, Chain, Right, Side
from mralgox.pricing import implied_forward
from mralgox.rules import RuleBook
from mralgox.structures import Leg, Proposal

REGISTRY = Path(__file__).resolve().parents[2] / "research" / "registry"


class Parameters(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    first_entry: time
    max_sessions_to_expiry: int
    short_distance: Decimal
    max_width: dict[str, int]
    min_net_credit_share: Decimal
    limit_room: Decimal
    min_limit_ticks: int
    slippage_ticks: int
    leg_timeout_seconds: int
    max_attempts_per_day: int
    retry_minutes: int
    take_profit: Decimal
    stop_loss: Decimal


def load_parameters(path: Path = REGISTRY / "H001-expiry-iron-condor.yaml") -> Parameters:
    return Parameters.model_validate(yaml.safe_load(path.read_text("utf-8"))["parameters"])


class IronCondor:
    id = "H001"

    def __init__(self, rules: RuleBook, calendar: Calendar, parameters: Parameters) -> None:
        self._rules = rules
        self._calendar = calendar
        self.parameters = parameters

    def propose(self, chain: Chain, now: datetime, max_loss_per_trade: int) -> Proposal | str:
        """A proposal, or the reason there is none."""
        now = now.astimezone(IST)
        p = self.parameters
        if now.time() < p.first_entry:
            return "before_first_entry"
        session = self._calendar.trading_minutes_left(now, chain.expiry)
        full = (
            self._calendar.closes(now.date(), chain.expiry) - self._calendar.opens(now.date())
        ).seconds / 60
        if session > p.max_sessions_to_expiry * full:
            return "too_far_from_expiry"

        forward = implied_forward(chain)
        if forward is None:
            return "no_implied_forward"
        at_money = min(chain.strikes, key=lambda k: abs(k - forward))
        call, put = chain.quote(at_money, "CE"), chain.quote(at_money, "PE")
        if not (call and put and call.two_sided and put.two_sided):
            return "no_straddle"
        reach = float(p.short_distance) * (call.mid2 + put.mid2) / 2

        calls = [k for k in chain.strikes if k >= forward + reach]
        puts = [k for k in chain.strikes if k <= forward - reach]
        if not calls or not puts:
            return "strikes_outside_recorded_chain"
        short_call, short_put = calls[0], puts[-1]

        # Widest wings that fit the loss limit: the same four orders then cost a smaller share of the credit.
        for width in sorted({k - short_call for k in calls if k > short_call}, reverse=True):
            if width > p.max_width[chain.underlying] * 100:
                continue
            proposal = self._build(chain, now, short_put - width, short_put, short_call, short_call + width)
            if proposal is None:
                continue
            max_loss = proposal.max_loss(self._rules, now.date())
            if max_loss > max_loss_per_trade:
                continue
            net_credit = proposal.credit - proposal.round_trip_costs(self._rules, now.date())
            if net_credit < p.min_net_credit_share * max_loss:
                return "credit_too_small_after_costs"
            return proposal
        return "no_width_fits_loss_limit"

    def _build(self, chain: Chain, now: datetime, *strikes: int) -> Proposal | None:
        plan: list[tuple[int, Right, Side]] = [
            (strikes[0], "PE", "BUY"),
            (strikes[3], "CE", "BUY"),
            (strikes[1], "PE", "SELL"),
            (strikes[2], "CE", "SELL"),
        ]
        legs = []
        for strike, right, side in plan:
            contract, quote = chain.contract(strike, right), chain.quote(strike, right)
            if contract is None or quote is None or not quote.two_sided:
                return None
            touch = quote.asks[0].price if side == "BUY" else quote.bids[0].price
            ticks = max(
                self.parameters.min_limit_ticks, int(touch * self.parameters.limit_room / contract.tick)
            )
            limit = touch + ticks * contract.tick * (1 if side == "BUY" else -1)
            if limit <= 0:
                return None
            legs.append(Leg(contract, side, contract.lot_size, limit))
        return Proposal(
            id=f"{self.id}-{chain.underlying}-{now:%Y%m%d-%H%M%S}",
            strategy=self.id,
            underlying=chain.underlying,
            expiry=chain.expiry,
            lots=1,
            legs=tuple(legs),
            created_at=now,
        )
