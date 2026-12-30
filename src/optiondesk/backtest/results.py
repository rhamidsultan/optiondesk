"""What a run over many days came to (PBI B-14, #37; BT-10, BT-11).

    figures(days).net, .drawdown, .by_month ...

Every amount is in whole paise and after charges, unless its name says otherwise. A day counts as won when it ended
above zero after charges. The unit is the day, because the strategy starts and ends in one.
"""
from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date

from optiondesk.backtest.engine import TRADED, Day
from optiondesk.backtest.leg import REENTERED, STOPPED
from optiondesk.backtest.session import SELL, paise

YEAR = 252  # trading days
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@dataclass(frozen=True)
class Group:
    days: int
    net: int


@dataclass(frozen=True)
class Drawdown:
    """The deepest fall of the running total below its highest point (or below zero, where it started)."""
    amount: int = 0
    top: date | None = None  # the day of that highest point; None = the start
    bottom: date | None = None


@dataclass(frozen=True)
class Figures:
    first: date
    last: date
    listed: int  # trading days in the run
    traded: int
    filtered: int  # left alone by a day filter
    unusable: int  # left alone for want of prices or rules
    net: int
    gross: int
    charges: int
    slippage: int
    orders: int
    stops: int
    reentries: int
    won: int
    average_win: int
    average_loss: int
    average: int  # of a traded day
    best: tuple[date, int] | None
    worst: tuple[date, int] | None
    drawdown: Drawdown
    sortino: float | None  # yearly; None = it cannot be worked out
    calmar: float | None
    reentered: int  # what the legs that were sold again made
    guesses: int  # traded days on which the order inside a minute decided something
    narrow: int  # traded days priced from TrueData alone
    running: list[tuple[date, int]] = field(default_factory=list)  # the total after each traded day
    by_year: dict[str, Group] = field(default_factory=dict)
    by_month: dict[str, Group] = field(default_factory=dict)
    by_weekday: dict[str, Group] = field(default_factory=dict)
    by_expiry: dict[str, Group] = field(default_factory=dict)  # calendar days to the expiry
    by_reentries: dict[str, Group] = field(default_factory=dict)
    by_event: dict[str, Group] = field(default_factory=dict)

    @property
    def win_rate(self) -> float | None:
        return self.won / self.traded * 100 if self.traded else None


def reentered_legs(day: Day) -> int:
    """What the legs that were sold again made, after their own charges."""
    out = 0
    again: dict[str, bool] = {}
    for t in day.trades:
        if t.side == SELL:
            again[t.right] = t.reason == REENTERED
        if again.get(t.right):
            out += (1 if t.side == SELL else -1) * paise(t.price, day.quantity) - t.charges
    return out


def drawdown(running: Sequence[tuple[date, int]]) -> Drawdown:
    highest, top, worst = 0, None, Drawdown()
    for day, total in running:
        if total > highest:
            highest, top = total, day
        elif highest - total > worst.amount:
            worst = Drawdown(highest - total, top, day)
    return worst


def figures(days: Sequence[Day]) -> Figures:
    """Raises ValueError for a run without a day."""
    if not days:
        raise ValueError("there is no trading day in that time")
    traded = [d for d in days if d.state == TRADED]
    running, total = [], 0
    for d in traded:
        total += d.net
        running.append((d.date, total))
    wins, losses = [d.net for d in traded if d.net > 0], [d.net for d in traded if d.net < 0]
    average = total / len(traded) if traded else 0
    below = math.sqrt(sum(min(d.net, 0) ** 2 for d in traded) / len(traded)) if traded else 0
    fall = drawdown(running)
    again = {d.date: sum(t.reason == REENTERED for t in d.trades) for d in traded}

    def groups(name: Callable[[Day], str], order: Callable[[str], object] = str) -> dict[str, Group]:
        found: dict[str, list[int]] = defaultdict(list)
        for d in traded:
            found[name(d)].append(d.net)
        return {k: Group(len(found[k]), sum(found[k])) for k in sorted(found, key=order)}  # type: ignore[arg-type]

    return Figures(
        days[0].date, days[-1].date, len(days), len(traded), sum(d.filtered for d in days),
        sum(d.state != TRADED and not d.filtered for d in days), total, sum(d.gross for d in traded),
        sum(d.charges for d in traded), sum(d.slippage for d in traded), sum(len(d.trades) for d in traded),
        sum(t.reason == STOPPED for d in traded for t in d.trades), sum(again.values()), len(wins),
        round(sum(wins) / len(wins)) if wins else 0, round(sum(losses) / len(losses)) if losses else 0, round(average),
        max(((d.date, d.net) for d in traded), key=lambda x: x[1], default=None),
        min(((d.date, d.net) for d in traded), key=lambda x: x[1], default=None), fall,
        average / below * math.sqrt(YEAR) if below else None,
        average * YEAR / fall.amount if fall.amount else None,
        sum(map(reentered_legs, traded)), sum(bool(d.both_crossed or d.only_touched) for d in traded),
        sum(set(d.sources) == {"truedata"} for d in traded), running,
        groups(lambda d: f"{d.date:%Y}"), groups(lambda d: f"{d.date:%Y-%m}"),
        groups(lambda d: WEEKDAYS[d.date.weekday()], WEEKDAYS.index),
        groups(lambda d: str((d.expiry - d.date).days if d.expiry else 0), int),
        groups(lambda d: str(again[d.date]), int), groups(lambda d: "event" if d.events else "no event"))
