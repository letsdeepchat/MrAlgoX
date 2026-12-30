"""Results after every cost, with the sample size and an interval beside every average."""

from __future__ import annotations

import html
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from mralgox.engine import Book
from mralgox.journal import Entry
from mralgox.market import IST
from mralgox.money import fmt
from mralgox.structures import Phase, Structure

MIN_SAMPLE = 20
WARNING = (
    "Simulated trades on an unvalidated strategy. No real order was sent. "
    "These results are a system test, not evidence of future profit."
)


@dataclass(frozen=True, slots=True)
class Summary:
    synthetic: bool
    trades: list[Structure]
    open: list[Structure]
    net: int
    open_net: int
    costs: int
    slippage: int
    interval: tuple[float, float] | None
    first: datetime | None
    last: datetime | None


def block_bootstrap(values: list[int], block: int = 5, draws: int = 4000) -> tuple[float, float]:
    """90% interval for the mean, resampling runs of neighbouring trades to keep their dependence."""
    rng = random.Random(0)  # noqa: S311 - fixed seed so a report is repeatable
    n = len(values)
    means = []
    for _ in range(draws):
        sample: list[int] = []
        while len(sample) < n:
            start = rng.randrange(n)
            sample += [values[(start + j) % n] for j in range(block)]
        means.append(sum(sample[:n]) / n)
    means.sort()
    return means[int(0.05 * draws)], means[int(0.95 * draws) - 1]


def summarise(entries: list[Entry]) -> tuple[Book, Summary]:
    book = Book()
    synthetic = False
    for entry in entries:
        book.apply(entry)
        synthetic = synthetic or (entry.kind == "session" and entry.data["source"] == "SYNTHETIC")
    # An entry that never filled cost nothing and is not a trade.
    trades = [s for s in book.structures.values() if s.done and any(s.opened)]
    running = [s for s in book.open if any(s.opened)]
    nets = [s.net for s in trades]
    return book, Summary(
        synthetic=synthetic,
        trades=trades,
        open=running,
        net=sum(nets),
        open_net=sum(s.net for s in running),
        costs=sum(s.costs for s in [*trades, *running]),
        slippage=sum(s.slippage for s in [*trades, *running]),
        interval=block_bootstrap(nets) if len(nets) >= MIN_SAMPLE else None,
        first=entries[0].at if entries else None,
        last=entries[-1].at if entries else None,
    )


def _facts(s: Summary) -> list[tuple[str, str]]:
    count = len(s.trades)
    rows = [
        ("Closed trades", str(count)),
        ("Net after costs, closed", fmt(s.net, signed=True)),
        ("Open now, marked at exit prices", f"{fmt(s.open_net, signed=True)} in {len(s.open)}"),
        ("Charges paid", fmt(s.costs)),
        ("Lost to spread and slippage", fmt(s.slippage)),
    ]
    if count:
        rows.append(("Average per closed trade", fmt(round(s.net / count), signed=True)))
        rows.append(("Winners", f"{sum(t.net > 0 for t in s.trades)} of {count}"))
    if s.interval:
        low, high = (fmt(round(v), signed=True) for v in s.interval)
        rows.append(("90% interval for the average", f"{low} to {high}"))
        rows.append(
            ("Verdict", "Above zero so far" if s.interval[0] > 0 else "Not distinguishable from zero")
        )
    else:
        rows.append(("Verdict", f"Too few trades to judge: {count} of at least {MIN_SAMPLE}"))
    if s.first and s.last:
        rows.append(
            ("Period", f"{s.first.astimezone(IST):%d %b %Y %H:%M} to {s.last.astimezone(IST):%d %b %Y %H:%M}")
        )
    return rows


def _why(structure: Structure) -> str:
    return (structure.exit_reason or structure.phase.value).replace("_", " ")


def text(entries: list[Entry]) -> str:
    book, s = summarise(entries)
    out = [f"*** {'SYNTHETIC DATA. ' if s.synthetic else ''}{WARNING}", ""]
    out += [f"{name:<34}{value}" for name, value in _facts(s)]
    if s.trades or s.open:
        out += ["", f"{'Trade':<34}{'Net':>14}{'Charges':>12}  Exit"]
        for t in [*s.trades, *s.open]:
            out.append(f"{t.proposal.id:<34}{fmt(t.net, signed=True):>14}{fmt(t.costs):>12}  {_why(t)}")
    if book.last_verdict:
        out += ["", "Latest decision for each index today:"]
        for name, reasons in sorted(book.last_verdict.items()):
            out.append(f"  {name}: {'entered' if not reasons else 'no trade, ' + ', '.join(reasons)}")
    return "\n".join(out)


def page(entries: list[Entry], now: datetime, status: str) -> str:
    """One self-contained page that refreshes itself. It is written next to the journal."""
    book, s = summarise(entries)
    e = html.escape
    daily: dict[str, int] = defaultdict(int)
    for t in s.trades:
        if t.closed_at:
            daily[f"{t.closed_at.astimezone(IST):%d %b %Y}"] += t.net
    facts = "".join(f"<tr><th>{e(a)}</th><td>{e(b)}</td></tr>" for a, b in _facts(s))
    trades = "".join(
        f"<tr><td>{e(t.proposal.underlying)}</td><td>{t.proposal.created_at.astimezone(IST):%d %b %H:%M}</td>"
        f"<td>{e(', '.join(f'{leg.side.lower()} {leg.contract.strike // 100} {leg.contract.right}' for leg in t.proposal.legs))}</td>"
        f"<td>{'open, ' if t.phase is not Phase.CLOSED else ''}{e(_why(t))}</td>"
        f"<td class=n>{e(fmt(t.costs))}</td><td class=n>{e(fmt(t.net, signed=True))}</td></tr>"
        for t in reversed([*s.trades, *s.open])
    )
    days = "".join(
        f"<tr><td>{e(d)}</td><td class=n>{e(fmt(v, signed=True))}</td></tr>" for d, v in daily.items()
    )
    verdicts = "".join(
        f"<li>{e(n)}: {e('entered' if not r else 'no trade: ' + ', '.join(x.replace('_', ' ') for x in r))}</li>"
        for n, r in sorted(book.last_verdict.items())
    )
    banner = "SYNTHETIC DATA. " if s.synthetic else ""
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta http-equiv=refresh content=15>
<meta name=viewport content="width=device-width,initial-scale=1"><title>MrAlgoX shadow results</title>
<style>:root{{color-scheme:light dark}}body{{font:16px/1.5 system-ui,sans-serif;max-width:60rem;margin:2rem auto;padding:0 1rem}}
.warn{{border:2px solid;padding:.75rem 1rem;border-radius:.5rem}}table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;padding:.4rem .6rem;border-bottom:1px solid #8886;vertical-align:top}}.n{{text-align:right;white-space:nowrap}}
.scroll{{overflow-x:auto}}</style>
<h1>MrAlgoX shadow results</h1><p class=warn><strong>{banner}</strong>{e(WARNING)}</p>
<p>{e(status)} Updated {now.astimezone(IST):%d %b %Y %H:%M:%S} IST.</p><table>{facts}</table>
<h2>Today's decisions</h2><ul>{verdicts or "<li>None yet</li>"}</ul>
<h2>Trades</h2><div class=scroll><table><tr><th>Index<th>Entered<th>Legs<th>State<th class=n>Charges<th class=n>Net</tr>
{trades or "<tr><td colspan=6>No trades yet</td></tr>"}</table></div>
<h2>By day</h2><table>{days or "<tr><td>No closed trades yet</td></tr>"}</table></html>"""
