"""Journal, tape, Upstox client and report."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from conftest import EXPIRY, Rig, at

from mralgox import report, tape
from mralgox.journal import Journal, JournalCorrupt, read
from mralgox.settings import Settings
from mralgox.upstox import DataError, TokenError, UpstoxClient, UpstoxFeed, parse_quote


def _journal(path: Path) -> None:
    journal = Journal(path)
    for i in range(3):
        journal.append(at("10:00:00"), "note", {"i": i})
    journal.close()


@pytest.mark.parametrize(
    "damage",
    [
        lambda lines: [lines[0].replace('"i": 0', '"i": 9'), *lines[1:]],
        lambda lines: [lines[0], lines[2]],
        lambda lines: [lines[1], lines[0], lines[2]],
        lambda lines: [*lines[:2], lines[2][:20]],
    ],
    ids=["edited", "deleted", "reordered", "cut"],
)
def test_a_damaged_journal_is_refused(tmp_path: Path, damage) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "j.jsonl"
    _journal(path)
    assert len(list(read(path))) == 3
    path.write_text("".join(damage(path.read_text("utf-8").splitlines(keepends=True))), "utf-8")
    with pytest.raises(JournalCorrupt):
        Journal(path)


def test_two_runs_cannot_share_a_journal(tmp_path: Path) -> None:
    first = Journal(tmp_path / "j.jsonl")
    with pytest.raises(RuntimeError, match="in use"):
        Journal(tmp_path / "j.jsonl")
    first.close()


def test_tape_returns_exactly_what_was_recorded(market, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    ticks = [at("10:00:00"), at("10:00:02")]
    recorder = tape.Recorder(tmp_path)
    for now in ticks:
        recorder.write(now, market.chains(now))
    played = list(tape.play(tmp_path / "2027-01-04.jsonl.gz"))
    assert played == [(now, market.chains(now)) for now in ticks]


# Shapes follow the Upstox documentation. The numbers are invented.
STAMP = "2027-01-04T10:00:00.120+05:30"


def _row(key: str, price: float = 100.05) -> dict:  # type: ignore[type-arg]
    return {
        "instrument_token": key,
        "timestamp": STAMP,
        "last_price": price,
        "last_trade_time": "1799037000000",
        "oi": 1200.0,
        "depth": {
            "buy": [{"price": 100.0, "quantity": 65, "orders": 1}, {"price": 0, "quantity": 0, "orders": 0}],
            "sell": [
                {"price": 100.1, "quantity": 130, "orders": 2},
                {"price": 0.0, "quantity": 0, "orders": 0},
            ],
        },
    }


def _contract(strike: int, right: str, expiry: str = "2027-01-05") -> dict:  # type: ignore[type-arg]
    return {
        "instrument_key": f"NSE_FO|{strike}{right}{expiry}",
        "trading_symbol": f"NIFTY {strike} {right}",
        "expiry": expiry,
        "strike_price": float(strike),
        "instrument_type": right,
        "lot_size": 65,
        "tick_size": 5.0,
    }


def _server(calls: list[httpx.Request]):  # type: ignore[no-untyped-def]
    def handle(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path == "/v2/option/contract":
            strikes = range(25_000, 27_001, 50)
            rows = [_contract(k, r) for k in strikes for r in ("CE", "PE")]
            data: object = [
                *rows,
                _contract(26_000, "CE", "2027-01-12"),
                _contract(26_000, "CE", "2026-12-29"),
            ]
        else:
            keys = request.url.params["instrument_key"].split(",")
            data = {f"row{i}": _row(k, 26_010.35 if "INDEX" in k else 100.05) for i, k in enumerate(keys)}
        return httpx.Response(200, json={"status": "success", "data": data})

    return httpx.MockTransport(handle)


def test_feed_builds_the_nearest_expiry_chain_within_the_quote_limit() -> None:
    calls: list[httpx.Request] = []
    feed = UpstoxFeed(UpstoxClient("t", _server(calls)), quote_limit=41, underlyings=("NIFTY",))
    assert feed.poll(at("10:00:00")) == {}  # the first poll only learns where the index is
    chain = feed.poll(at("10:00:02"))["NIFTY"]
    assert (chain.expiry, chain.spot, len(chain.contracts)) == (EXPIRY, 2_601_035, 40)
    assert min(chain.strikes) > 2_500_000
    assert all(len(c.url.params["instrument_key"].split(",")) <= 41 for c in calls)
    assert {c.method for c in calls} == {"GET"}
    quote = chain.quotes[chain.contracts[0].key]
    assert (quote.bids[0].price, quote.asks[0].price, len(quote.bids)) == (10_000, 10_010, 1)


def test_one_missing_index_does_not_stop_the_other() -> None:
    good = _server([])

    def handle(request: httpx.Request) -> httpx.Response:
        if "SENSEX" in str(request.url) and "contract" in request.url.path:
            return httpx.Response(404)
        return good.handler(request)  # type: ignore[return-value]

    feed = UpstoxFeed(UpstoxClient("t", httpx.MockTransport(handle)), quote_limit=100)
    feed.poll(at("10:00:00"))
    assert set(feed.poll(at("10:00:02"))) == {"NIFTY"}


def test_empty_book_levels_are_not_prices() -> None:
    row = _row("x")
    row["depth"]["buy"] = [{"price": 0, "quantity": 0, "orders": 0}]
    quote = parse_quote(json.loads(json.dumps(row), parse_float=Decimal))
    assert quote.bids == ()
    assert not quote.two_sided


def test_the_client_cannot_reach_an_order_path() -> None:
    client = UpstoxClient("t", _server([]))
    for path in ("/v2/order/place", "/v3/order/place", "/v2/user/profile"):
        with pytest.raises(PermissionError):
            client._get(path, {})


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(401), TokenError),
        (httpx.Response(429), DataError),
        (httpx.Response(200, text="<html>"), DataError),
        (httpx.Response(200, json={"status": "error"}), DataError),
    ],
)
def test_bad_answers_become_data_errors(response: httpx.Response, error: type[Exception]) -> None:
    client = UpstoxClient("secret-token", httpx.MockTransport(lambda _: response))
    with pytest.raises(error) as caught:
        client.quotes(["x"])
    assert "secret-token" not in str(caught.value)


def test_a_timeout_becomes_a_data_error() -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(DataError):
        UpstoxClient("t", httpx.MockTransport(fail)).quotes(["x"])


def test_blank_settings_mean_unset(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("MRALGOX_RISK_CAPITAL_RUPEES=\nMRALGOX_UPSTOX_TOKEN=\n")
    assert (Settings().capital, Settings().upstox_token) == (None, None)
    (tmp_path / ".env").write_text("MRALGOX_RISK_CAPITAL_RUPEES=500000\nMRALGOX_UPSTOX_TOKEN=abc\n")
    assert Settings().capital == 50_000_000
    assert "abc" not in repr(Settings())


def test_report_shows_net_costs_and_a_refusal_to_judge(rig: Rig) -> None:
    rig.journal.append(at("09:15:00"), "session", {"source": "SYNTHETIC", "capital_set": True})
    now = rig.run(at("10:00:00"), 10)
    rig.run(now, 10, vol=0.09)
    text = report.text(rig.journal.entries)
    assert text.startswith("*** SYNTHETIC DATA.")
    assert "Too few trades to judge: 1 of at least 20" in text
    page = report.page(rig.journal.entries, now, "<script>")
    assert "SYNTHETIC DATA" in page
    assert "&lt;script&gt;" in page


def test_interval_covers_the_mean_and_is_repeatable() -> None:
    values = [100, -50, 30, -200, 80, 10, -5, 60, 20, -90] * 3
    low, high = report.block_bootstrap(values)
    assert low < sum(values) / len(values) < high
    assert (low, high) == report.block_bootstrap(values)


def test_no_module_outside_risk_can_make_a_pass() -> None:
    package = Path(__file__).parents[1] / "mralgox"
    for path in package.glob("*.py"):
        source = path.read_text("utf-8")
        if path.name != "risk.py":
            assert "RiskPass(" not in source, path.name
            assert "risk._KEY" not in source and "import _KEY" not in source, path.name
        # The shadow release has no code that could send an order.
        assert ".post(" not in source and '"POST"' not in source, path.name


def test_journal_lines_are_plain_json(rig: Rig) -> None:
    rig.run(at("10:00:00"), 10)
    rows = [json.loads(line) for line in rig.path.read_text("utf-8").splitlines()]
    assert [r["seq"] for r in rows] == list(range(len(rows)))
    assert date.fromisoformat(rows[0]["data"]["day"]) == date(2027, 1, 4)
