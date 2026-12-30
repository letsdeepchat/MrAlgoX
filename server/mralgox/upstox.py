"""Read-only market data from Upstox.

Upstox allows personal storage and paper trading on this data. Angel One's terms are unconfirmed (decision 8).
The Analytics Token cannot place orders, and this client can only send GET requests to four data paths.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import httpx

from mralgox.market import IST, Chain, Contract, Exchange, Level, Quote, nearest_expiry
from mralgox.money import paise

log = logging.getLogger(__name__)

BASE = "https://api.upstox.com"
CONTRACTS = "/v2/option/contract"
QUOTES = "/v3/market-quote/quotes"
ALLOWED = frozenset({CONTRACTS, QUOTES})

# 80 strikes, both rights: about 4% to 8% either side. Enough for the strategy, and a shorter request URL.
MAX_CONTRACTS_PER_INDEX = 160

INDEX_KEYS: dict[str, tuple[str, Exchange]] = {
    "NIFTY": ("NSE_INDEX|Nifty 50", "NSE"),
    "SENSEX": ("BSE_INDEX|SENSEX", "BSE"),
}


class DataError(RuntimeError):
    """The feed gave no usable answer. The engine treats it as no data and blocks entries."""


class TokenError(DataError):
    """The token is missing, expired or revoked."""


class UpstoxClient:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None) -> None:
        if not token:
            raise TokenError("no Upstox token is set")
        self._http = httpx.Client(
            base_url=BASE,
            headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(5.0),
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def _get(self, path: str, params: dict[str, str]) -> Any:
        if path not in ALLOWED:
            raise PermissionError(f"{path} is not a market data path")
        try:
            response = self._http.get(path, params=params)
        except httpx.HTTPError as error:
            raise DataError(f"{path}: {type(error).__name__}") from error
        if response.status_code in (401, 403):
            raise TokenError(f"Upstox refused the token ({response.status_code})")
        if response.status_code != 200:
            raise DataError(f"{path}: HTTP {response.status_code}")
        try:
            body = json.loads(response.text, parse_float=Decimal)
        except ValueError as error:
            raise DataError(f"{path}: not JSON") from error
        if body.get("status") != "success" or "data" not in body:
            raise DataError(f"{path}: no success status")
        return body["data"]

    def contracts(self, underlying: str) -> list[Contract]:
        """Every listed option on the index. Lot size, tick and expiry all come from here."""
        key, exchange = INDEX_KEYS[underlying]
        rows = self._get(CONTRACTS, {"instrument_key": key})
        return [
            Contract(
                key=row["instrument_key"],
                symbol=row["trading_symbol"],
                underlying=underlying,
                exchange=exchange,
                expiry=date.fromisoformat(row["expiry"]),
                strike=paise(row["strike_price"]),
                right=row["instrument_type"],
                lot_size=int(row["lot_size"]),
                tick=int(row["tick_size"]),
            )
            for row in rows
            if row["instrument_type"] in ("CE", "PE")
        ]

    def quotes(self, keys: list[str]) -> dict[str, dict[str, Any]]:
        """Raw quotes by instrument key. Upstox leaves out instruments it has no data for."""
        rows = self._get(QUOTES, {"instrument_key": ",".join(keys)})
        return {row["instrument_token"]: row for row in rows.values()}


def _levels(rows: list[dict[str, Any]]) -> tuple[Level, ...]:
    """Upstox pads an empty book with zeros; those are not prices."""
    return tuple(Level(paise(r["price"]), int(r["quantity"])) for r in rows if r["price"] and r["quantity"])


def parse_quote(row: dict[str, Any]) -> Quote:
    traded = row.get("last_trade_time")
    return Quote(
        bids=_levels(row["depth"]["buy"]),
        asks=_levels(row["depth"]["sell"]),
        at=datetime.fromisoformat(row["timestamp"]),
        last_trade_at=datetime.fromtimestamp(int(traded) / 1000, IST) if traded and int(traded) else None,
        open_interest=int(row.get("oi") or 0),
    )


class UpstoxFeed:
    """Nearest-expiry chains around the money for both indices, in one request per poll."""

    def __init__(
        self,
        client: UpstoxClient,
        quote_limit: int,
        underlyings: tuple[str, ...] = ("NIFTY", "SENSEX"),
        clock: Callable[[], datetime] = lambda: datetime.now(IST),
    ) -> None:
        self._client = client
        self._clock = clock
        self._quote_limit = quote_limit
        self._underlyings = underlyings
        self._day: date | None = None
        self._contracts: dict[str, list[Contract]] = {}
        self._window: dict[str, tuple[Contract, ...]] = {}

    def _load_day(self, today: date) -> None:
        contracts: dict[str, list[Contract]] = {}
        for name in self._underlyings:
            try:
                listed = self._client.contracts(name)
            except TokenError:
                raise
            except DataError as error:
                log.warning("no contracts for %s: %s", name, error)  # the other index can still run
                continue
            expiry = nearest_expiry(listed, today)
            if expiry is not None:
                contracts[name] = [c for c in listed if c.expiry == expiry]
        if not contracts:
            raise DataError("no option contracts for any index")
        self._contracts, self._day, self._window = contracts, today, {}

    def _choose_strikes(self, spots: dict[str, int]) -> None:
        """Keep the strikes nearest spot. The window is fixed for the day so held legs never drop out."""
        per_index = min(
            MAX_CONTRACTS_PER_INDEX,
            (self._quote_limit - len(self._underlyings)) // len(self._underlyings),
        )
        for name, spot in spots.items():
            if name not in self._window:
                nearest = sorted(self._contracts[name], key=lambda c: (abs(c.strike - spot), c.key))
                self._window[name] = tuple(sorted(nearest[:per_index], key=lambda c: (c.strike, c.right)))

    def poll(self, now: datetime) -> dict[str, Chain]:
        today = now.astimezone(IST).date()
        if self._day != today:
            self._load_day(today)
        index_keys = {name: INDEX_KEYS[name][0] for name in self._contracts}
        wanted = [*index_keys.values(), *(c.key for w in self._window.values() for c in w)]
        rows = self._client.quotes(wanted)
        received = self._clock()
        spots = {name: paise(rows[key]["last_price"]) for name, key in index_keys.items() if key in rows}
        self._choose_strikes(spots)
        chains = {}
        for name, spot in spots.items():
            quotes = {}
            for contract in self._window[name]:
                if contract.key in rows:
                    try:
                        quotes[contract.key] = parse_quote(rows[contract.key])
                    except (KeyError, ValueError, TypeError) as error:
                        log.warning(
                            "dropped a malformed quote for %s: %s", contract.symbol, type(error).__name__
                        )
            if quotes:
                chains[name] = Chain(
                    name, self._window[name][0].expiry, spot, received, self._window[name], quotes
                )
        return chains
