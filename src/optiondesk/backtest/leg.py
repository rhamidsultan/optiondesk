"""One sold option through its day: stop and re-entry, price by price (PBIs B-06, #29, and B-07, #30; BT-02,
BT-03).

    leg = Leg("CE", spec, fills, tick, sold=Decimal("100"))
    for price, jump in path(bar):
        for event in leg.visit(price, jump): ...

A minute bar gives four prices in an order that nobody recorded. `path` takes the usual assumption: open, then the
extreme nearer to the open, then the other one, then close; when both are equally near, the high first, which is worse
for a seller. Between two of them the price passed every level in between, so a level is met at the level itself.
Between a close and the next open it JUMPED: a level in between was never traded, and the next price is the first one
there was.

Everything that is bought is bought a little higher than that, everything sold again a little lower (settings.toml
[fills]): half the measured distance between bid and ask for an option of that price, and for a stop what real stops
cost. Every price here is one that was traded.

A price that goes through a stop's trigger inside a minute fills it there; the owner's twelve real stops of October
did too, the worst 1.70 above. It is a stop-limit order, so it pays at most `stop_limit_pct` more than its trigger.
When the price JUMPS over the trigger, the stop costs the price it jumped to plus the slippage, whatever comes later
in that minute: at the exchange the order may stay unfilled and be raised step by step, but that takes seconds, which
one price a minute cannot show, and waiting for a better price would flatter the result (functional-reviewer, 30 Dec
2026).
With `stop_from_low` the leg uses the exact stop: the app watches that one itself, and only the order at the broker, its
backup, moves in steps (`stop_order_step`).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from optiondesk.settings import Fills
from optiondesk.spec import Spec

HUNDRED = Decimal(100)
STOPPED, REENTERED, STOP_MOVED = "stopped", "sold again", "stop moved"


def path(open_: Decimal, high: Decimal, low: Decimal, close: Decimal) -> Iterator[tuple[Decimal, bool]]:
    """(price, whether it jumped there) for the four prices of a bar."""
    if not low <= min(open_, close) <= max(open_, close) <= high:
        raise ValueError(f"these are not the prices of a bar: {open_}, {high}, {low}, {close}")
    first, second = (high, low) if high - open_ <= open_ - low else (low, high)
    yield open_, True
    yield first, False
    yield second, False
    yield close, False


def up(price: Decimal, tick: Decimal) -> Decimal:
    return (price / tick).to_integral_value(ROUND_CEILING) * tick


def down(price: Decimal, tick: Decimal) -> Decimal:
    """At least one step: nothing is sold for nothing."""
    return max((price / tick).to_integral_value(ROUND_FLOOR), Decimal(1)) * tick


@dataclass(frozen=True)
class Event:
    kind: str
    right: str
    price: Decimal  # filled at; for a stop that moved its new trigger
    level: Decimal  # the trigger or re-entry level it belongs to
    traded: Decimal  # the price in the market that it was filled at, before slippage


@dataclass
class Leg:
    right: str
    spec: Spec
    fills: Fills
    tick: Decimal
    sold: Decimal  # what it was last sold at
    first: Decimal = field(init=False)  # what it was first sold at that day
    stop: Decimal = field(init=False)  # it is bought back when the price reaches this
    low: Decimal = field(init=False)  # lowest price since it was last sold
    high: Decimal | None = None  # highest price since the stop was filled
    is_open: bool = True
    used: int = 0  # re-entries
    done: bool = False  # closed for the day: never sold again
    highest: Decimal | None = None  # the day's upper price band; no order can stand at or above it

    def __post_init__(self) -> None:
        self.first = self.sold
        self._start(self.sold)

    def _start(self, price: Decimal) -> None:
        self.sold = self.low = price
        self.stop = self._above(price)
        self.high, self.is_open = None, True

    def _above(self, price: Decimal) -> Decimal:
        return self._allowed(up(price * (1 + Decimal(str(self.spec.leg_stop_pct)) / HUNDRED), self.tick))

    def _allowed(self, price: Decimal) -> Decimal:
        return price if self.highest is None else min(price, self.highest - self.tick)

    def move_stop(self, to: Decimal) -> list[Event]:
        """A stop only ever moves down, towards less loss."""
        if not self.is_open or to >= self.stop:
            return []
        self.stop = to
        return [Event(STOP_MOVED, self.right, to, to, to)]

    def close(self) -> None:
        """Bought back for another reason than its stop: it stays out for the day."""
        self.is_open, self.done = False, True

    def visit(self, price: Decimal, jump: bool, may_reenter: bool) -> list[Event]:
        """The leg sees its next price. `jump` says that nothing was traded on the way."""
        if price <= 0:
            raise ValueError("a price must be above 0")
        if self.is_open:
            return self._watch_stop(price, jump)
        if self.high is None or self.done:
            return []
        self.high = max(self.high, price)
        level = self.reentry_level()
        if not may_reenter or self.used >= self.spec.reentries or level is None or price > level:
            return []
        at = price if jump else level
        filled = down(at - self.fills.market(at), self.tick)
        self.used += 1
        self._start(filled)
        events = [Event(REENTERED, self.right, filled, level, at)]
        if at >= self.stop:  # below a few steps slippage is more than the stop allows: it is past it already
            return events + self._watch_stop(at, True)
        self.low = min(filled, price)
        if self.spec.stop_from_low:
            self.stop = min(self.stop, self._above(self.low))
        return events

    def reentry_level(self) -> Decimal | None:
        """The price at which a stopped leg is sold again; None while it cannot be reached.

        Without `reentry_drop_pct` that is its first sold price. A stop that came down below that price (stop_from_low)
        can leave the leg out while the price is already lower: then it has to rise above it before it can fall back."""
        if self.high is None:
            return None
        if self.spec.reentry_drop_pct > 0:
            wanted = self.high * (1 - Decimal(str(self.spec.reentry_drop_pct)) / HUNDRED)
            return (wanted / self.tick).to_integral_value(ROUND_FLOOR) * self.tick  # 0 is never reached
        return self.first if self.high > self.first else None

    def _watch_stop(self, price: Decimal, jump: bool) -> list[Event]:
        if price < self.stop:
            self.low = min(self.low, price)
            if self.spec.stop_from_low:
                self.stop = min(self.stop, self._above(self.low))
            return []
        at, filled = price, up(price + self.fills.stop_slippage, self.tick)
        if not jump:
            limit = self._allowed(up(self.stop * (1 + self.fills.stop_limit_pct / HUNDRED), self.tick))
            at, filled = self.stop, min(up(self.stop + self.fills.stop_slippage, self.tick), limit)
        self.is_open, self.high = False, max(self.stop, price)
        return [Event(STOPPED, self.right, filled, self.stop, at)]
