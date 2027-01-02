"""A second, plain calculation of a straddle day (PBI B-16, #39; BT-13), to find faults of the engine.

    differences(store, spec, fills, days)        # a sample of the traded days, drawn with a fixed seed

It is written from docs/STRATEGY.md and the notes of the backlog cards, and shares no rule with `leg`, `cycle`,
`session` or `engine`: it finds the expiry among the stored files and the strike from the index, counts in price steps
and walks them one by one, first price to last, so there is no reasoning about levels that lie between two prices. It
is slow. Lot, price step, hours and charges come from the same dated tables; those have checks of their own.
"""
from __future__ import annotations

import math
import random
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction

from optiondesk import calendar, rules
from optiondesk.backtest.engine import SEGMENT, TRADED, Day
from optiondesk.charges import Order, order_charges
from optiondesk.contracts import atm_strike_step, freeze_qty, lot_size, price_step
from optiondesk.prices.store import Bar, Instrument, Store
from optiondesk.settings import Fills
from optiondesk.spec import Spec

SAMPLE, SEED = 20, 42
TOLERANCE = 100  # paise of a leg's result
Deal = tuple[str, str, str, int]  # minute, right, side, price in steps


@dataclass
class Side:
    """One option of the pair."""
    first: int = 0
    sold: int = 0
    held: bool = False
    stop: int = 0
    low: int = 0
    peak: int = 0  # since it was bought back
    again: int = 0  # times sold again
    price: int = 0


@dataclass(frozen=True)
class Difference:
    day: str
    what: str  # expiry, strike, units, CE or PE (paise before charges), or net (paise after them)
    engine: str
    plain: str
    trades: str = ""


def differences(store: Store, spec: Spec, fills: Fills, days: Sequence[Day], sources: Sequence[str] | None = None,
                count: int = SAMPLE) -> tuple[int, list[Difference]]:
    """(days looked at, what differs; amounts by more than a rupee)."""
    traded = [d for d in days if d.state == TRADED]
    chosen = sorted(random.Random(SEED).sample(traded, min(count, len(traded))), key=lambda d: d.date)
    return len(chosen), [found for day in chosen for found in _compare(store, spec, fills, day, sources)]


def _compare(store: Store, spec: Spec, fills: Fills, day: Day, sources: Sequence[str] | None) -> list[Difference]:
    expiry = plain_expiry(store, spec, day.date)
    units = spec.lots * lot_size(spec.underlying, expiry=expiry, on=day.date)
    contract = [("expiry", day.expiry, expiry), ("strike", day.strike, plain_strike(store, spec, day, sources)),
                ("units", day.quantity, units)]
    out = [Difference(str(day.date), what, str(a), str(b)) for what, a, b in contract if a != b]
    if out:
        return out  # other contracts: every trade differs then
    step, net, deals = Fraction(price_step(SEGMENT, on=day.date)), 0, plain_day(store, spec, fills, day, sources)
    for right in ("CE", "PE"):
        engine = sum((1 if t.side == "sell" else -1) * int(t.price * 100) for t in day.trades if t.right == right)
        plain = sum((1 if side == "sell" else -1) * int(price * step * 100) for _, r, side, price in deals
                    if r == right)
        net += plain * units
        if abs(engine - plain) * units > TOLERANCE:
            told = " ".join(f"{at} {side} {float(price * step):.2f}" for at, r, side, price in deals if r == right)
            out.append(Difference(str(day.date), right, str(engine * units), str(plain * units), told))
    net -= sum(_charges(spec, day, side, price) for _, _, side, price in deals)
    if abs(net - day.net) > TOLERANCE:
        out.append(Difference(str(day.date), "net", str(day.net), str(net)))
    return out


def _charges(spec: Spec, day: Day, side: str, price: int) -> int:
    """Paise for one sale or purchase, in as many orders as the exchange's limit asks for."""
    lot, tick = day.quantity // spec.lots, price_step(SEGMENT, on=day.date)
    most = freeze_qty(spec.underlying, on=day.date) // lot * lot
    return sum(order_charges(Order(SEGMENT, side, day.date, ((price * tick, min(most, day.quantity - n)),))).total
               for n in range(0, day.quantity, most))


def plain_expiry(store: Store, spec: Spec, day: date) -> date:
    """The nearest expiry that has a file that day, `min_dte` days away or more."""
    names = {p.name.split(".")[0] for p in store.files("options", spec.underlying, day, day)}
    return min(d for d in map(date.fromisoformat, names) if (d - day).days >= spec.min_dte)


