"""The straddle on the stored prices of one day after another (PBIs B-04, #27, and B-09, #32; BT-06, BT-08, DATA-10).

    test = Backtest(store, spec)
    for day in test.run(first, last): day.state, day.net, day.trades

Every minute of the options' hours is stepped through in order, also one without a price. The strike is the one
nearest to the last index price known at the entry time; the session is then given nothing but the bars of the minute
it is in. Expiry, lot, price step, order size, hours and charges are those of the day, from the dated tables. The same
prices, spec and settings always give the same result, to the byte.

Only days whose prices were checked are used (`prices.coverage`). A missing day is left alone. So is a day on which the
check found something wrong with the index or with its own two options before they were closed, and one
on which an option it had sold had no price for more than a few minutes; a thin day with neither is used.
Every day that is left alone is listed with its reason. There are no estimated prices. The day filters (`filters`) see
what was known at the entry time and the closing prices of the trading day before.
"""
from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from optiondesk import calendar as trading_calendar
from optiondesk import events, rules, settings
from optiondesk.backtest.cycle import RIGHTS, Prices
from optiondesk.backtest.filters import Morning, refusal
from optiondesk.backtest.session import LATE, STOPPED_BEFORE, Session, Trade
from optiondesk.calendar import Calendar
from optiondesk.charges import Order, order_charges
from optiondesk.contracts import at_the_money, atm_strike_step, lot_size, order_sizes, price_step
from optiondesk.expiries import expiries
from optiondesk.prices import coverage
from optiondesk.prices.store import BAR, INDIA, Bar, Instrument, Quote, Store
from optiondesk.rules import RuleMissing, Rules
from optiondesk.settings import Fills
from optiondesk.spec import Spec

SEGMENT = "NFO"
HORIZON = 45  # days in which the nearest expiry falls, also with min_dte
VIX = "INDIAVIX"
LATE_OPENING = 5  # minutes: the recordings often lack the first one, and the index is still near its opening price then
OLD_INDEX = 5  # minutes before the entry time: with an older index price the strike would be a guess
LATE_NOTICE = timedelta(minutes=10)  # these are noticed only once the prices are far apart; they went wrong before that
NOTICED_LATE = frozenset({"parity", "index_apart"})
LATE_CLOSE = 2  # minutes that may be missing at the end of the day before
TRADED, LEFT = "traded", "left"  # a day on which the strategy sold, and one it left alone
BEFORE, OPEN = "before", "open"  # only of a day that is still going on (`follow`): nothing is decided yet; it has sold
Date = date


@dataclass(frozen=True)
class ByHand:
    """The owner closed these options of a paper session."""
    at: datetime
    rights: tuple[str, ...]


@dataclass(frozen=True)
class Move:
    """A stop that moved."""
    at: datetime
    right: str
    kind: str
    price: Decimal


@dataclass(frozen=True)
class Day:
    date: Date
    state: str
    reason: str = ""  # why it was left
    filtered: bool = False  # it was left because of a day filter, not for want of prices or rules
    expiry: Date | None = None
    strike: int | None = None
    index: Decimal | None = None  # the index price the strike comes from
    quantity: int = 0  # units of each option
    trades: tuple[Trade, ...] = ()
    moves: tuple[Move, ...] = ()
    gross: int = 0  # paise, slippage included
    charges: int = 0
    slippage: int = 0
    net: int = 0
    waited: int = 0  # minutes an order had no price to be filled at
    unseen: int = 0  # minutes in which an option that was sold had no price, so its stop could not be seen
    both_crossed: int = 0  # minutes in which both legs were bought or sold: which came first is a guess
    only_touched: int = 0  # re-entries that only the minute's low shows
    sources: dict[str, int] = field(default_factory=dict)  # minutes of the two options from each source
    vix: Decimal | None = None  # India VIX at the entry time
    gap: Decimal | None = None  # percent the index opened away from the close before
    events: tuple[str, ...] = ()  # scheduled that day

    def as_json(self) -> dict[str, Any]:
        def plain(value: Any) -> Any:
            if isinstance(value, datetime):
                return f"{value:%H:%M}"
            if isinstance(value, Trade | Move):
                return {k: plain(v) for k, v in vars(value).items()}
            if isinstance(value, tuple):
                return [plain(v) for v in value]
            return str(value) if isinstance(value, date | Decimal) else value

        return {k: plain(v) for k, v in vars(self).items()}

    @classmethod
    def from_json(cls, values: dict[str, Any]) -> Day:
        """The day that `as_json` wrote."""
        day = date.fromisoformat(values["date"])

        def at(clock: str) -> datetime:
            return datetime.combine(day, time.fromisoformat(clock), INDIA)

        def money(text: str | None) -> Decimal | None:
            return None if text is None else Decimal(text)

        trades = tuple(Trade(at(t["at"]), t["right"], t["side"], Decimal(t["price"]), Decimal(t["traded"]),
                             money(t["level"]), t["reason"], t["charges"], t["source"], money(t["high"]), t.get("quoted", False))
                       for t in values["trades"])
        moves = tuple(Move(at(m["at"]), m["right"], m["kind"], Decimal(m["price"])) for m in values["moves"])
        read: dict[str, Any] = values | {name: money(values[name]) for name in ("index", "vix", "gap")}
        read |= {"date": day, "trades": trades, "moves": moves, "events": tuple(values["events"]),
                 "expiry": values["expiry"] and date.fromisoformat(values["expiry"])}
        return cls(**read)


