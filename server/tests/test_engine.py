from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from conftest import CAPITAL, EXPIRY, SPOT, Rig, at

from mralgox import synthetic
from mralgox.engine import Engine
from mralgox.journal import Journal
from mralgox.market import Calendar, Chain, Level
from mralgox.rules import RuleBook
from mralgox.strategy import IronCondor, load_parameters
from mralgox.structures import Phase

START = at("10:00:00")


def open_position(rig: Rig):  # type: ignore[no-untyped-def]
    now = rig.run(START, 10)
    assert rig.only.phase is Phase.OPEN
    return now


def test_nothing_fills_on_the_tick_that_decides(rig: Rig) -> None:
    rig.run(START, 0)
    assert rig.kinds() == ["day", "decision", "opened"]
    assert rig.only.opened == [0, 0, 0, 0]


def test_longs_fill_before_shorts(rig: Rig) -> None:
    open_position(rig)
    sides = [e.data["side"] for e in rig.journal.entries if e.kind == "fill"]
    assert sides == ["BUY", "BUY", "SELL", "SELL"]


def test_buys_pay_the_ask_and_sells_get_the_bid_plus_slippage(rig: Rig) -> None:
    rig.run(START, 10)
    ticks = {e.at: rig.market.chain(e.at) for e in rig.journal.entries if e.kind == "fill"}
    for e in rig.journal.entries:
        if e.kind != "fill":
            continue
        leg = rig.only.proposal.legs[e.data["leg"]]
        quote = ticks[e.at].quotes[leg.contract.key]
        if e.data["side"] == "BUY":
            assert e.data["price"] == quote.asks[0].price + 5
        else:
            assert e.data["price"] == quote.bids[0].price - 5


def test_cash_and_costs_add_up_from_the_fills(rig: Rig) -> None:
    open_position(rig)
    s = rig.only
    fills = [e.data for e in rig.journal.entries if e.kind == "fill"]
    assert s.cash == sum(f["price"] * f["quantity"] * (1 if f["side"] == "SELL" else -1) for f in fills)
    assert s.costs == sum(sum(f["costs"].values()) for f in fills)
    assert s.net == s.cash - s.costs + s.last_value
    assert s.net < 0  # a round trip at an unchanged price loses the spread and the costs


def test_a_thin_book_fills_in_parts_and_pays_brokerage_once(rig: Rig) -> None:
    rig.run(START, 14, depth=30)
    s = rig.only
    assert s.opened == [65, 65, 65, 65]
    first_leg = [e.data for e in rig.journal.entries if e.kind == "fill" and e.data["leg"] == 0]
    assert [f["quantity"] for f in first_leg] == [30, 30, 5]
    assert [f["costs"]["brokerage"] for f in first_leg] == [2000, 0, 0]


def test_time_decay_takes_profit_and_ends_flat(rig: Rig) -> None:
    now = open_position(rig)
    rig.run(now, 10, vol=0.09)
    s = rig.only
    assert (s.phase, s.exit_reason, s.flat) == (Phase.CLOSED, "take_profit", True)
    assert s.net > 0
    closing = [e.data["side"] for e in rig.journal.entries if e.kind == "fill"][4:]
    assert closing == ["BUY", "BUY", "SELL", "SELL"]  # shorts come off first


def test_a_crash_stops_out_within_the_maximum_loss(rig: Rig) -> None:
    now = open_position(rig)
    rig.run(now, 10, spot=SPOT - 60_000)
    s = rig.only
    assert s.exit_reason == "stop_loss"
    assert not s.at_risk
    assert -s.max_loss <= s.net < 0


def test_one_filled_entry_per_index_per_day(rig: Rig) -> None:
    now = open_position(rig)
    now = rig.run(now, 10, vol=0.09)
    rig.run(now + timedelta(hours=1), 30)
    assert rig.kinds().count("opened") == 1


def test_expiry_day_closes_before_the_settlement_window(rig: Rig) -> None:
    open_position(rig)
    rig.run(at("15:00:00", EXPIRY), 20, step=5)
    assert not rig.only.at_risk
    rig.run(at("15:29:00", EXPIRY), 90, step=30)
    assert rig.only.done and rig.only.flat


