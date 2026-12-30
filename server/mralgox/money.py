"""Exact money. All amounts are integer paise."""

from __future__ import annotations

from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal


def paise(rupees: Decimal | str | int) -> int:
    """Convert rupees to paise, refusing any amount finer than one paisa."""
    if isinstance(rupees, float):
        raise TypeError("money never comes from a float")
    amount = Decimal(rupees) * 100
    if amount != amount.to_integral_value():
        raise ValueError(f"{rupees} is finer than one paisa")
    return int(amount)


def round_paise(amount: Decimal) -> int:
    return int(amount.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def ceil_paise(amount: Decimal) -> int:
    return int(amount.to_integral_value(rounding=ROUND_CEILING))


def fmt(amount: int, *, signed: bool = False) -> str:
    """Rupees with Indian grouping: 123456700 becomes ₹12,34,567.00."""
    rupees, rest = divmod(abs(amount), 100)
    digits = str(rupees)
    head, tail = digits[:-3], digits[-3:]
    while head:
        tail = f"{head[-2:]},{tail}"
        head = head[:-2]
    sign = "-" if amount < 0 else "+" if signed and amount > 0 else ""
    return f"{sign}₹{tail}.{rest:02d}"
