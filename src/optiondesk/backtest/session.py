"""One day of the straddle, minute by minute (PBI B-10, #33; STR-01): entry, stops, re-entries, day limits, square-off.

    session = Session(spec, fills, tick, quantity, charge)
    for start in minutes_of_the_day:                       # every one, also those without a price
        session.minute(start, {"CE": prices, "PE": prices})  # of the two options that were chosen at the entry time
    session.finish(last_minute)
    session.net, session.trades, session.log

What is decided on a price is filled at a later one: the first sale at the first price from `entry_time` on; the
square-off at the first price from `exit_time` on; a day limit, looked at when a minute is over, at the first price of
the next one. Only stops and re-entries happen inside a minute, because their orders wait at the exchange. A leg
without a price waits for one. A day limit counts what closing at that moment would leave
(#232): the fills and their charges, and for the open legs the price to buy them back with its charges. Money is in
whole paise, prices are rupees as Decimals on the exchange's price step.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from optiondesk.backtest.cycle import RIGHTS, Cycle, Prices
from optiondesk.backtest.leg import REENTERED, STOPPED, Event, down, up
from optiondesk.settings import Fills
from optiondesk.spec import Spec

SELL, BUY = "sell", "buy"
ENTRY, SQUARE_OFF, DAY_STOP, DAY_TARGET = "entry", "square-off", "day stop", "day target"
BY_HAND = "closed by you"
LAST_PRICE = "last price of the day"
STOPPED_BEFORE = "stopped by you before the entry time"
LATE, NO_ENTRY_PRICE = "started after the entry time", "no price of both options at the entry time"
Charge = Callable[[str, Decimal], int]  # side and price of the whole quantity: paise


@dataclass(frozen=True)
class Trade:
    at: datetime  # the start of the minute it happened in
    right: str
    side: str
    price: Decimal
    traded: Decimal  # the price in the market, before slippage
    level: Decimal | None  # the stop or re-entry level, if there was one
    reason: str
    charges: int
    source: str = ""  # whose price it was
    high: Decimal | None = None  # of a stop: the highest price of its minute
    quoted: bool = False  # filled at a recorded bid or ask


def paise(rupees: Decimal, quantity: int) -> int:
    amount = rupees * quantity * 100
    if amount != int(amount):
        raise ValueError(f"{rupees} rupees is not a price in whole paise")
    return int(amount)


class Session:
    def __init__(self, spec: Spec, fills: Fills, tick: Decimal, quantity: int, charge: Charge) -> None:
        self.spec, self.fills, self.tick, self.quantity, self.charge = spec, fills, tick, quantity, charge
        self.cycle: Cycle | None = None
        self.trades: list[Trade] = []
        self.log: list[tuple[datetime, Event]] = []  # stops that moved
        self.marks: dict[str, Decimal] = {}  # each option's last price
        self.asks: dict[str, Decimal | None] = {}  # and the ask that stood then, if it was recorded
        self.skipped = ""  # why nothing was sold
        self.closing = ""  # why everything is being closed
        self.over = False
        self.waited = 0  # minutes an order waited for a price
        self.unseen = 0  # minutes in which an option that was sold had no price, so its stop could not be seen
        self.by_hand: set[str] = set()  # options the owner closed: bought at the next price, not sold again that day
        self._seen_entry_time = False

    # --- what it earned, in paise

    @property
    def gross(self) -> int:
        return sum((1 if t.side == SELL else -1) * paise(t.price, self.quantity) for t in self.trades)

    @property
    def charges(self) -> int:
        return sum(t.charges for t in self.trades)

    @property
    def slippage(self) -> int:
        """What the fills were worse than the market, already in `gross`. A recorded bid can lie above the last trade."""
        return sum(paise(t.traded - t.price if t.side == SELL else t.price - t.traded, self.quantity)
                   for t in self.trades)

    @property
    def net(self) -> int:
        """After all charges, as if everything that is open were bought back now."""
        still = [self.asks.get(r) or self._to_close(self.marks[r]) for r in RIGHTS if self.is_open(r)]
        return self.gross - self.charges - sum(paise(p, self.quantity) + self.charge(BUY, p) for p in still)

    def _to_close(self, traded: Decimal) -> Decimal:
        """What buying back costs when this is the last price: the ask lies above it."""
        return up(traded + self.fills.market(traded), self.tick)

    def close_by_hand(self, rights: Iterable[str]) -> None:
        """The owner closes these options: bought back at the first price from the next minute on."""
        self.by_hand |= set(rights)
        if self.by_hand >= set(RIGHTS) and self.cycle is None:
            self.skip(STOPPED_BEFORE)

    def is_open(self, right: str) -> bool:
        return self.cycle is not None and self.cycle.legs[right].is_open

    # --- the day

    def minute(self, at: datetime, bars: Mapping[str, Prices | None]) -> None:
        """The minute that starts `at`. Minutes must come in order."""
        clock = at.time()
        if not self._seen_entry_time and clock > self.spec.entry_time:
            self.skip(LATE)
        self._seen_entry_time = self._seen_entry_time or clock <= self.spec.entry_time
        if self.over or clock < self.spec.entry_time:
            return
        if self.cycle is None:
            if clock >= self.spec.last_entry_time:
                return self.skip(NO_ENTRY_PRICE)
            call, put = (bars.get(r) for r in RIGHTS)
            if not call or not put:
                self.waited += 1
                if self.waited > self.fills.entry_wait_minutes:
                    self.skip(NO_ENTRY_PRICE)
                return
            self._enter(at, {"CE": call, "PE": put})
        elif clock >= self.spec.exit_time and not self.closing:
            self.closing = SQUARE_OFF
        elif self.by_hand >= set(RIGHTS) and not self.closing:
            self.closing = BY_HAND
        if self.closing:
            self._close(at, bars)
        else:
            self._close_one(at, bars)
            self.unseen += any(self.is_open(r) and not bars.get(r) for r in RIGHTS)
            self._walk(at, bars)
        self._mark(bars)

    def finish(self, at: datetime) -> None:
        """The day is over: a leg that never found a price to be closed at is closed at its last one."""
        for right in RIGHTS:
            if self.is_open(right):
                self._buy(at, right, self.marks[right], LAST_PRICE, "", None)
        if self.cycle is None and not self.skipped:
            self.skipped = NO_ENTRY_PRICE
        self.over = True

    def skip(self, why: str) -> None:
        if self.cycle is None and not self.over:
            self.skipped, self.over = why, True

    # --- its parts

    def _enter(self, at: datetime, bars: Mapping[str, Prices]) -> None:
        sold = {}
        for right in RIGHTS:
            traded, bid = bars[right].open, bars[right].bid
            sold[right] = bid or down(traded - self.fills.market(traded), self.tick)
            self._record(at, right, SELL, sold[right], traded, None, ENTRY, bars[right].source, quoted=bool(bid))
        self.cycle = Cycle(self.spec, self.fills, self.tick, sold)
        self.marks = {right: bars[right].open for right in RIGHTS}

    def _walk(self, at: datetime, bars: Mapping[str, Prices | None]) -> None:
        assert self.cycle

        def limit_reached() -> bool:
            self._mark(bars)
            net = self.net
            if self.spec.day_stop > 0 and net <= -round(self.spec.day_stop * 100):
                self.closing = DAY_STOP
            elif self.spec.day_target > 0 and net >= round(self.spec.day_target * 100):
                self.closing = DAY_TARGET
            return bool(self.closing)

        for event in self.cycle.minute(bars, at.time() < self.spec.last_entry_time, limit_reached):
            self._note(at, event, bars.get(event.right))
        self._end_if_flat()

    def _note(self, at: datetime, event: Event, bar: Prices | None) -> None:
        if event.kind in (STOPPED, REENTERED):
            side = BUY if event.kind == STOPPED else SELL
            self._record(at, event.right, side, event.price, event.traded, event.level, event.kind,
                         bar.source if bar else "", bar.high if bar and side == BUY else None)
        else:
            self.log.append((at, event))

    def _close(self, at: datetime, bars: Mapping[str, Prices | None]) -> None:
        """Buy back what is open at the minute's first price."""
        assert self.cycle
        for right in RIGHTS:
            leg, bar = self.cycle.legs[right], bars.get(right)
            if not leg.is_open:
                leg.close()
            elif not bar:
                self.waited += 1
            else:
                self._buy(at, right, bar.open, self.closing, bar.source, bar.ask)
        self._end_if_flat()

    def _close_one(self, at: datetime, bars: Mapping[str, Prices | None]) -> None:
        """Buy back the one option the owner closed; the other one goes on as before."""
        assert self.cycle
        for right in self.by_hand:
            bar = bars.get(right)
            if not self.is_open(right):
                self.cycle.legs[right].close()
            elif bar:
                self._buy(at, right, bar.open, BY_HAND, bar.source, bar.ask)

    def _end_if_flat(self) -> None:
        if self.closing and not any(map(self.is_open, RIGHTS)):
            self.over = True

    def _mark(self, bars: Mapping[str, Prices | None]) -> None:
        for right in RIGHTS:
            if bar := bars.get(right):
                self.marks[right], self.asks[right] = bar.close, bar.ask_end

    def _buy(self, at: datetime, right: str, traded: Decimal, reason: str, source: str, ask: Decimal | None) -> None:
        assert self.cycle
        self._record(at, right, BUY, ask or self._to_close(traded), traded, None, reason,
                     source, quoted=bool(ask))
        self.cycle.legs[right].close()

    def _record(self, at: datetime, right: str, side: str, price: Decimal, traded: Decimal, level: Decimal | None,
                reason: str, source: str, high: Decimal | None = None, quoted: bool = False) -> None:
        self.trades.append(Trade(at, right, side, price, traded, level, reason, self.charge(side, price), source, high,
                                 quoted))
