from __future__ import annotations

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from mralgox.costs import option_fill, option_settlement
from mralgox.money import fmt, paise
from mralgox.rules import EventCalendar, Rule, RuleBook, RuleError


def test_formats_the_indian_way() -> None:
    assert fmt(123_456_700) == "₹12,34,567.00"
    assert fmt(99_905) == "₹999.05"
    assert fmt(-5) == "-₹0.05"
    assert fmt(100, signed=True) == "+₹1.00"


@given(st.integers(-(10**15), 10**15))
def test_formatting_loses_nothing(amount: int) -> None:
    assert paise(fmt(amount).replace("₹", "").replace(",", "")) == amount


def test_money_refuses_floats_and_fractions_of_a_paisa() -> None:
    with pytest.raises(TypeError):
        paise(0.1)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        paise("1.005")


def test_every_rule_has_a_source_and_a_date(rules: RuleBook) -> None:
    assert rules.rules
    for rule in rules.rules:
        assert rule.source
        assert rule.checked <= date(2100, 1, 1)


def test_lot_size_follows_the_contract_not_the_index(rules: RuleBook) -> None:
    assert rules.integer("lot_size", "SENSEX", date(2026, 12, 31)) == 20
    assert rules.integer("lot_size", "SENSEX", date(2027, 1, 7)) == 25
    assert rules.integer("lot_size", "NIFTY", date(2027, 1, 5)) == 65


def test_bse_charge_changes_on_the_first_of_january(rules: RuleBook) -> None:
    premium = paise("10000")
    before = option_fill(rules, date(2026, 12, 31), "BSE", "BUY", premium)
    after = option_fill(rules, date(2027, 1, 1), "BSE", "BUY", premium)
    assert (before.exchange, after.exchange) == (325, 355)


def test_an_uncovered_date_fails_instead_of_guessing(rules: RuleBook) -> None:
    with pytest.raises(RuleError):
        rules.get("stt_sell_premium", "index_options", date(2025, 1, 1))
    with pytest.raises(RuleError):
        rules.get("trading_holidays", "2028", date(2028, 1, 3))


def _rule(start: str, end: str | None) -> Rule:
    return Rule.model_validate(
        {"id": "x", "key": "y", "value": "1", "basis": "trade_date", "from": start, "to": end,
         "status": "owner", "source": "test", "checked": "2026-12-31"}
    )  # fmt: skip


def test_overlapping_entries_are_refused() -> None:
    events = EventCalendar(covers_from=date(2026, 1, 1), covers_to=date(2026, 1, 2), events=())
    with pytest.raises(ValueError, match="overlap"):
        RuleBook([_rule("2026-01-01", None), _rule("2026-06-01", None)], events)
    RuleBook([_rule("2026-01-01", "2026-05-31"), _rule("2026-06-01", None)], events)


def test_costs_match_a_hand_worked_sale(rules: RuleBook) -> None:
    """Sell 65 at ₹100 on NSE: premium ₹6,500."""
    c = option_fill(rules, date(2027, 1, 4), "NSE", "SELL", paise("6500"))
    assert c.brokerage == 2_000
    assert c.stt == 975  # 0.15%
    assert c.exchange == 231  # 0.03553% is ₹2.309
    assert c.sebi == 1  # ₹10 a crore is ₹0.0065
    assert c.stamp == 0
    assert c.gst == 402  # 18% of 2000 + 230.945 + 0.65
    assert c.total == 3_609


def test_buyers_pay_stamp_duty_and_not_the_sale_tax(rules: RuleBook) -> None:
    c = option_fill(rules, date(2027, 1, 4), "NSE", "BUY", paise("6500"))
    assert (c.stt, c.stamp) == (0, 20)  # 0.003% is ₹0.195


def test_a_second_fill_of_one_order_pays_no_second_brokerage(rules: RuleBook) -> None:
    c = option_fill(rules, date(2027, 1, 4), "NSE", "BUY", paise("6500"), first_fill=False)
    assert c.brokerage == 0


def test_a_bought_option_exercised_pays_tax_and_brokerage(rules: RuleBook) -> None:
    c = option_settlement(rules, date(2027, 1, 5), "BUY", paise("10000"))
    assert (c.stt, c.brokerage, c.gst, c.total) == (1_500, 2_000, 360, 3_860)


def test_worthless_and_assigned_options_still_pay_brokerage(rules: RuleBook) -> None:
    assert option_settlement(rules, date(2027, 1, 5), "BUY", 0).total == 2_360
    assert option_settlement(rules, date(2027, 1, 5), "SELL", paise("10000")).total == 2_360