def test_worthless_wings_are_kept_to_expiry_without_blocking_the_index(rig: Rig) -> None:
    now = open_position(rig)
    rig.run(now, 10, vol=0.04)  # so quiet that nobody bids for the wings
    first = rig.only
    assert (first.phase, first.at_risk, first.flat) == (Phase.CLOSING_LONGS, False, False)
    rig.run(at("09:45:00", EXPIRY), 10)
    assert len(rig.engine.book.structures) == 2
    rig.run(at("15:29:00", EXPIRY), 90, step=30)
    assert first.done and first.flat


def without_bids(chain: Chain, keys: set[str]) -> Chain:
    return replace(
        chain, quotes={k: replace(q, bids=()) if k in keys else q for k, q in chain.quotes.items()}
    )


def test_a_short_that_never_fills_is_unwound(rig: Rig) -> None:
    rig.run(START, 2)
    shorts = {leg.contract.key for leg in rig.only.proposal.legs if leg.side == "SELL"}
    now = START + timedelta(seconds=4)
    for _ in range(20):
        rig.engine.tick(now, {"NIFTY": without_bids(rig.market.chain(now), shorts)})
        assert rig.only.unprotected_shorts == 0
        now += timedelta(seconds=2)
    assert (rig.only.phase, rig.only.exit_reason) == (Phase.CLOSED, "entry_not_filled")
    assert rig.only.flat
    assert rig.only.net < 0


def test_a_missed_short_is_chased_when_that_is_cheaper(rig: Rig) -> None:
    rig.run(START, 2)
    shorts = {leg.contract.key: leg for leg in rig.only.proposal.legs if leg.side == "SELL"}

    def nudged(now):  # type: ignore[no-untyped-def]
        chain = rig.market.chain(now)
        quotes = dict(chain.quotes)
        for key, leg in shorts.items():
            # One tick too low once slippage is counted.
            quotes[key] = replace(quotes[key], bids=(Level(leg.limit, 500),))
        return replace(chain, quotes=quotes)

    now = START + timedelta(seconds=4)
    for _ in range(12):
        rig.engine.tick(now, {"NIFTY": nudged(now)})
        now += timedelta(seconds=2)
    assert "chase" in rig.kinds()
    assert rig.only.opened == [65, 65, 65, 65]


def test_restart_mid_position_continues_exactly(rig: Rig) -> None:
    now = open_position(rig)
    before = rig.only
    rig.restart()
    after = rig.only
    assert after is not before
    assert (after.proposal, after.cash, after.costs, after.phase) == (
        before.proposal, before.cash, before.costs, before.phase,
    )  # fmt: skip
    rig.run(now, 10, vol=0.09)
    assert rig.only.done
    assert rig.kinds().count("opened") == 1


@pytest.mark.parametrize("seconds", [0, 2, 4])
def test_restart_mid_entry_leaves_nothing_unprotected(rig: Rig, seconds: int) -> None:
    now = rig.run(START, seconds)
    rig.restart()
    rig.run(now, 10)
    assert rig.only.opened == [65, 65, 65, 65]


def test_lost_feed_neither_enters_nor_exits_and_raises_one_alert(rig: Rig) -> None:
    now = open_position(rig)
    for i in range(30):
        rig.engine.tick(now + timedelta(seconds=2 * i), {})
    assert rig.only.phase is Phase.OPEN
    assert rig.kinds().count("alert") == 1


def test_a_feed_that_answers_with_old_prices_is_not_traded(rig: Rig) -> None:
    old = rig.market.chain(START)
    for i in range(20):
        now = START + timedelta(seconds=60 + 2 * i)
        rig.engine.tick(now, {"NIFTY": replace(old, received_at=now)})
    assert "opened" not in rig.kinds()
    assert "frozen_feed" in rig.engine.book.last_verdict["NIFTY"]


