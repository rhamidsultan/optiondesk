"""One sold option through its day: stop, chase and re-entry, price by price (PBIs B-06, #29, and B-07, #30; BT-02,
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
[fills]). Every price here is one that was traded, bids and asks come with B-08.

A stop is a stop-limit order: it buys at up to `stop_limit_pct` above its trigger. A price that goes through the
trigger fills it there; the owner's twelve real stops of October did too, the worst 1.70 above. A price that JUMPS past
the limit leaves it unfilled. Then it waits at its limit, and at every later price that is still higher the limit is
raised by `chase_step_pct`, `chase_tries` times; after that it is bought at whatever the next price is.
With `stop_from_low` the leg uses the exact stop: the app watches that one itself, and only the order at the broker,
its backup, moves in steps (`stop_order_step`).
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from optiondesk.settings import Fills
from optiondesk.spec import Spec

HUNDRED = Decimal(100)
STOPPED, REENTERED, STOP_MOVED, CHASED = "stopped", "sold again", "stop moved", "stop limit raised"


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
    price: Decimal  # filled at; for a stop that moved its new trigger, for a chase its new limit
    level: Decimal  # the trigger or re-entry level it belongs to
    intrabar: bool = False  # only seen because of the high or low inside the bar

    @property
    def slippage(self) -> Decimal:
        """Rupees a unit worse than the level."""
        return abs(self.price - self.level)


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
    last: Decimal = field(init=False)  # the price seen before this one
    is_open: bool = True
    used: int = 0  # re-entries
    done: bool = False  # closed for the day: never sold again
    highest: Decimal | None = None  # the day's upper price band; no order can stand at or above it
    limit: Decimal | None = None  # of a stop that was triggered and is not filled yet
    tries: int = 0  # how often that limit was raised

    def __post_init__(self) -> None:
        self.first = self.last = self.sold
        self._start(self.sold)

    def _start(self, price: Decimal) -> None:
        self.sold = self.low = price
        self.stop = self._above(price)
        self.high, self.limit, self.tries, self.is_open = None, None, 0, True

    def _above(self, price: Decimal) -> Decimal:
        return self._allowed(up(price * (1 + Decimal(str(self.spec.leg_stop_pct)) / HUNDRED), self.tick))

    def _allowed(self, price: Decimal) -> Decimal:
        return price if self.highest is None else min(price, self.highest - self.tick)

    def move_stop(self, to: Decimal) -> list[Event]:
        """A stop only ever moves down, towards less loss."""
        if not self.is_open or self.limit is not None or to >= self.stop:
            return []
        self.stop = to
        return [Event(STOP_MOVED, self.right, to, to)]

    def close(self) -> None:
        """Bought back for another reason than its stop: it stays out for the day."""
        self.is_open, self.done, self.limit = False, True, None

    def visit(self, price: Decimal, jump: bool, may_reenter: bool) -> list[Event]:
        """The leg sees its next price. `jump` says that nothing was traded on the way."""
        if price <= 0:
            raise ValueError("a price must be above 0")
        before, self.last = self.last, price
        if self.limit is not None:
            return self._chase(self.limit, price, jump)
        if self.is_open:
            return self._watch_stop(price, jump)
        if self.high is None or self.done:
            return []
        self.high = max(self.high, price)
        level = self.reentry_level()
        if not may_reenter or self.used >= self.spec.reentries or level is None or price > level:
            return []
        passed = not jump and before > level
        filled = down((level if passed else price) - self.fills.reentry_slippage, self.tick)
        self.used += 1
        self._start(filled)
        self.low = min(filled, price)
        events = [Event(REENTERED, self.right, filled, level, intrabar=not jump)]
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
            return down(self.high * (1 - Decimal(str(self.spec.reentry_drop_pct)) / HUNDRED), self.tick)
        return self.first if self.high > self.first else None

    def _watch_stop(self, price: Decimal, jump: bool) -> list[Event]:
        if price < self.stop:
            self.low = min(self.low, price)
            if self.spec.stop_from_low:
                self.stop = min(self.stop, self._above(self.low))
            return []
        limit = self._raised(self.stop, self.fills.stop_limit_pct)
        if jump and price > limit:
            self.limit = limit
            return []
        return self._bought(price if jump else self.stop, limit, price, jump)

    def _raised(self, price: Decimal, percent: Decimal) -> Decimal:
        """At least one step higher, unless the day's band ends there."""
        return self._allowed(up(price * (1 + percent / HUNDRED), self.tick))

    def _bought(self, at: Decimal, limit: Decimal | None, seen: Decimal, jump: bool) -> list[Event]:
        filled = up(at + self.fills.stop_slippage, self.tick)
        if limit is not None:
            filled = min(filled, limit)
        self.is_open, self.limit, self.high = False, None, max(self.stop, at, seen)
        return [Event(STOPPED, self.right, filled, self.stop, intrabar=not jump)]

    def _chase(self, limit: Decimal, price: Decimal, jump: bool) -> list[Event]:
        if price <= limit:  # it came down to the order that waits there, or opened below it
            return self._bought(price if jump else limit, limit, price, jump)
        if self.tries == self.fills.chase_tries:
            return self._bought(price, None, price, jump)
        self.tries += 1
        self.limit = raised = self._raised(limit, self.fills.chase_step_pct)
        out = [Event(CHASED, self.right, raised, self.stop)]
        return out if price > raised else out + self._bought(price, raised, price, jump)
