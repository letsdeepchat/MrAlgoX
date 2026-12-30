"""The risk gate. An entry reaches the order manager only as a RiskPass, and only this module makes one."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from mralgox.market import IST, Calendar, Chain, Right
from mralgox.money import ceil_paise
from mralgox.pricing import black76, implied_forward, implied_vol
from mralgox.rules import RuleBook
from mralgox.structures import Proposal, Structure

_KEY = object()
MAX_CLOCK_LEAD = timedelta(seconds=1)
FROZEN_FEED_AFTER = timedelta(seconds=30)


class RiskPass:
    """Proof that a proposal passed every check. It cannot be built outside this module."""

    __slots__ = ("max_loss", "proposal")

    def __init__(self, key: object, proposal: Proposal, max_loss: int) -> None:
        if key is not _KEY:
            raise PermissionError("only the risk gate can approve an order")
        self.proposal = proposal
        self.max_loss = max_loss


@dataclass(frozen=True, slots=True)
class Account:
    """What the gate needs to know, in paise. Capital is None until the account holder sets it."""

    capital: int | None
    pnl_today: int
    realised: int
    open_structures: Sequence[Structure]
    blockers: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Verdict:
    reasons: tuple[str, ...]
    risk_pass: RiskPass | None = None
    max_loss: int | None = None
    scenario_loss: int | None = None
    margin: int | None = None


def _worst_scenario(
    positions: Sequence[tuple[Proposal, Sequence[int], int]],
    chains: dict[str, Chain],
    calendar: Calendar,
    now: datetime,
    spot_shift: Decimal,
    iv_shift: Decimal,
) -> int:
    """Worst loss in paise over a 3 by 3 grid of spot and volatility moves, all underlyings together.

    A position that cannot be priced counts as its full maximum loss.
    """
    fixed = 0
    priced: list[tuple[float, float, int, float, Right, int]] = []
    for proposal, held, fallback in positions:
        chain = chains.get(proposal.underlying)
        forward = implied_forward(chain) if chain else None
        years = calendar.years_left(now, proposal.expiry)
        legs: list[tuple[float, float, int, float, Right, int]] = []
        for leg, quantity in zip(proposal.legs, held, strict=True):
            if quantity == 0:
                continue
            quote = chain.quotes.get(leg.contract.key) if chain else None
            if forward is None or quote is None or not quote.two_sided:
                break
            price = quote.mid2 / 2
            vol = implied_vol(price, forward, leg.contract.strike, years, leg.contract.right)
            if vol is None:
                break
            legs.append((forward, years, leg.contract.strike, vol, leg.contract.right, leg.sign * quantity))
        else:
            priced += legs
            continue
        fixed += fallback

    worst = 0.0
    for spot_move in (-float(spot_shift), 0.0, float(spot_shift)):
        for vol_move in (-float(iv_shift), 0.0, float(iv_shift)):
            change = 0.0
            for level, years, strike, vol, right, quantity in priced:
                before = black76(level, strike, years, vol, right)
                after = black76(level * (1 + spot_move), strike, years, vol * (1 + vol_move), right)
                change += quantity * (after - before)
            worst = min(worst, change)
    return fixed + ceil_paise(Decimal(-worst))


class RiskGate:
    def __init__(self, rules: RuleBook, calendar: Calendar) -> None:
        self._rules = rules
        self._calendar = calendar

    def limits(self, capital: int, on: date) -> tuple[int, int]:
        """Maximum loss per trade and per day, in paise."""
        per_trade = int(capital * self._rules.decimal("max_loss_per_trade", "risk_capital", on))
        per_day = int(capital * self._rules.decimal("daily_loss_limit", "risk_capital", on))
        return per_trade, per_day

    def estimated_margin(self, proposal: Proposal, max_loss: int, spot: int, on: date) -> int:
        """Conservative stand-in for the broker's basket margin, which a live entry must use instead."""
        rate = self._rules.decimal("exposure_margin", "index_options_short", on)
        if on == proposal.expiry:
            rate += self._rules.decimal("expiry_day_extra_margin", "index_options_short", on)
        short = sum(leg.quantity for leg in proposal.legs if leg.side == "SELL")
        return max_loss + ceil_paise(rate * spot * short)

    def feed_problems(self, chain: Chain, now: datetime) -> list[str]:
        max_age = timedelta(seconds=self._rules.integer("max_quote_age_seconds", "account", now.date()))
        problems = []
        if now - chain.received_at > max_age:
            problems.append("stale_data")
        if chain.received_at - now > MAX_CLOCK_LEAD:
            problems.append("clock_drift")
        newest = chain.newest_trade
        if newest is None or now - newest > FROZEN_FEED_AFTER:
            problems.append("frozen_feed")
        return problems

    def check_entry(
        self, proposal: Proposal, chains: dict[str, Chain], account: Account, now: datetime
    ) -> Verdict:
        """Run every check and report all failures, not only the first."""
        now = now.astimezone(IST)
        today = now.date()
        rules = self._rules
        reasons = list(account.blockers)

        if proposal.unprotected:
            return Verdict((*reasons, "unprotected_short"))
        if account.capital is None or account.capital <= 0:
            return Verdict((*reasons, "risk_capital_not_set"))
        chain = chains.get(proposal.underlying)
        if chain is None:
            return Verdict((*reasons, "no_market_data"))

        reasons += self.feed_problems(chain, now)
        if not self._calendar.is_open(now, proposal.expiry):
            reasons.append("market_closed")
        if today == proposal.expiry and now.time() > rules.clock("last_expiry_day_entry", "account", today):
            reasons.append("too_late_on_expiry_day")

        window = timedelta(minutes=rules.integer("event_window_minutes", "account", today))
        if not rules.events.covers(today):
            reasons.append("event_calendar_missing")
        reasons += [f"event:{e.name}" for e in rules.events.events if abs(now - e.at) <= window]

        for leg in proposal.legs:
            lot = rules.integer("lot_size", proposal.underlying, leg.contract.expiry)
            if leg.contract.lot_size != lot or leg.quantity != lot * proposal.lots or leg.quantity <= 0:
                reasons.append(f"lot_size_mismatch:{leg.contract.symbol}")
            quote = chain.quotes.get(leg.contract.key)
            if quote is None or not quote.two_sided:
                reasons.append(f"no_two_sided_quote:{leg.contract.symbol}")
                continue
            max_age = timedelta(seconds=rules.integer("max_quote_age_seconds", "account", today))
            if now - quote.at > max_age:
                reasons.append(f"stale_quote:{leg.contract.symbol}")
            width = quote.asks[0].price - quote.bids[0].price
            if 2 * width > rules.decimal("max_leg_spread", "of_mid", today) * quote.mid2:
                reasons.append(f"wide_spread:{leg.contract.symbol}")

        if proposal.lots > rules.integer("max_lots_per_structure", "account", today):
            reasons.append("too_many_lots")
        if len(account.open_structures) >= rules.integer("max_open_structures", "account", today):
            reasons.append("too_many_structures")

        per_trade, per_day = self.limits(account.capital, today)
        max_loss = proposal.max_loss(rules, today)
        if max_loss > per_trade:
            reasons.append("max_loss_per_trade")
        if account.pnl_today <= -per_day:
            reasons.append("daily_loss_limit")

        positions = [
            (s.proposal, [s.held(i) for i in range(len(s.proposal.legs))], s.max_loss)
            for s in account.open_structures
        ]
        positions.append((proposal, [leg.quantity for leg in proposal.legs], max_loss))
        scenario = _worst_scenario(
            positions,
            chains,
            self._calendar,
            now,
            rules.decimal("scenario_spot_shift", "account", today),
            rules.decimal("scenario_iv_shift", "account", today),
        )
        if scenario > per_day + min(0, account.pnl_today):
            reasons.append("scenario_loss")

        margin = self.estimated_margin(proposal, max_loss, chain.spot, today)
        for held in account.open_structures:
            other = chains.get(held.proposal.underlying)
            spot = other.spot if other else max(leg.contract.strike for leg in held.proposal.legs)
            margin += self.estimated_margin(held.proposal, held.max_loss, spot, today)
        equity = account.capital + min(0, account.realised)
        if margin > rules.decimal("max_margin_share", "available", today) * equity:
            reasons.append("margin")

        passed = None if reasons else RiskPass(_KEY, proposal, max_loss)
        return Verdict(tuple(reasons), passed, max_loss, scenario, margin)
