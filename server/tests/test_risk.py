from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest
from conftest import CAPITAL, EXPIRY, SPOT, Market, at
from hypothesis import given, settings
from hypothesis import strategies as st

from mralgox.market import Calendar, Chain, Level
from mralgox.risk import Account, RiskGate, RiskPass
from mralgox.rules import RuleBook
from mralgox.strategy import IronCondor, load_parameters
from mralgox.structures import Leg, Proposal, Structure, intrinsic

NOW = at("10:00:00")
RULES = RuleBook.load()


@pytest.fixture
def gate(rules: RuleBook, calendar: Calendar) -> RiskGate:
    return RiskGate(rules, calendar)


@pytest.fixture
def chain(market: Market) -> Chain:
    return market.chain(NOW)


@pytest.fixture
def condor(rules: RuleBook, calendar: Calendar, chain: Chain) -> Proposal:
    proposal = IronCondor(rules, calendar, load_parameters()).propose(chain, NOW, CAPITAL // 100)
    assert isinstance(proposal, Proposal)
    return proposal


ACCOUNT = Account(CAPITAL, 0, 0, ())


def reasons(
    gate: RiskGate, p: Proposal, chain: Chain, account: Account = ACCOUNT, now=NOW
) -> tuple[str, ...]:  # type: ignore[no-untyped-def]
    verdict = gate.check_entry(p, {"NIFTY": chain}, account, now)
    assert (verdict.risk_pass is None) == bool(verdict.reasons)
    return verdict.reasons


def test_a_sound_condor_passes(gate: RiskGate, condor: Proposal, chain: Chain) -> None:
    assert reasons(gate, condor, chain) == ()


def test_a_pass_cannot_be_forged(condor: Proposal) -> None:
    with pytest.raises(PermissionError):
        RiskPass(object(), condor, 0)


def test_unset_capital_blocks(gate: RiskGate, condor: Proposal, chain: Chain) -> None:
    assert reasons(gate, condor, chain, replace(ACCOUNT, capital=None)) == ("risk_capital_not_set",)


def test_naked_shorts_are_rejected(gate: RiskGate, condor: Proposal, chain: Chain) -> None:
    naked = replace(condor, legs=condor.legs[1:])
    assert "unprotected_short" in reasons(gate, naked, chain)
    with pytest.raises(ValueError):
        naked.max_loss(gate._rules, NOW.date())


def test_each_limit_rejects(gate: RiskGate, condor: Proposal, chain: Chain) -> None:
    small = CAPITAL // 10
    assert "max_loss_per_trade" in reasons(gate, condor, chain, replace(ACCOUNT, capital=small))
    assert "margin" in reasons(gate, condor, chain, replace(ACCOUNT, capital=small))
    assert "daily_loss_limit" in reasons(gate, condor, chain, replace(ACCOUNT, pnl_today=-CAPITAL // 50))
    assert "paused" in reasons(gate, condor, chain, replace(ACCOUNT, blockers=("paused",)))
    two = [Structure(condor, 1), Structure(condor, 1)]
    assert "too_many_structures" in reasons(gate, condor, chain, replace(ACCOUNT, open_structures=two))
    double = replace(condor, lots=2, legs=tuple(replace(x, quantity=130) for x in condor.legs))
    assert "too_many_lots" in reasons(gate, double, chain)
    odd = replace(condor, legs=tuple(replace(x, quantity=64) for x in condor.legs))
    assert any(r.startswith("lot_size_mismatch") for r in reasons(gate, odd, chain))


def test_a_loss_today_shrinks_the_scenario_allowance(gate: RiskGate, condor: Proposal, chain: Chain) -> None:
    nearly_spent = replace(ACCOUNT, pnl_today=-CAPITAL // 50 + 100)
    assert "scenario_loss" in reasons(gate, condor, chain, nearly_spent)


def test_bad_data_rejects(gate: RiskGate, condor: Proposal, chain: Chain) -> None:
    assert "stale_data" in reasons(gate, condor, chain, now=NOW + timedelta(seconds=4))
    assert "clock_drift" in reasons(gate, condor, chain, now=NOW - timedelta(seconds=2))
    frozen = replace(
        chain,
        quotes={k: replace(q, last_trade_at=NOW - timedelta(minutes=2)) for k, q in chain.quotes.items()},
    )
    assert "frozen_feed" in reasons(gate, condor, frozen)

    key = condor.legs[0].contract.key
    quote = chain.quotes[key]
    wide = replace(
        chain, quotes={**chain.quotes, key: replace(quote, asks=(Level(quote.bids[0].price * 2, 65),))}
    )
    assert any(r.startswith("wide_spread") for r in reasons(gate, condor, wide))
    crossed = replace(chain, quotes={**chain.quotes, key: replace(quote, asks=(Level(5, 65),))})
    assert any(r.startswith("no_two_sided_quote") for r in reasons(gate, condor, crossed))
    empty = replace(chain, quotes={k: q for k, q in chain.quotes.items() if k != key})
    assert any(r.startswith("no_two_sided_quote") for r in reasons(gate, condor, empty))


def test_time_rules_reject(gate: RiskGate, condor: Proposal, market: Market) -> None:
    late = at("14:30:01", EXPIRY)
    assert "too_late_on_expiry_day" in reasons(gate, condor, market.chain(late), now=late)
    closed = at("15:46:00")
    assert "market_closed" in reasons(gate, condor, market.chain(closed), now=closed)


@given(st.integers(0, 6_000_000))
@settings(max_examples=200)
def test_no_settlement_level_loses_more_than_the_maximum(level: int) -> None:
    """Every index level, from zero to far above the strikes."""
    legs = _fixed_condor()
    proposal = Proposal("t", "t", "NIFTY", EXPIRY, 1, legs, NOW)
    result = proposal.credit + sum(x.sign * x.quantity * intrinsic(x.contract, level) for x in legs)
    assert -result <= proposal.max_loss(RULES, NOW.date())


def _fixed_condor() -> tuple[Leg, ...]:
    from mralgox import synthetic

    by = {
        (c.strike, c.right): c for c in synthetic.contracts("NIFTY", "NSE", EXPIRY, SPOT, 5_000, 65, count=10)
    }
    return (
        Leg(by[(2_570_000, "PE")], "BUY", 65, 800),
        Leg(by[(2_630_000, "CE")], "BUY", 65, 800),
        Leg(by[(2_580_000, "PE")], "SELL", 65, 1500),
        Leg(by[(2_620_000, "CE")], "SELL", 65, 1500),
    )
