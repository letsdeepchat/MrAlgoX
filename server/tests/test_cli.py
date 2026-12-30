from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import EXPIRY, Market, at

from mralgox import cli, report
from mralgox.journal import read
from mralgox.settings import Settings
from mralgox.upstox import DataError, TokenError


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class Feed:
    def __init__(self, market: Market, clock: Clock) -> None:
        self.market, self.clock, self.polls = market, clock, 0

    def poll(self, now: datetime):  # type: ignore[no-untyped-def]
        self.polls += 1
        if self.polls == 3:
            raise DataError("HTTP 503")
        return self.market.chains(self.clock())


@pytest.fixture
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    monkeypatch.chdir(tmp_path)
    return Settings(risk_capital_rupees=Decimal(1_000_000), data_dir=tmp_path, poll_seconds=20)


def test_a_run_waits_for_the_open_survives_an_outage_and_ends_at_the_close(
    settings: Settings, market: Market, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clock = Clock(at("09:14:30", EXPIRY))
    feed = Feed(market, clock)
    assert cli.shadow(settings, feed, "SYNTHETIC", clock, clock.sleep) == 0
    assert clock.now >= at("15:45:00", EXPIRY)
    entries = list(read(tmp_path / "shadow" / "journal.jsonl"))
    assert [e.kind for e in entries][:3] == ["session", "day", "decision"]
    assert "opened" in {e.kind for e in entries}
    book, summary = report.summarise(entries)
    assert book.open == [] and len(summary.trades) == 1
    assert "The market is closed" in (tmp_path / "shadow" / "report.html").read_text("utf-8")

    # The tape it recorded gives the same decisions when replayed.
    assert cli.replay(tmp_path / "shadow" / "tape", tmp_path / "again", settings.capital) == 0
    again = list(read(tmp_path / "again" / "journal.jsonl"))
    kinds = ("decision", "opened", "fill", "phase", "settled")
    assert [(e.at, e.kind, e.data) for e in again if e.kind in kinds] == [
        (e.at, e.kind, e.data) for e in entries if e.kind in kinds
    ]


def test_a_refused_token_stops_the_run(settings: Settings, market: Market) -> None:
    class Refused:
        def poll(self, now: datetime):  # type: ignore[no-untyped-def]
            raise TokenError("Upstox refused the token (401)")

    clock = Clock(at("10:00:00"))
    assert cli.shadow(settings, Refused(), "UPSTOX", clock, clock.sleep) == 1


def test_a_holiday_ends_at_once(settings: Settings, market: Market) -> None:
    clock = Clock(datetime.fromisoformat("2027-01-26T10:00:00+05:30"))
    feed = Feed(market, clock)
    assert cli.shadow(settings, feed, "UPSTOX", clock, clock.sleep) == 0
    assert feed.polls == 0


def test_commands_without_a_token_say_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli.main(["shadow"]) == 1
    assert "MRALGOX_UPSTOX_TOKEN" in capsys.readouterr().err
    assert cli.main(["check"]) == 1
    assert cli.main(["pause"]) == 0
    assert (tmp_path / "data/shadow/PAUSED").exists()
    assert cli.main(["resume"]) == 0
    assert cli.main(["report"]) == 0
