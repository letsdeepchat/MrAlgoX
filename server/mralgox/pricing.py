"""Black-76 on an implied forward. Floats are allowed here and nowhere else.

Discounting is ignored: over the week or less these structures live, it moves a premium by about 0.1%.
"""

from __future__ import annotations

import math
from statistics import median

from mralgox.market import Chain, Right


def _cdf(x: float) -> float:
    return 0.5 * math.erfc(-x / math.sqrt(2))


def black76(forward: float, strike: float, years: float, vol: float, right: Right) -> float:
    sign = 1 if right == "CE" else -1
    if years <= 0 or vol <= 0:
        return max(0.0, sign * (forward - strike))
    spread = vol * math.sqrt(years)
    d1 = math.log(forward / strike) / spread + spread / 2
    return sign * (forward * _cdf(sign * d1) - strike * _cdf(sign * (d1 - spread)))


def implied_vol(price: float, forward: float, strike: float, years: float, right: Right) -> float | None:
    """Volatility that gives this price, or None when no volatility can."""
    if years <= 0:
        return None
    floor = black76(forward, strike, years, 0.0, right)
    ceiling = forward if right == "CE" else strike
    if not floor < price < ceiling:
        return None
    low, high = 1e-4, 10.0
    if (
        not black76(forward, strike, years, low, right)
        <= price
        <= black76(forward, strike, years, high, right)
    ):
        return None
    for _ in range(80):
        middle = (low + high) / 2
        if black76(forward, strike, years, middle, right) < price:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def implied_forward(chain: Chain, pairs: int = 3) -> float | None:
    """Forward in paise from put-call parity at the strikes nearest the money. Never spot."""
    found: list[float] = []
    for strike in sorted(chain.strikes, key=lambda k: abs(k - chain.spot)):
        call, put = chain.quote(strike, "CE"), chain.quote(strike, "PE")
        if call and put and call.two_sided and put.two_sided:
            found.append(strike + (call.mid2 - put.mid2) / 2)
        if len(found) == pairs:
            return median(found)
    return None


def probability_inside(forward: float, low: float, high: float, years: float, vol: float) -> float:
    """Market-implied chance of finishing between two levels. This is a price, not a forecast."""
    if years <= 0 or vol <= 0:
        return float(low < forward < high)
    spread = vol * math.sqrt(years)

    def below(level: float) -> float:
        return _cdf((math.log(level / forward) + spread * spread / 2) / spread)

    return below(high) - below(low)
