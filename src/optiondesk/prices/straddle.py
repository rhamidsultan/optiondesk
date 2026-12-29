"""What the call and the put of one strike were worth through a day (PBI F-20, #193; BT-01).

    p = pair(store, "NIFTY", day, time(9, 20), time(15, 15))
    p.strike, p.sold, p.bought, p.minutes

Nothing later than the chosen time decides anything: the strike is the one nearest to the last index close known then,
and a leg is sold at the first price of the minute that begins at that time. A price that is not there stays None, and
so does the price of a minute in which nobody traded the option (volume 0): it would be an old one.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from optiondesk import calendar as trading_calendar
from optiondesk import rules
from optiondesk.calendar import Calendar
from optiondesk.charges import Order, order_charges
from optiondesk.contracts import at_the_money, atm_strike_step, lot_size
from optiondesk.expiries import expiries
from optiondesk.prices.store import BAR, INDIA, Bar, Instrument, Store
from optiondesk.rules import Rules

SEGMENT = "NFO"
RIGHTS = ("CE", "PE")
HORIZON = 45  # days in which two expiries fall, weekly or not


class CannotDraw(ValueError):
    """The question has no answer; the message is for the person who asked."""


class MarketClosed(CannotDraw):
    """That day nobody could trade."""


@dataclass(frozen=True)
class Minute:
    at: datetime  # when these prices were known: the end of their minute
    call: float | None
    put: float | None
    index: float | None

    @property
    def both(self) -> float | None:
        return None if self.call is None or self.put is None else round(self.call + self.put, 2)


@dataclass(frozen=True)
class Trade:
    at: datetime
    call: float
    put: float

    @property
    def both(self) -> float:
        return round(self.call + self.put, 2)


@dataclass(frozen=True)
class Pair:
    day: date
    expiry: date
    strike: int
    money: int | None  # the strike at the money at the chosen time; None = no index price was known yet
    lot: int
    entry: datetime
    exit: datetime
    index: float | None  # the last index close known at entry
    index_at: datetime | None  # and since when it was known
    frozen: time | None  # from then on the index stands still, while its options trade on
    minutes: list[Minute]
    sold: Trade | None  # None = a leg has no price in that minute
    bought: Trade | None  # None also when no minute is left after the sale
    expiries: list[date]  # the two nearest
    sources: Counter[str] = field(default_factory=Counter)  # minutes of the two options from each source

    @property
    def gross(self) -> int | None:
        """Paise one lot made (or lost) without stops and before charges."""
        if not self.sold or not self.bought:
            return None
        return round((Decimal(str(self.sold.both)) - Decimal(str(self.bought.both))) * self.lot * 100)

    def charges(self, table: Rules | None = None) -> int | None:
        """Paise for the four orders."""
        if not self.sold or not self.bought:
            return None
        orders = [(side, price) for side, trade in (("sell", self.sold), ("buy", self.bought))
                  for price in (trade.call, trade.put)]
        return sum(order_charges(Order(SEGMENT, side, self.day, ((Decimal(str(price)), self.lot),)), table).total
                   for side, price in orders)

    @property
    def unseen(self) -> int:
        """Minutes between sale and purchase in which one of the two has no price."""
        return sum(m.both is None for m in self.minutes if self.entry < m.at <= self.exit)

    def extremes(self) -> tuple[Minute, Minute] | None:
        """The minutes between sale and purchase in which the pair closed lowest and highest; the first, if several."""
        held = [m for m in self.minutes if self.entry < m.at <= self.exit and m.both is not None]
        if not held or not self.sold:
            return None
        return min(held, key=lambda m: m.both or 0), max(held, key=lambda m: m.both or 0)


def pair(store: Store, underlying: str, day: date, entry: time, leave: time, *, expiry: date | None = None,
         strike: int | None = None, table: Rules | None = None, days: Calendar | None = None) -> Pair:
    table, days = table or rules.current(), days or trading_calendar.current()
    exchange = str(table.get("index_exchange", underlying, on=day))
    if not days.is_trading(exchange, day):
        raise MarketClosed("The market was closed that day.")
    horizon = min(HORIZON, (days.covered(exchange)[1] - day).days)
    near = [e.date for e in expiries(underlying, on=day, horizon_days=horizon, table=table, days=days)[:2]]
    expiry = expiry or near[0]
    if expiry not in near:
        raise CannotDraw(f"Only the two nearest expiries can be shown: {' and '.join(map(_day, near))}.")
    windows = days.session(exchange, "FO", day).windows
    stop = days.contract_close(exchange, expiry, day)
    minutes = [m for start, end in windows for m in _minutes(day, start, min(end, stop))]
    opens, sold_at = minutes[0], datetime.combine(day, entry, INDIA)
    if sold_at not in minutes:
        hours = " and ".join(f"{a:%H:%M} to {min(b, stop):%H:%M}" for a, b in windows)
        raise CannotDraw(f"These options traded from {hours} that day.")
    bought_at = datetime.combine(day, leave, INDIA)
    if bought_at not in minutes or bought_at <= sold_at:
        bought_at = minutes[-1]  # the last minute it can still be traded in

    index = {b.start: b for b in store.read(Instrument("index", underlying), day, day).bars if b.start >= opens}
    known = [b for b in index.values() if b.known_at <= sold_at]
    step = atm_strike_step(underlying, on=day, table=table)
    money = at_the_money(known[-1].close, step) if known else None
    if strike is None:
        if money is None:
            raise CannotDraw("There is no index price before that time, so the strike at the money is not known.")
        strike = money
    legs = [{b.start: b for b in store.read(Instrument("options", underlying, expiry, strike, r), day, day).bars
             if b.volume != 0} for r in RIGHTS]
    call, put = legs

    def close(bars: dict[datetime, Bar], start: datetime) -> float | None:
        return bars[start].close if start in bars else None

    def trade(at: datetime) -> Trade | None:
        return Trade(at, call[at].open, put[at].open) if at in call and at in put else None

    frozen = days.session(exchange, "CM", day).index_frozen_from
    lot = lot_size(underlying, expiry=expiry, on=day, table=table)
    return Pair(day, expiry, strike, money, lot, sold_at, bought_at, known[-1].close if known else None,
                known[-1].known_at if known else None, frozen if frozen and frozen < minutes[-1].time() else None,
                [Minute(m + BAR, close(call, m), close(put, m), close(index, m)) for m in minutes],
                trade(sold_at), trade(bought_at) if bought_at > sold_at else None, near,
                Counter(b.source for bars in legs for m, b in bars.items() if m in minutes))


def _day(day: date) -> str:
    return f"{day:%a} {day.day} {day:%b}"


def _minutes(day: date, start: time, end: time) -> list[datetime]:
    first, last = datetime.combine(day, start, INDIA), datetime.combine(day, end, INDIA)
    return [first + timedelta(minutes=n) for n in range(int((last - first) / BAR))]
