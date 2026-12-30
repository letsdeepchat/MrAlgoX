"""The shadow engine: one tick in, journal events out. Replay and live quotes run this same code.

All state is rebuilt from the journal, so a restart continues exactly where the last run stopped.
Orders are simulated: a decision made on one tick can fill no earlier than the next one, at the recorded
bid or ask plus slippage, for no more than the quantity shown in the book.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Any

from mralgox.costs import Costs, option_exercise, option_fill
from mralgox.journal import Entry, Journal
from mralgox.market import IST, Calendar, Chain, Contract, Level, Side
from mralgox.risk import Account, RiskGate, RiskPass
from mralgox.rules import RuleBook
from mralgox.strategy import IronCondor
from mralgox.structures import Leg, Phase, Proposal, Structure, intrinsic

NO_EXIT_QUOTE_ALERT = timedelta(seconds=30)


def _proposal_to_json(p: Proposal) -> dict[str, Any]:
    return {name: json_ready(value) for name, value in asdict(p).items()}


def json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: json_ready(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [json_ready(v) for v in value]
    return value.isoformat() if isinstance(value, date | datetime) else value


def _proposal_from_json(row: dict[str, Any]) -> Proposal:
    legs = tuple(
        Leg(
            Contract(**{**leg["contract"], "expiry": date.fromisoformat(leg["contract"]["expiry"])}),
            leg["side"],
            leg["quantity"],
            leg["limit"],
        )
        for leg in row["legs"]
    )
    return Proposal(
        **{
            **row,
            "legs": legs,
            "expiry": date.fromisoformat(row["expiry"]),
            "created_at": datetime.fromisoformat(row["created_at"]),
        }
    )


class Book:
    """Structures and daily figures, built only by applying journal entries."""

    def __init__(self) -> None:
        self.structures: dict[str, Structure] = {}
        self.day: date | None = None
        self.day_start_equity = 0
        self.entered_today: set[str] = set()
        self.attempts: dict[str, tuple[int, datetime]] = {}
        self.last_verdict: dict[str, list[str]] = {}
        self.halted = False

    def apply(self, entry: Entry) -> None:
        data = entry.data
        if entry.kind == "day":
            self.day = date.fromisoformat(data["day"])
            self.day_start_equity = data["equity"]
            self.entered_today = set()
            self.attempts = {}
            self.last_verdict = {}
            self.halted = False
        elif entry.kind == "halt":
            self.halted = True
        elif entry.kind == "decision":
            self.last_verdict[data["underlying"]] = data["reasons"]
        elif entry.kind == "opened":
            proposal = _proposal_from_json(data["proposal"])
            structure = Structure(proposal, data["max_loss"], phase_since=entry.at)
            self.structures[proposal.id] = structure
            count, _ = self.attempts.get(proposal.underlying, (0, entry.at))
            self.attempts[proposal.underlying] = (count + 1, entry.at)
        elif entry.kind == "fill":
            self._fill(self.structures[data["id"]], data)
        elif entry.kind == "phase":
            s = self.structures[data["id"]]
            s.phase, s.phase_since = Phase(data["to"]), entry.at
            s.exit_reason = s.exit_reason or data.get("exit_reason", "")
            if s.phase is Phase.OPEN:
                s.credit_received = s.cash
                self.entered_today.add(s.proposal.underlying)
            if s.done:
                s.closed_at = entry.at
        elif entry.kind == "chase":
            s = self.structures[data["id"]]
            s.limits, s.max_loss, s.chased, s.phase_since = data["limits"], data["max_loss"], True, entry.at
        elif entry.kind == "settled":
            s = self.structures[data["id"]]
            for leg in data["legs"]:
                s.closed[leg["leg"]] = s.opened[leg["leg"]]
                s.cash += leg["cash"]
                s.costs += leg["costs"]

    @staticmethod
    def _fill(s: Structure, data: dict[str, Any]) -> None:
        quantity, price = data["quantity"], data["price"]
        (s.opened if data["action"] == "open" else s.closed)[data["leg"]] += quantity
        s.cash += quantity * price * (1 if data["side"] == "SELL" else -1)
        s.costs += sum(data["costs"].values())
        s.slippage += data["slippage"]

    @property
    def open(self) -> list[Structure]:
        return [s for s in self.structures.values() if not s.done]

    @property
    def at_risk(self) -> list[Structure]:
        return [s for s in self.structures.values() if s.at_risk]

    @property
    def equity(self) -> int:
        return sum(s.net for s in self.structures.values())

    @property
    def realised(self) -> int:
        return sum(s.net for s in self.structures.values() if s.done)


class Engine:
    def __init__(
        self,
        rules: RuleBook,
        journal: Journal,
        strategy: IronCondor,
        capital: int | None,
        paused: Callable[[], bool] = lambda: False,
    ) -> None:
        self.rules = rules
        self.calendar = Calendar(rules)
        self.gate = RiskGate(rules, self.calendar)
        self.strategy = strategy
        self.capital = capital
        self.book = Book()
        self._journal = journal
        self._paused = paused
        self._settlement: dict[tuple[str, date], tuple[int, int]] = {}
        self._last_exit_quote: dict[str, datetime] = {}
        for entry in journal.entries:
            self.book.apply(entry)

    def _emit(self, at: datetime, kind: str, **data: Any) -> None:
        self.book.apply(self._journal.append(at, kind, data))

    def tick(self, now: datetime, chains: dict[str, Chain]) -> None:
        now = now.astimezone(IST)
        if self.calendar.is_trading_day(now.date()):
            usable = {name: c for name, c in chains.items() if not self.gate.feed_problems(c, now)}
            self._observe_settlement(now, usable)
            self._mark(usable)
            if self.book.day != now.date():
                self._emit(now, "day", day=now.date().isoformat(), equity=self.book.equity)
            self._check_daily_loss(now)
            for structure in self.book.open:
                self._manage(structure, now, usable)
            self._mark(usable)
            for name in chains:
                self._consider(name, now, chains)

    # Entries

    @property
    def pnl_today(self) -> int:
        return self.book.equity - self.book.day_start_equity

    def _check_daily_loss(self, now: datetime) -> None:
        """Once the limit is hit, entries stay blocked for the session even if prices recover."""
        if self.capital is None or self.book.halted:
            return
        _, per_day = self.gate.limits(self.capital, now.date())
        if self.pnl_today <= -per_day:
            self._emit(now, "halt", pnl_today=self.pnl_today, limit=per_day)

    def blockers(self) -> tuple[str, ...]:
        found = []
        if self.book.halted:
            found.append("daily_loss_halt")
        if self._paused():
            found.append("paused")
        if any(s.phase is Phase.UNRESOLVED for s in self.book.open):
            found.append("unresolved_settlement")
        if any(s.unprotected_shorts for s in self.book.open):
            found.append("unprotected_short_held")
        return tuple(found)

    def _consider(self, name: str, now: datetime, chains: dict[str, Chain]) -> None:
        chain = chains[name]
        if name in self.book.entered_today or any(s.proposal.underlying == name for s in self.book.at_risk):
            return
        count, tried_at = self.book.attempts.get(name, (0, now))
        p = self.strategy.parameters
        if count >= p.max_attempts_per_day or (count and now - tried_at < timedelta(minutes=p.retry_minutes)):
            return
        if not self.calendar.is_open(now, chain.expiry):
            return
        if self.capital is None:
            self._decide(now, name, ["risk_capital_not_set"])
            return
        per_trade, _ = self.gate.limits(self.capital, now.date())
        proposal = self.strategy.propose(chain, now, per_trade)
        if isinstance(proposal, str):
            self._decide(now, name, [proposal])
            return
        account = Account(
            self.capital, self.pnl_today, self.book.realised, self.book.at_risk, self.blockers()
        )
        verdict = self.gate.check_entry(proposal, chains, account, now)
        self._decide(
            now, name, list(verdict.reasons), verdict.max_loss, verdict.scenario_loss, verdict.margin
        )
        if verdict.risk_pass is not None:
            self._open(verdict.risk_pass, now)

    def _decide(self, now: datetime, name: str, reasons: list[str], *numbers: int | None) -> None:
        """Journal a decision when it differs from the last one, so a quiet hour is one line."""
        if reasons and self.book.last_verdict.get(name) == reasons:
            return
        max_loss, scenario, margin = (*numbers, None, None, None)[:3]
        self._emit(
            now,
            "decision",
            underlying=name,
            allowed=not reasons,
            reasons=reasons,
            max_loss=max_loss,
            scenario_loss=scenario,
            margin=margin,
        )

    def _open(self, risk_pass: RiskPass, now: datetime) -> None:
        """The only way in. It takes a RiskPass, which only the risk gate can make."""
        if not isinstance(risk_pass, RiskPass):
            raise PermissionError("an entry needs a pass from the risk gate")
        self._emit(now, "opened", proposal=_proposal_to_json(risk_pass.proposal), max_loss=risk_pass.max_loss)

    # Positions

    def _mark(self, chains: dict[str, Chain]) -> None:
        """Value open legs at the side they would exit on. Without a fresh quote the last value stands."""
        for s in self.book.open:
            chain = chains.get(s.proposal.underlying)
            if chain is None:
                continue
            value = 0
            for i, leg in enumerate(s.proposal.legs):
                if not s.held(i):
                    continue
                quote = chain.quotes.get(leg.contract.key)
                if quote is None or (leg.side == "SELL" and not quote.asks):
                    break
                side = quote.bids if leg.side == "BUY" else quote.asks
                value += leg.sign * s.held(i) * (side[0].price if side else 0)
            else:
                s.last_value = value

    def _phase(self, s: Structure, now: datetime, to: Phase, exit_reason: str = "") -> None:
        self._emit(now, "phase", id=s.proposal.id, to=to.value, exit_reason=exit_reason)

    def _manage(self, s: Structure, now: datetime, chains: dict[str, Chain]) -> None:
        if s.phase is Phase.UNRESOLVED:
            return
        if now >= self.calendar.closes(s.proposal.expiry, s.proposal.expiry):
            self._settle(s, now)
            return
        if not self.calendar.is_open(now, s.proposal.expiry):
            return
        chain = chains.get(s.proposal.underlying)
        if chain is None or chain.expiry != s.proposal.expiry:
            self._warn_no_quote(s, now)
            return
        opening = s.phase in (Phase.OPENING_LONGS, Phase.OPENING_SHORTS)
        if opening and (self.book.halted or self._paused()):
            self._phase(s, now, Phase.CLOSED if s.flat else Phase.CLOSING_SHORTS, "entry_cancelled")
        elif s.phase is Phase.OPENING_LONGS:
            self._work_entry(s, now, chain, "BUY", Phase.OPENING_SHORTS)
        elif s.phase is Phase.OPENING_SHORTS:
            self._work_entry(s, now, chain, "SELL", Phase.OPEN)
        elif s.phase is Phase.OPEN:
            self._watch(s, now, chain)
        elif s.phase is Phase.CLOSING_SHORTS:
            self._work_exit(s, now, chain, "SELL", Phase.CLOSING_LONGS)
        elif s.phase is Phase.CLOSING_LONGS:
            self._work_exit(s, now, chain, "BUY", Phase.CLOSED)

    def _warn_no_quote(self, s: Structure, now: datetime) -> None:
        since = self._last_exit_quote.setdefault(s.proposal.id, now)
        if now - since > NO_EXIT_QUOTE_ALERT:
            self._emit(now, "alert", id=s.proposal.id, text="no fresh quotes for an open position")
            self._last_exit_quote[s.proposal.id] = now + timedelta(minutes=5)

    def _take(
        self,
        s: Structure,
        now: datetime,
        chain: Chain,
        index: int,
        action: str,
        side: Side,
        quantity: int,
        limit: int | None,
    ) -> int:
        """Fill what the book shows, no worse than the limit. Returns the quantity filled."""
        leg = s.proposal.legs[index]
        quote = chain.quotes.get(leg.contract.key)
        if quote is None:
            return 0
        levels: tuple[Level, ...] = quote.asks if side == "BUY" else quote.bids
        slip = self.strategy.parameters.slippage_ticks * leg.contract.tick
        already = (s.opened if action == "open" else s.closed)[index] > 0
        filled = 0
        for level in levels:
            price = level.price + slip if side == "BUY" else max(leg.contract.tick, level.price - slip)
            if limit is not None and (price > limit if side == "BUY" else price < limit):
                break
            take = min(quantity - filled, level.quantity)
            if take <= 0:
                break
            costs = option_fill(
                self.rules, now.date(), leg.contract.exchange, side, take * price, first_fill=not already
            )
            half = quote.mid2 if quote.two_sided else 2 * level.price
            slippage = take * abs(2 * price - half) // 2
            self._emit(
                now,
                "fill",
                id=s.proposal.id,
                leg=index,
                symbol=leg.contract.symbol,
                action=action,
                side=side,
                quantity=take,
                price=price,
                costs=asdict(costs),
                slippage=slippage,
            )
            already = True
            filled += take
        return filled

    def _work_entry(self, s: Structure, now: datetime, chain: Chain, side: Side, then: Phase) -> None:
        legs = [(i, leg) for i, leg in enumerate(s.proposal.legs) if leg.side == side]
        for i, leg in legs:
            missing = leg.quantity - s.opened[i]
            if missing:
                self._take(s, now, chain, i, "open", side, missing, s.limits[i])
        if all(s.opened[i] == leg.quantity for i, leg in legs):
            self._phase(s, now, then)
            return
        timeout = timedelta(seconds=self.strategy.parameters.leg_timeout_seconds)
        if s.phase_since is not None and now - s.phase_since >= timeout:
            self._missed_leg(s, now, chain, side)

    def _missed_leg(self, s: Structure, now: datetime, chain: Chain, side: Side) -> None:
        """Compare chasing the missing legs with unwinding the filled ones and take the cheaper."""
        if side == "SELL" and not s.chased:
            plan = self._chase_plan(s, now, chain)
            if plan is not None:
                self._emit(now, "chase", id=s.proposal.id, limits=plan[0], max_loss=plan[1])
                return
        self._phase(s, now, Phase.CLOSED if s.flat else Phase.CLOSING_SHORTS, "entry_not_filled")

    def _chase_plan(self, s: Structure, now: datetime, chain: Chain) -> tuple[list[int], int] | None:
        slip = self.strategy.parameters.slippage_ticks
        limits, chase = list(s.limits), 0
        for i, leg in enumerate(s.proposal.legs):
            missing = leg.quantity - s.opened[i]
            if not missing:
                continue
            quote = chain.quotes.get(leg.contract.key)
            if quote is None or not quote.bids:
                return None
            limits[i] = quote.bids[0].price - slip * leg.contract.tick
            if limits[i] <= 0:
                return None
            chase += missing * max(0, s.limits[i] - limits[i])
        legs = tuple(
            Leg(leg.contract, leg.side, leg.quantity, limits[i]) for i, leg in enumerate(s.proposal.legs)
        )
        worse = Proposal(
            s.proposal.id, s.proposal.strategy, s.proposal.underlying, s.proposal.expiry,
            s.proposal.lots, legs, s.proposal.created_at,
        )  # fmt: skip
        max_loss = worse.max_loss(self.rules, now.date())
        if self.capital is None or max_loss > self.gate.limits(self.capital, now.date())[0]:
            return None
        unwind = -(s.cash + s.last_value)
        return (limits, max_loss) if chase < unwind else None

    def _watch(self, s: Structure, now: datetime, chain: Chain) -> None:
        self._last_exit_quote[s.proposal.id] = now
        p = self.strategy.parameters
        reason = ""
        if now.date() == s.proposal.expiry and now >= self.calendar.settlement_window(now.date())[0]:
            reason = "before_settlement_window"
        else:
            quotes = [chain.quotes.get(leg.contract.key) for leg in s.proposal.legs]
            if any(q is None or not q.asks for q in quotes):
                return
            gross = s.cash + s.last_value
            if gross >= p.take_profit * s.credit_received:
                reason = "take_profit"
            elif gross <= -p.stop_loss * s.credit_received:
                reason = "stop_loss"
        if reason:
            self._phase(s, now, Phase.CLOSING_SHORTS, reason)

    def _work_exit(self, s: Structure, now: datetime, chain: Chain, side: Side, then: Phase) -> None:
        """Close at whatever the book offers. Shorts go first, so nothing is left unprotected."""
        back: Side = "SELL" if side == "BUY" else "BUY"
        legs = [i for i, leg in enumerate(s.proposal.legs) if leg.side == side]
        filled = 0
        for i in legs:
            if s.held(i):
                filled += self._take(s, now, chain, i, "close", back, s.held(i), None)
        if all(s.held(i) == 0 for i in legs):
            self._phase(s, now, then)
        elif filled or side == "BUY":
            self._last_exit_quote[s.proposal.id] = now  # a long nobody bids for can only expire
        else:
            self._warn_no_quote(s, now)

    # Settlement

    def _observe_settlement(self, now: datetime, chains: dict[str, Chain]) -> None:
        for name, chain in chains.items():
            if chain.expiry != now.date():
                continue
            start, end = self.calendar.settlement_window(now.date())
            if start <= now < end:
                total, count = self._settlement.get((name, now.date()), (0, 0))
                self._settlement[(name, now.date())] = (total + chain.spot, count + 1)

    def _settle(self, s: Structure, now: datetime) -> None:
        """Average the index over the settlement window. This approximates the exchange's own figure."""
        total, count = self._settlement.get((s.proposal.underlying, s.proposal.expiry), (0, 0))
        if s.flat:
            self._phase(s, now, Phase.CLOSED, "entry_not_filled")
        elif count == 0:
            self._phase(s, now, Phase.UNRESOLVED, "expired_without_settlement_data")
        else:
            self.settle_at(s.proposal.id, total // count, now)

    def settle_at(self, structure_id: str, level: int, now: datetime) -> None:
        s = self.book.structures[structure_id]
        legs = []
        for i, leg in enumerate(s.proposal.legs):
            quantity = s.held(i)
            if not quantity:
                continue
            value = quantity * intrinsic(leg.contract, level)
            costs = option_exercise(self.rules, s.proposal.expiry, value) if leg.side == "BUY" else Costs()
            legs.append({"leg": i, "cash": leg.sign * value, "costs": costs.total})
        self._emit(now, "settled", id=structure_id, level=level, legs=legs)
        self._phase(s, now, Phase.CLOSED, "expired")


__all__ = ["Book", "Engine", "json_ready"]