def as_text(days: Sequence[Day]) -> str:
    return "".join(json.dumps(d.as_json(), sort_keys=True) + "\n" for d in days)


class Backtest:
    def __init__(self, store: Store, spec: Spec, *, fills: Fills | None = None, table: Rules | None = None,
                 days: Calendar | None = None, sources: Sequence[str] | None = None) -> None:
        self.store, self.spec, self.sources = store, spec, sources
        self.fills = fills or settings.fills()
        self.table, self.days = table or rules.current(), days or trading_calendar.current()
        self._closes: dict[tuple[str, date], Decimal | None] = {}

    def run(self, first: date, last: date) -> Iterator[Day]:
        """Every trading day; raises RuleMissing when the calendar does not reach that far."""
        for day in self.trading_days(first, last):
            yield self.day(day)

    def trading_days(self, first: date, last: date) -> list[date]:
        every = (first + timedelta(days=n) for n in range((last - first).days + 1))
        return [day for day in every if self.days.is_trading(self._exchange(day), day)]

    def day(self, day: date) -> Day:
        return self._safely(day, None)[0]

    def follow(self, day: date, now: datetime, *, since: datetime | None = None, by_hand: Sequence[ByHand] = ()
               ) -> tuple[Day, Session | None]:
        """The same day as far as its prices are known at `now`, with the session as it stands: how a paper session
        looks at the day it is in. Its prices were not checked yet, so nothing is left out for them. `since` is when
        it was started. Asked again later with the same prices, all it did before stays the same."""
        return self._safely(day, now, since, by_hand)

    # --- its parts

    def _exchange(self, day: date) -> str:
        return str(self.table.get("index_exchange", self.spec.underlying, on=day))

    def _safely(self, day: date, now: datetime | None, since: datetime | None = None, by_hand: Sequence[ByHand] = ()
                ) -> tuple[Day, Session | None]:
        try:
            return self._day(day, now, since, by_hand)
        except RuleMissing as e:
            return Day(day, LEFT, f"a market rule is not known: {e.name}"), None

    def _day(self, day: date, now: datetime | None, since: datetime | None, by_hand: Sequence[ByHand]
             ) -> tuple[Day, Session | None]:
        spec, exchange, name = self.spec, self._exchange(day), self.spec.underlying

        def left(why: str, filtered: bool = False, **known: Any) -> tuple[Day, None]:
            return Day(day, LEFT, why, filtered, **known), None

        horizon = min(HORIZON, (self.days.covered(exchange)[1] - day).days)
        expiry = next((e.date for e in expiries(name, on=day, horizon_days=horizon, table=self.table, days=self.days)
                       if (e.date - day).days >= spec.min_dte), None)
        if expiry is None:
            return left("no expiry is known")
        stop = self.days.contract_close(exchange, expiry, day)
        minutes = [m for start, end in self.days.session(exchange, "FO", day).windows
                   for m in _minutes(day, start, min(end, stop))]
        checked = coverage.one_day(self.store, name, day) if now is None else None
        if checked and checked.state == coverage.MISSING:
            return left(f"its prices are {_why(checked)}", expiry=expiry)
        entry = datetime.combine(day, spec.entry_time, INDIA)
        if entry not in minutes:
            return left("these options were not traded at the entry time", expiry=expiry)
        if since and since > entry:
            return left(LATE, expiry=expiry)
        if {right for order in by_hand if order.at <= entry for right in order.rights} >= set(RIGHTS):
            return left(STOPPED_BEFORE, expiry=expiry)
        if now and now < entry + BAR:
            return Day(day, BEFORE, expiry=expiry), None

        morning = self._morning(day, exchange, minutes[0], entry)
        seen: dict[str, Any] = {"vix": morning.vix, "events": morning.events or (), "expiry": expiry,
                                "gap": None if morning.gap is None else round(morning.gap, 2)}
        no = refusal(spec, morning)
        if no:
            return left(no.why, no.measured, **seen)
        index = self._index(name, day, minutes[0], entry)
        if index is None:
            return left("no index price before the entry time", **seen)
        if entry - index.start > BAR * OLD_INDEX:
            return left(f"the last index price before the entry time is of {index.start:%H:%M}", **seen)
        strike = at_the_money(index.close, atm_strike_step(name, on=day, table=self.table))
        tick = price_step(SEGMENT, on=day, table=self.table)
        quantity = spec.lots * lot_size(name, expiry=expiry, on=day, table=self.table)
        pair = {right: Instrument("options", name, expiry, strike, right) for right in RIGHTS}
        legs = {right: self._bars(pair[right], day, now) for right in RIGHTS}
        wrong = _wrong(checked, f"{name} {expiry}", strike, spec.exit_time) if checked else ""
        if wrong:
            return left(wrong, strike=strike, **seen)
        quotes = {right: self.store.quotes(pair[right], day, as_of=now) for right in RIGHTS}
        prices = {right: {at: _prices(bar, tick, quotes[right].get(at)) for at, bar in bars.items()}
                  for right, bars in legs.items()}

        session = Session(spec, self.fills, tick, quantity, self._charge(day, quantity))
        known = [m for m in minutes if now is None or m + BAR <= now]
        orders = sorted(by_hand, key=lambda order: order.at)
        for m in known:
            while orders and orders[0].at <= m:  # the first price after it is this minute's
                session.close_by_hand(orders.pop(0).rights)
            session.minute(m, {right: prices[right].get(m) for right in RIGHTS})
        if len(known) == len(minutes):
            session.finish(minutes[-1])
        if now is None and session.unseen > self.fills.most_unseen_minutes:
            return left(f"no price of an option it had sold for {session.unseen} minutes", strike=strike,
                        unseen=session.unseen, **seen)
        if checked and session.trades:  # a position that waited for a price is closed after the exit time
            wrong = _wrong(checked, f"{name} {expiry}", strike, session.trades[-1].at.time())
            if wrong:
                return left(wrong, strike=strike, **seen)
        used = Counter(bars[m].source for bars in legs.values() for m in known if m in bars)
        cycle = session.cycle
        state = (TRADED if session.over else OPEN) if cycle else LEFT if session.over else BEFORE
        return Day(day, state, session.skipped, strike=strike, index=_rupees(index.close), quantity=quantity,
                   trades=tuple(session.trades),
                   moves=tuple(Move(at, e.right, e.kind, e.price) for at, e in session.log),
                   gross=session.gross, charges=session.charges, slippage=session.slippage, net=session.net,
                   waited=session.waited, unseen=session.unseen, both_crossed=cycle.both_crossed if cycle else 0,
                   only_touched=cycle.only_touched if cycle else 0, sources=dict(sorted(used.items())), **seen), session

    def lacks(self, day: date) -> list[str]:
        """The closing prices of the trading day before that the day filters need and that are not known."""
        spec, before = self.spec, self.days.previous_trading_day(self._exchange(day), day)
        needed = [(spec.max_gap_pct > 0, spec.underlying, spec.underlying), (spec.vix_jump_pct > 0, VIX, "India VIX")]
        return [words for needs, name, words in needed if needs and self._close(name, before) is None]

    def _index(self, name: str, day: date, opening: datetime, now: datetime | None = None, first: bool = False
               ) -> Bar | None:
        """The last (or first) bar of an index since the opening, of those known at `now`."""
        bars = self.store.read(Instrument("index", name), day, day, as_of=now, sources=self.sources).bars
        return next((b for b in (bars if first else reversed(bars)) if b.start >= opening and b.low > 0), None)

    def _morning(self, day: date, exchange: str, opening: datetime, entry: datetime) -> Morning:
        name, spec = self.spec.underlying, self.spec
        first = self._index(name, day, opening, entry, first=True)
        vix = self._index(VIX, day, opening, entry)
        try:
            scheduled = tuple(e.title for e in events.on(day))
        except events.NotCovered:
            scheduled = None
        before = self.days.previous_trading_day(exchange, day) if spec.max_gap_pct or spec.vix_jump_pct else None
        return Morning(_rupees(vix.close) if vix else None, self._close(VIX, before) if before else None,
                       _rupees(first.open) if first and first.start - opening <= BAR * LATE_OPENING else None,
                       self._close(name, before) if before else None, scheduled)

    def _close(self, name: str, day: date) -> Decimal | None:
        """The last price of that day; when the exchange's closing value was stored too, that one. None when the day
        is missing or its prices stop before the close."""
        if (name, day) not in self._closes:
            try:
                close = self.days.session(self._exchange(day), "CM", day).close
            except RuleMissing:  # a special session of which only the options' hours are known
                close = self.days.session(self._exchange(day), "FO", day).close
            last = self._index(name, day, datetime.combine(day, time(0), INDIA))
            whole = coverage.one_day(self.store, self.spec.underlying, day).state != coverage.MISSING
            ended = last and last.known_at >= datetime.combine(day, close, INDIA) - BAR * LATE_CLOSE
            self._closes[name, day] = _rupees(last.close) if last and ended and whole else None
        return self._closes[name, day]

    def _bars(self, instrument: Instrument, day: date, now: datetime | None) -> dict[datetime, Bar]:
        """By minute; a bar in which nobody traded (volume 0) holds an old price, and one of 0 no price at all."""
        bars = self.store.read(instrument, day, day, as_of=now, sources=self.sources).bars
        return {b.start: b for b in bars if b.volume != 0 and b.low > 0}

    def _charge(self, day: date, quantity: int) -> Any:
        orders = order_sizes(self.spec.underlying, quantity, quantity // self.spec.lots, on=day, table=self.table)

        def charge(side: str, price: Decimal) -> int:
            return sum(order_charges(Order(SEGMENT, side, day, ((price, size),)), self.table).total for size in orders)

        return charge


def _why(checked: coverage.Day) -> str:
    known = {"no_report": "not here, or not checked", "not_known": "of a day whose trading hours are not known"}
    return known.get(checked.reasons[0], f"missing: {', '.join(coverage.in_words(checked))}")


def _wrong(checked: coverage.Day, contract: str, strike: int, until: time) -> str:
    """What the quality check found wrong with the index or with these two options; other strikes do not matter, nor
    does what is first seen after `until`, when nothing is held any more (#211), or LATE_NOTICE after it."""
    end = datetime.combine(checked.date, until)
    for issue in (checked.report or {}).get("issues", []):
        name = issue["instrument"]
        ours = name.startswith((f"{contract} {strike} ", f"{contract} options")) or not any(c.isdigit() for c in name)
        if (issue["label"] == "fault" and issue["kind"] in coverage.WRONG and ours
                and datetime.fromisoformat(issue["example"]) <= end + LATE_NOTICE * (issue["kind"] in NOTICED_LATE)
                and not name.startswith("INDIAVIX") and " futures" not in name):
            what = ("the call and the put do" if name.endswith("CE and PE") else "the call does" if name.endswith("CE")
                    else "the put does" if name.endswith("PE") else "an option price does" if "options" in name
                    else "the index does")
            return f"{what} not look right at {issue['example'][11:]}"
    return ""


def _minutes(day: date, start: Any, end: Any) -> list[datetime]:
    first, last = datetime.combine(day, start, INDIA), datetime.combine(day, end, INDIA)
    return [first + BAR * n for n in range(int((last - first) / BAR))]


def _rupees(price: float) -> Decimal:
    return Decimal(str(price)).quantize(Decimal("0.01"))


def _prices(bar: Bar, tick: Decimal, quote: Quote | None = None) -> Prices:
    """On the price step; a stored price that is off it goes to the nearest one, but never to nothing."""
    def near(price: float) -> Decimal:
        return max((Decimal(str(price)) / tick).to_integral_value(), Decimal(1)) * tick

    bid, ask, end = (None if price is None else near(price) for price in (
        (quote.bid, quote.ask, quote.ask_end) if quote else (None, None, None)))
    return Prices(near(bar.open), near(bar.high), near(bar.low), near(bar.close), bar.source, bid, ask, end)
