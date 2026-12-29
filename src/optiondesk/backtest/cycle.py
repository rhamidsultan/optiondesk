"""Both legs of a straddle through one day's minutes (PBI B-06, #29; BT-02).

    cycle = Cycle(spec, fills, tick, {"CE": Decimal("150"), "PE": Decimal("100")})
    for bars in minutes:
        for event in cycle.minute(bars, may_reenter=now < spec.last_entry_time): ...

The two legs walk through a minute side by side (`leg.path`): both opens, both first extremes and so on. In which order
the call and the put really moved is a guess, so a minute in which both crossed a level is counted. When a leg stops,
the other one's stop moves to its sold price only from the next minute on: nobody knows whether its order would have
been changed in time, so the move never saves a leg in the same minute.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from optiondesk.backtest.leg import REENTERED, STOPPED, Event, Leg, path
from optiondesk.settings import Fills
from optiondesk.spec import Spec

RIGHTS = ("CE", "PE")
OTHER = {"CE": "PE", "PE": "CE"}


@dataclass(frozen=True)
class Prices:
    """What was traded in a minute, in rupees."""
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


class Cycle:
    def __init__(self, spec: Spec, fills: Fills, tick: Decimal, sold: Mapping[str, Decimal]) -> None:
        self.spec = spec
        self.legs = {right: Leg(right, spec, fills, tick, sold[right]) for right in RIGHTS}
        self.both_crossed = 0  # minutes in which both legs were bought or sold: their order is a guess
        self.only_touched = 0  # re-entries in a minute that closed above the level: its low alone shows them

    def minute(self, bars: Mapping[str, Prices | None], may_reenter: bool) -> list[Event]:
        """One minute of both legs; None for a leg that nobody traded in it."""
        steps = {right: list(path(b.open, b.high, b.low, b.close)) for right in RIGHTS if (b := bars.get(right))}
        events: list[Event] = []
        follow: set[str] = set()  # legs whose stop moves to cost after this minute
        for n in range(4):
            for right in steps:
                price, jump = steps[right][n]
                for event in self.legs[right].visit(price, jump, may_reenter):
                    events.append(event)
                    if event.kind == STOPPED:
                        follow.discard(right)
                        if self.legs[OTHER[right]].is_open:
                            follow.add(OTHER[right])
        crossed = {e.right for e in events if e.kind in (STOPPED, REENTERED)}
        self.both_crossed += len(crossed) == 2
        for e in events:
            bar = bars[e.right]
            self.only_touched += e.kind == REENTERED and bar is not None and bar.close > e.level
        if self.spec.trail_to_cost:
            for right in RIGHTS:
                if right in follow:
                    events += self.legs[right].move_stop(self.legs[right].sold)
        return events
