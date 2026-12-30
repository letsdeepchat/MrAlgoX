from __future__ import annotations

from datetime import date

import pytest
from conftest import EXPIRY, SPOT, Market, at
from hypothesis import given
from hypothesis import strategies as st

from mralgox.market import Calendar, nearest_expiry
from mralgox.pricing import black76, implied_forward, implied_vol, probability_inside

prices = st.floats(20_000, 30_000)
vols = st.floats(0.05, 1.5)
years = st.floats(1e-4, 0.1)


@given(prices, prices, years, vols)
def test_put_call_parity(forward: float, strike: float, t: float, vol: float) -> None:
    gap = black76(forward, strike, t, vol, "CE") - black76(forward, strike, t, vol, "PE")
    assert gap == pytest.approx(forward - strike, abs=1e-6)


@given(prices, st.floats(0.97, 1.03), st.floats(0.002, 0.1), st.floats(0.08, 1.0))
def test_implied_vol_recovers_the_vol(forward: float, moneyness: float, t: float, vol: float) -> None:
    strike = forward * moneyness
    right = "CE" if strike >= forward else "PE"
    price = black76(forward, strike, t, vol, right)
    if price > 0.01:
        assert implied_vol(price, forward, strike, t, right) == pytest.approx(vol, rel=1e-3)


def test_impossible_prices_have_no_vol() -> None:
    assert implied_vol(90, 100, 10, 0.01, "CE") is None  # exactly intrinsic
    assert implied_vol(101, 100, 90, 0.01, "CE") is None  # above the forward
    assert implied_vol(5, 100, 100, 0.0, "CE") is None


def test_probability_is_between_zero_and_one_and_grows_with_the_range() -> None:
    narrow = probability_inside(26_000, 25_900, 26_100, 0.004, 0.13)
    wide = probability_inside(26_000, 25_500, 26_500, 0.004, 0.13)
    assert 0 < narrow < wide < 1


def test_forward_comes_from_the_options(market: Market) -> None:
    assert implied_forward(market.chain(at("10:00:00"))) == pytest.approx(SPOT, abs=500)


def test_expiring_contracts_stop_fifteen_minutes_early(calendar: Calendar) -> None:
    assert calendar.is_open(at("15:29:59", EXPIRY), EXPIRY)
    assert not calendar.is_open(at("15:30:00", EXPIRY), EXPIRY)
    assert calendar.is_open(at("15:44:59", EXPIRY), date(2027, 1, 12))


def test_time_to_expiry_counts_trading_minutes(calendar: Calendar) -> None:
    assert calendar.trading_minutes_left(at("15:00:00", EXPIRY), EXPIRY) == 30
    # Friday 22 January 15:45 to the Monday 25 January expiry: one session that ends at 15:30.
    friday = at("15:45:00", date(2027, 1, 22))
    assert calendar.trading_minutes_left(friday, date(2027, 1, 25)) == 375


def test_republic_day_is_a_holiday_and_expiry_comes_from_the_listing(calendar: Calendar, listed) -> None:  # type: ignore[no-untyped-def]
    assert not calendar.is_trading_day(date(2027, 1, 26))
    assert nearest_expiry(listed, date(2027, 1, 4)) == EXPIRY
    assert nearest_expiry(listed, date(2027, 1, 6)) is None