def plain_strike(store: Store, spec: Spec, day: Day, sources: Sequence[str] | None = None) -> int:
    """The strike nearest to the last index price whose minute was over at the entry time; the higher of two."""
    before = f"{spec.entry_time:%H:%M}"
    bars = store.read(Instrument("index", spec.underlying), day.date, day.date, sources=sources).bars
    opening = _clock(spec, day)[0]
    index = [b.close for b in bars if opening <= f"{b.start:%H:%M}" < before and b.close > 0][-1]
    step = atm_strike_step(spec.underlying, on=day.date)
    return min(range(0, round(index * 2), step), key=lambda strike: (abs(strike - index), -strike))


def plain_day(store: Store, spec: Spec, fills: Fills, day: Day, sources: Sequence[str] | None = None) -> list[Deal]:
    """What the strategy bought and sold, from the stored bars of the day's two options."""
    step = Fraction(price_step(SEGMENT, on=day.date))

    def steps(price: float) -> int:
        return max(1, round(Fraction(str(price)) / step))  # a price between nothing and half a step is one step

    bars: dict[str, dict[str, Bar]] = {}
    for right in ("CE", "PE"):
        found = store.read(Instrument("options", spec.underlying, day.expiry, day.strike, right), day.date, day.date,
                           sources=sources).bars
        bars[right] = {f"{b.start:%H:%M}": b for b in found if b.volume != 0 and b.low > 0}
    quotes = {right: {f"{at:%H:%M}": quote for at, quote in store.quotes(Instrument(
        "options", spec.underlying, day.expiry, day.strike, right), day.date).items()} for right in bars}

    def asked(at: str, right: str, traded: int) -> int:
        """Steps that buying back costs at the beginning of this minute."""
        quote = quotes[right].get(at)
        return steps(quote.ask) if quote and quote.ask else traded + market(traded)

    stop_worse = math.ceil(Fraction(fills.stop_slippage) / step)
    table = fills.market_slippage if isinstance(fills.market_slippage, tuple) else (
        (Decimal(0), fills.market_slippage),)

    def market(price: int) -> int:
        """Steps between the traded price and the one an ordinary order gets."""
        rupees = table[-1][1]
        for upto, worse in reversed(table):
            if price * step <= Fraction(upto):
                rupees = worse
        return math.ceil(Fraction(rupees) / step)

    enter, leave, late = (f"{t:%H:%M}" for t in (spec.entry_time, spec.exit_time, spec.last_entry_time))
    percent = {name: Fraction(str(value)) / 100 for name, value in (
        ("stop", spec.leg_stop_pct), ("drop", spec.reentry_drop_pct), ("limit", fills.stop_limit_pct))}
    legs = {"CE": Side(), "PE": Side()}
    deals: list[Deal] = []
    seen: dict[str, str] = {}  # the minute of each option's last price
    entered, closing = False, False

    def deal(at: str, right: str, side: str, price: int) -> None:
        deals.append((at, right, side, price))

    def sell(at: str, right: str, price: int, seen: int) -> None:
        leg = legs[right]
        leg.sold, leg.held, leg.low = price, True, min(price, seen)
        leg.stop = math.ceil((leg.low if spec.stop_from_low else price) * (1 + percent["stop"]))
        deal(at, right, "sell", price)

    def cover(at: str, right: str, price: int, peak: int) -> None:
        legs[right].held, legs[right].peak = False, peak
        deal(at, right, "buy", price)

    def held(at: str, right: str, now: int, jumped: bool) -> bool:
        """One step of a leg that is sold; True if it was bought."""
        leg = legs[right]
        if now >= leg.stop:
            most = math.ceil(leg.stop * (1 + percent["limit"]))
            cover(at, right, now + stop_worse if jumped else min(now + stop_worse, most), now)
        else:
            leg.low = min(leg.low, now)
            if spec.stop_from_low:
                leg.stop = min(leg.stop, math.ceil(leg.low * (1 + percent["stop"])))
        return not leg.held

    def out(at: str, right: str, now: int) -> None:
        """One step of a leg that was bought back."""
        leg = legs[right]
        leg.peak = max(leg.peak, now)
        level = math.floor(leg.peak * (1 - percent["drop"])) if percent["drop"] else leg.first
        if (percent["drop"] or leg.peak > leg.first) and now <= level and at < late and leg.again < spec.reentries:
            leg.again += 1
            sell(at, right, max(1, now - market(now)), now)
            if now >= leg.stop:  # sold so far below the market that it is past the stop already
                cover(at, right, now + stop_worse, now)

    def result() -> Fraction:
        """Rupees after charges if the open legs were bought back now."""
        total = Fraction(0)
        for _, _, side, price in deals:
            total += (1 if side == "sell" else -1) * price * step * day.quantity
            total -= Fraction(_charges(spec, day, side, price), 100)
        for right, leg in legs.items():
            if leg.held:
                last = quotes[right].get(seen.get(right, ""))
                price = steps(last.ask_end) if last and last.ask_end else leg.price + market(leg.price)
                total -= price * step * day.quantity + Fraction(_charges(spec, day, "buy", price), 100)
        return total

    for at in _clock(spec, day):
        now = {right: bars[right].get(at) for right in legs}
        if not entered:
            if at < enter or not all(now.values()):
                continue
            entered = True
            for right, bar in now.items():
                assert bar
                quote = quotes[right].get(at)
                legs[right].first = steps(quote.bid) if quote and quote.bid else max(
                    1, steps(bar.open) - market(steps(bar.open)))
                sell(at, right, legs[right].first, steps(bar.open))
                legs[right].low = legs[right].sold
        elif at >= leave:
            closing = True
        walks = {right: list(_walk(*(steps(p) for p in (bar.open, bar.high, bar.low, bar.close))))
                 for right, bar in now.items() if bar}
        if closing:
            for right, walk in walks.items():
                if legs[right].held:
                    cover(at, right, asked(at, right, walk[0][0][0]), 0)
            if not any(leg.held for leg in legs.values()):
                break
            continue
        follow: set[str] = set()
        for n in range(4):
            sold = [right for right in walks if legs[right].held]
            for right in sold:
                for i, (price, jumped) in enumerate(walks[right][n]):
                    legs[right].price = price
                    if held(at, right, price, jumped):
                        other = "PE" if right == "CE" else "CE"
                        follow = (follow - {right}) | ({other} if legs[other].held else set())
                        legs[right].peak = max(legs[right].peak, *(p for p, _ in walks[right][n][i:]))
                        break
            if n == 3:
                for right, walk in walks.items():
                    legs[right].price, seen[right] = walk[3][-1][0], at
                if spec.day_stop and result() <= -Fraction(str(spec.day_stop)) or (
                        spec.day_target and result() >= Fraction(str(spec.day_target))):
                    closing = True
                    break
            for right in walks:
                if right not in sold:
                    for price, jumped in walks[right][n]:
                        if legs[right].held:
                            held(at, right, price, jumped)
                        else:
                            out(at, right, price)
                    legs[right].price = walks[right][n][-1][0]
        if spec.trail_to_cost:
            for right in follow:
                if legs[right].held:
                    legs[right].stop = min(legs[right].stop, legs[right].sold)
    for right, leg in legs.items():
        if leg.held:
            closing_price = [bars[right][m].close for m in _clock(spec, day) if m in bars[right]][-1]
            cover(_clock(spec, day)[-1], right, steps(closing_price) + market(steps(closing_price)), 0)
    return deals


def _walk(open_: int, high: int, low: int, close: int) -> Iterator[list[tuple[int, bool]]]:
    """The way to each of the minute's four prices, step by step: (price, whether it jumped there)."""
    yield [(open_, True)]
    at = open_
    for goal in (*((high, low) if high - open_ <= open_ - low else (low, high)), close):
        way = range(at + 1, goal + 1) if goal > at else range(at - 1, goal - 1, -1)
        yield [(p, False) for p in way] or [(goal, False)]
        at = goal


def _clock(spec: Spec, day: Day) -> list[str]:
    """The minutes in which the day's options could be traded."""
    assert day.expiry
    exchange, out = str(rules.current().get("index_exchange", spec.underlying, on=day.date)), []
    stop = calendar.contract_close(exchange, day.expiry, day.date)
    for start, end in calendar.session(exchange, "FO", day.date).windows:
        at = datetime.combine(day.date, start)
        while at < datetime.combine(day.date, min(end, stop)):
            out.append(f"{at:%H:%M}")
            at += timedelta(minutes=1)
    return out