def test_pause_cancels_a_working_entry_and_blocks_new_ones(rig: Rig) -> None:
    now = rig.run(START, 2)
    rig.paused = True
    now = rig.run(now, 10)
    assert (rig.only.exit_reason, rig.only.flat) == ("entry_cancelled", True)
    rig.run(now + timedelta(minutes=20), 10)
    assert rig.kinds().count("opened") == 1
    assert rig.engine.book.last_verdict["NIFTY"] == ["paused"]


def test_pause_still_lets_an_open_position_exit(rig: Rig) -> None:
    now = open_position(rig)
    rig.paused = True
    rig.run(now, 10, vol=0.09)
    assert rig.only.done


def test_daily_loss_halts_for_the_session_only(rig: Rig) -> None:
    now = open_position(rig)
    rig.engine.capital = 20_000_00  # ₹20,000 capital makes the ₹400 daily limit easy to hit
    now = rig.run(now, 10, spot=SPOT - 60_000)
    assert rig.kinds().count("halt") == 1
    assert "daily_loss_halt" in rig.engine.blockers()
    rig.run(at("09:15:00", EXPIRY), 2)
    assert "daily_loss_halt" not in rig.engine.blockers()


def test_unset_capital_never_trades(rig: Rig) -> None:
    rig.capital = None
    rig.restart()
    rig.run(START, 20)
    assert "opened" not in rig.kinds()
    assert rig.engine.book.last_verdict["NIFTY"] == ["risk_capital_not_set"]


def test_expiry_missed_while_stopped_blocks_until_settled(rig: Rig) -> None:
    open_position(rig)
    rig.restart()
    morning = at("09:15:00", date(2027, 1, 6))
    rig.engine.tick(morning, {})
    assert rig.only.phase is Phase.UNRESOLVED
    assert "unresolved_settlement" in rig.engine.blockers()
    before = rig.only.costs
    rig.engine.settle_at(rig.only.proposal.id, SPOT, morning)
    s = rig.only
    assert s.costs - before == 4 * 2_360  # brokerage and GST on each expired leg
    assert s.done and s.flat and s.net == s.credit_received - s.costs  # all four legs expire worthless


def test_an_unexitable_position_settles_on_the_window_average(rig: Rig) -> None:
    open_position(rig)
    keys = {leg.contract.key for leg in rig.only.proposal.legs}
    now = at("15:00:00", EXPIRY)
    level = SPOT + 100_000
    while now <= at("15:30:30", EXPIRY):
        chain = rig.market.chain(now, level)
        empty = {k: replace(q, bids=(), asks=()) if k in keys else q for k, q in chain.quotes.items()}
        rig.engine.tick(now, {"NIFTY": replace(chain, quotes=empty)})
        now += timedelta(seconds=30)
    s = rig.only
    assert (s.phase, s.exit_reason) == (Phase.CLOSED, "before_settlement_window")
    settled = next(e.data for e in rig.journal.entries if e.kind == "settled")
    assert settled["level"] == level
    assert -s.max_loss <= s.net < 0


def _run_session(rules: RuleBook, calendar: Calendar, path: Path, seed: int) -> str:
    journal = Journal(path)
    engine = Engine(rules, journal, IronCondor(rules, calendar, load_parameters()), CAPITAL)
    listed = synthetic.contracts("NIFTY", "NSE", EXPIRY, SPOT, 5_000, 65, count=20)
    for now, chains in synthetic.session(calendar, EXPIRY, listed, SPOT, seed, step_seconds=60):
        engine.tick(now, chains)
        for s in engine.book.open:
            assert s.unprotected_shorts == 0
    for s in engine.book.structures.values():
        assert s.net >= -s.max_loss
        assert s.flat
    journal.close()
    return path.read_text("utf-8")


@pytest.mark.parametrize("seed", range(6))
def test_replay_is_identical_and_no_random_session_breaks_the_limits(
    rules: RuleBook, calendar: Calendar, tmp_path: Path, seed: int
) -> None:
    first = _run_session(rules, calendar, tmp_path / "a.jsonl", seed)
    assert first == _run_session(rules, calendar, tmp_path / "b.jsonl", seed)
