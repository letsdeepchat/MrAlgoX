"""Command line for the shadow run. There is no command that places a real order."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from mralgox import report, synthetic, tape
from mralgox.engine import Engine
from mralgox.journal import Journal, read
from mralgox.market import IST, Calendar, Chain
from mralgox.money import fmt, paise
from mralgox.rules import RuleBook
from mralgox.settings import Settings
from mralgox.strategy import IronCondor, load_parameters
from mralgox.structures import Phase
from mralgox.upstox import DataError, TokenError, UpstoxClient, UpstoxFeed

log = logging.getLogger("mralgox")


class Feed(Protocol):
    def poll(self, now: datetime) -> dict[str, Chain]: ...


def _now() -> datetime:
    return datetime.now(IST)


class Files:
    def __init__(self, root: Path) -> None:
        self.journal = root / "journal.jsonl"
        self.page = root / "report.html"
        self.tape = root / "tape"
        self.pause = root / "PAUSED"


def _engine(rules: RuleBook, files: Files, capital: int | None) -> tuple[Engine, Journal]:
    journal = Journal(files.journal)
    strategy = IronCondor(rules, Calendar(rules), load_parameters())
    return Engine(rules, journal, strategy, capital, files.pause.exists), journal


def _write_page(files: Files, journal: Journal, now: datetime, status: str) -> None:
    fresh = files.page.with_suffix(".tmp")
    fresh.write_text(report.page(journal.entries, now, status), "utf-8")
    fresh.replace(files.page)


def _feed(settings: Settings, rules: RuleBook) -> tuple[UpstoxClient, UpstoxFeed]:
    if settings.upstox_token is None:
        raise TokenError("MRALGOX_UPSTOX_TOKEN is not set in .env")
    client = UpstoxClient(settings.upstox_token.get_secret_value())
    limit = rules.integer("instruments_per_quote", "upstox", datetime.now(IST).date())
    return client, UpstoxFeed(client, limit)


def check(settings: Settings) -> int:
    """Read one snapshot and say what is ready and what is not."""
    rules = RuleBook.load()
    now = datetime.now(IST)
    ready = True
    if settings.capital is None:
        print("NOT READY  Risk capital is not set, so every entry is blocked.")
        ready = False
    else:
        gate_day = now.date()
        trade = settings.capital * rules.decimal("max_loss_per_trade", "risk_capital", gate_day)
        day = settings.capital * rules.decimal("daily_loss_limit", "risk_capital", gate_day)
        print(f"ready      Risk capital {fmt(settings.capital)}.")
        print(f"           Limits: {fmt(int(trade))} per trade, {fmt(int(day))} per day.")
    try:
        client, feed = _feed(settings, rules)
        feed.poll(now)
        chains = feed.poll(datetime.now(IST))
        client.close()
        for name, chain in chains.items():
            lot = chain.contracts[0].lot_size
            expected = rules.integer("lot_size", name, chain.expiry)
            match = "ready     " if lot == expected else "NOT READY "
            ready = ready and lot == expected
            print(
                f"{match} {name} {chain.spot / 100:.2f}, expiry {chain.expiry:%d %b %Y}, lot {lot} "
                f"(rules say {expected}), {len(chain.quotes)} option quotes."
            )
    except DataError as error:
        print(f"NOT READY  {error}")
        ready = False
    calendar = Calendar(rules)
    is_open = calendar.is_open(now, date.max)
    print(f"{'ready     ' if is_open else 'closed    '} Market is {'open' if is_open else 'closed'}.")
    return 0 if ready else 1


def shadow(
    settings: Settings,
    feed: Feed,
    source: str,
    clock: Callable[[], datetime] = _now,
    sleep: Callable[[float], None] = time.sleep,
) -> int:
    """Follow quotes until the session ends, trading only in simulation."""
    rules = RuleBook.load()
    calendar = Calendar(rules)
    files = Files(settings.data_dir / "shadow")
    engine, journal = _engine(rules, files, settings.capital)
    recorder = tape.Recorder(files.tape)
    now = clock()
    journal.append(now, "session", {"source": source, "capital_set": settings.capital is not None})
    print(f"Shadow run started. Results: {files.page.resolve()}")
    page_due = now
    failures = 0
    try:
        while True:
            now = clock()
            trading = calendar.is_trading_day(now.date())
            if not trading or now >= calendar.closes(now.date(), date.max):
                engine.tick(now, {})
                _write_page(files, journal, now, "The market is closed.")
                print("The market is closed. Run this again on the next trading day before 09:15 IST.")
                return 0
            if now < calendar.opens(now.date()):
                sleep(min(20.0, (calendar.opens(now.date()) - now).total_seconds()))
                continue
            chains: dict[str, Chain] = {}
            status = "Live quotes are arriving."
            try:
                chains = feed.poll(now)
                failures = 0
            except TokenError:
                raise
            except DataError as error:
                failures += 1
                status = f"No live quotes: {error}. Entries are blocked."
                log.warning("%s", status)
            now = clock()
            if chains:
                recorder.write(now, chains)
            engine.tick(now, chains)
            if now >= page_due:
                _write_page(files, journal, now, status)
                page_due = now + timedelta(seconds=15)
            sleep(min(60.0, settings.poll_seconds * 2 ** min(failures, 5)))
    except TokenError as error:
        _write_page(files, journal, clock(), f"Stopped: {error}")
        print(f"Stopped: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        _write_page(files, journal, clock(), "Stopped by you. Simulated positions are kept.")
        print("\nStopped. Simulated positions are kept and resume on the next run.")
        return 0
    finally:
        journal.close()


def replay(source: Path, output: Path, capital: int | None) -> int:
    """Run the same engine over recorded sessions."""
    rules = RuleBook.load()
    files = Files(output)
    if files.journal.exists():
        print(f"{files.journal} already exists. Choose an empty folder.", file=sys.stderr)
        return 1
    engine, journal = _engine(rules, files, capital)
    for path in sorted(source.glob("*.jsonl.gz")) if source.is_dir() else [source]:
        for now, chains in tape.play(path):
            engine.tick(now, chains)
    print(report.text(journal.entries))
    journal.close()
    return 0


def demo(output: Path) -> int:
    """Two invented sessions, to see the engine work without a token. The result means nothing."""
    rules = RuleBook.load()
    calendar = Calendar(rules)
    files = Files(output / "SYNTHETIC-demo")
    files.journal.unlink(missing_ok=True)
    engine, journal = _engine(rules, files, paise(1_000_000))
    days = (date(2027, 1, 4), date(2027, 1, 5))
    journal.append(calendar.opens(days[0]), "session", {"source": synthetic.LABEL, "capital_set": True})
    lot = rules.integer("lot_size", "NIFTY", days[1])
    listed = synthetic.contracts("NIFTY", "NSE", days[1], paise(26_000), paise(50), lot)
    now = calendar.opens(days[0])
    for seed, day in enumerate(days):
        for now, chains in synthetic.session(calendar, day, listed, paise(26_000), seed):
            engine.tick(now, chains)
    print(report.text(journal.entries))
    _write_page(files, journal, now, "Invented prices.")
    print(f"\nPage: {files.page.resolve()}")
    journal.close()
    return 0


def settle(settings: Settings, structure_id: str, level: str) -> int:
    """Enter the exchange's settlement value for a structure that expired while the run was stopped."""
    engine, journal = _engine(RuleBook.load(), Files(settings.data_dir / "shadow"), settings.capital)
    structure = engine.book.structures.get(structure_id)
    if structure is None or structure.phase is not Phase.UNRESOLVED:
        print(f"{structure_id} is not waiting for a settlement value.", file=sys.stderr)
        journal.close()
        return 1
    engine.settle_at(structure_id, paise(level), datetime.now(IST))
    print(f"{structure_id} settled at {level}: {fmt(structure.net, signed=True)} after costs.")
    journal.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mralgox", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="test the token, the data and the settings")
    commands.add_parser("shadow", help="trade in simulation on live quotes until the market closes")
    commands.add_parser("report", help="print results so far")
    commands.add_parser("pause", help="cancel simulated entries in progress and block new ones")
    commands.add_parser("resume", help="allow new simulated entries again")
    commands.add_parser("demo", help="run on invented prices, no token needed")
    settling = commands.add_parser("settle", help="enter a missed expiry settlement value")
    settling.add_argument("id")
    settling.add_argument("level", help="index settlement value, for example 26012.35")
    replaying = commands.add_parser("replay", help="run the engine over recorded sessions")
    replaying.add_argument("source", type=Path)
    replaying.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(message)s")
    # httpx logs full request URLs at INFO; keep them out of any log file.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    settings = Settings()
    files = Files(settings.data_dir / "shadow")
    match args.command:
        case "check":
            return check(settings)
        case "shadow":
            try:
                client, feed = _feed(settings, RuleBook.load())
                try:
                    return shadow(settings, feed, "UPSTOX")
                finally:
                    client.close()
            except TokenError as error:
                print(f"NOT READY  {error}", file=sys.stderr)
                return 1
        case "report":
            print(report.text(list(read(files.journal))))
        case "pause":
            files.pause.parent.mkdir(parents=True, exist_ok=True)
            files.pause.touch()
            print("Paused. Entries are blocked; open simulated positions are still managed.")
        case "resume":
            files.pause.unlink(missing_ok=True)
            print("Resumed.")
        case "demo":
            return demo(settings.data_dir)
        case "replay":
            return replay(args.source, args.output, settings.capital)
        case "settle":
            return settle(settings, args.id, args.level)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
