"""What a fill costs, from the rates in force on the trade date."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from mralgox.market import Exchange, Side
from mralgox.money import round_paise
from mralgox.rules import RuleBook

KEY = "index_options"


@dataclass(frozen=True, slots=True)
class Costs:
    """Charges in paise."""

    brokerage: int = 0
    stt: int = 0
    exchange: int = 0
    sebi: int = 0
    stamp: int = 0
    gst: int = 0

    @property
    def total(self) -> int:
        return self.brokerage + self.stt + self.exchange + self.sebi + self.stamp + self.gst


def option_fill(
    rules: RuleBook, on: date, exchange: Exchange, side: Side, premium: int, *, first_fill: bool = True
) -> Costs:
    """Charges on one fill of `premium` paise. Brokerage is per order, so only its first fill pays it."""
    if premium < 0:
        raise ValueError("premium cannot be negative")
    brokerage = rules.decimal("brokerage_per_order_rupees", KEY, on) * (100 if first_fill else 0)
    exchange_fee = premium * rules.decimal("exchange_charge_premium", exchange, on)
    sebi = premium * rules.decimal("sebi_fee", KEY, on)
    return Costs(
        brokerage=round_paise(brokerage),
        stt=round_paise(premium * rules.decimal("stt_sell_premium", KEY, on)) if side == "SELL" else 0,
        exchange=round_paise(exchange_fee),
        sebi=round_paise(sebi),
        stamp=round_paise(premium * rules.decimal("stamp_duty_buy", KEY, on)) if side == "BUY" else 0,
        gst=round_paise((brokerage + exchange_fee + sebi) * rules.decimal("gst", KEY, on)),
    )


def option_settlement(rules: RuleBook, on: date, side: Side, intrinsic: int) -> Costs:
    """Charges on one leg held to expiry. Only a bought option that is exercised is taxed."""
    brokerage = rules.decimal("settlement_brokerage_rupees", KEY, on) * 100
    return Costs(
        brokerage=round_paise(brokerage),
        stt=round_paise(intrinsic * rules.decimal("stt_exercise_intrinsic", KEY, on)) if side == "BUY" else 0,
        gst=round_paise(brokerage * rules.decimal("gst", KEY, on)),
    )
