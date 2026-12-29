"""A second, plain calculation of a straddle day (PBI B-16, #39; BT-13), to find faults of the engine.

    differences(store, spec, fills, days)        # a sample of the traded days, drawn with a fixed seed

It is written from docs/STRATEGY.md and the notes of the backlog cards, and shares no rule with `leg`, `cycle`,
`session` or `engine`: it counts in price steps and walks them one by one, first price to last, so there is no
reasoning about levels that lie between two prices. It is slow, and leaves hours and charges to `optiondesk.calendar`
and `.charges`, which have checks of their own.
"""
from __future__ import annotations

import math
import random
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from fractions import Fraction

from optiondesk import calendar, rules
from optiondesk.backtest.engine import SEGMENT, TRADED, Day
from optiondesk.charges import Order, order_charges
from optiondesk.contracts import atm_strike_step, freeze_qty, price_step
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
    limit: int = 0  # of a stop order that jumped over; 0 = none
    raised: int = 0
    asleep: bool = False  # bought on the way down: looks again after the next of the minute's four prices
    price: int = 0


@dataclass(frozen=True)
class Difference:
    day: str
    right: str
    engine: int  # paise before charges
    plain: int
    trades: str


def differences(store: Store, spec: Spec, fills: Fills, days: Sequence[Day], sources: Sequence[str] | None = None,
                count: int = SAMPLE) -> tuple[int, list[Difference]]:
    """(days looked at, what differs by more than a rupee)."""
    traded = [d for d in days if d.state == TRADED]
    chosen = sorted(random.Random(SEED).sample(traded, min(count, len(traded))), key=lambda d: d.date)
    out = []
    for day in chosen:
        expected = plain_strike(store, spec, day, sources)
        if day.strike != expected:
            out.append(Difference(str(day.date), "strike", day.strike or 0, expected, ""))
            continue
        deals = plain_day(store, spec, fills, day, sources)
        step = Fraction(price_step(SEGMENT, on=day.date))
        for right in ("CE", "PE"):
            engine = sum((1 if t.side == "sell" else -1) * int(t.price * 100) for t in day.trades if t.right == right)
            plain = sum((1 if side == "sell" else -1) * int(price * step * 100) for _, r, side, price in deals
                        if r == right)
            if abs(engine - plain) * day.quantity > TOLERANCE:
                told = " ".join(f"{at} {side} {float(price * step):.2f}" for at, r, side, price in deals if r == right)
                out.append(Difference(str(day.date), right, engine * day.quantity, plain * day.quantity, told))
    return len(chosen), out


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
        return round(Fraction(str(price)) / step)

    bars: dict[str, dict[str, Bar]] = {}
    for right in ("CE", "PE"):
        found = store.read(Instrument("options", spec.underlying, day.expiry, day.strike, right), day.date, day.date,
                           sources=sources).bars
        bars[right] = {f"{b.start:%H:%M}": b for b in found if b.volume != 0 and b.low > 0}
    market, stop_worse, again_worse = (math.ceil(Fraction(x) / step) for x in (
        fills.market_slippage, fills.stop_slippage, fills.reentry_slippage))
    enter, leave, late = (f"{t:%H:%M}" for t in (spec.entry_time, spec.exit_time, spec.last_entry_time))
    percent = {name: Fraction(str(value)) / 100 for name, value in (
        ("stop", spec.leg_stop_pct), ("drop", spec.reentry_drop_pct), ("limit", fills.stop_limit_pct),
        ("chase", fills.chase_step_pct))}
    legs = {"CE": Side(), "PE": Side()}
    deals: list[Deal] = []
    entered, closing = False, False

    def deal(at: str, right: str, side: str, price: int) -> None:
        deals.append((at, right, side, price))

    def sell(at: str, right: str, price: int, seen: int) -> None:
        leg = legs[right]
        leg.sold, leg.held, leg.low, leg.limit = price, True, min(price, seen), 0
        leg.stop = math.ceil((leg.low if spec.stop_from_low else price) * (1 + percent["stop"]))
        deal(at, right, "sell", price)

    def cover(at: str, right: str, price: int, peak: int, asleep: bool = False) -> None:
        leg = legs[right]
        leg.held, leg.limit, leg.peak, leg.asleep = False, 0, peak, asleep
        deal(at, right, "buy", price)

    def held(at: str, right: str, now: int, jumped: bool, turn: bool) -> bool:
        """One step of a leg that is sold; True if it was bought."""
        leg = legs[right]
        if leg.limit:
            if now <= leg.limit:
                cover(at, right, min(now + stop_worse, leg.limit), max(leg.stop, now), asleep=not turn)
            elif turn and leg.raised == fills.chase_tries:
                cover(at, right, now + stop_worse, now)
            elif turn:
                leg.limit, leg.raised = math.ceil(leg.limit * (1 + percent["chase"])), leg.raised + 1
                if now <= leg.limit:
                    cover(at, right, min(now + stop_worse, leg.limit), now)
        elif now >= leg.stop:
            most = math.ceil(leg.stop * (1 + percent["limit"]))
            if jumped and now > most:
                leg.limit, leg.raised = most, 0
            else:
                cover(at, right, min(now + stop_worse, most), now)
        else:
            leg.low = min(leg.low, now)
            if spec.stop_from_low:
                leg.stop = min(leg.stop, math.ceil(leg.low * (1 + percent["stop"])))
        return not leg.held

    def out(at: str, right: str, now: int, before: int, jumped: bool, turn: bool) -> None:
        """One step of a leg that was bought back."""
        leg = legs[right]
        if leg.asleep:
            leg.asleep = not turn
            return
        leg.peak = max(leg.peak, now)
        level = math.floor(leg.peak * (1 - percent["drop"])) if percent["drop"] else leg.first
        if (percent["drop"] or leg.peak > leg.first) and now <= level and at < late and leg.again < spec.reentries and (
                jumped or turn or before > now == level):
            leg.again += 1
            sell(at, right, max(1, now - again_worse), now)

    def result() -> Fraction:
        """Rupees after charges, the open legs at their last prices."""
        total, most, tick = Fraction(0), freeze_qty(spec.underlying, on=day.date), price_step(SEGMENT, on=day.date)
        for _, _, side, price in deals:
            total += (1 if side == "sell" else -1) * price * step * day.quantity
            for start in range(0, day.quantity, most):
                order = Order(SEGMENT, side, day.date, ((price * tick, min(most, day.quantity - start)),))
                total -= Fraction(order_charges(order).total, 100)
        return total - sum(leg.price * step * day.quantity for leg in legs.values() if leg.held)

    last = ""
    for at in _clock(spec, day):
        now = {right: bars[right].get(at) for right in legs}
        last = at if any(now.values()) else last
        if not entered:
            if at < enter or not all(now.values()):
                continue
            entered = True
            for right, bar in now.items():
                assert bar
                legs[right].first = max(1, steps(bar.open) - market)
                sell(at, right, legs[right].first, steps(bar.open))
                legs[right].low = legs[right].sold
        elif at >= leave:
            closing = True
        walks = {right: list(_walk(*(steps(p) for p in (bar.open, bar.high, bar.low, bar.close))))
                 for right, bar in now.items() if bar}
        if closing:
            for right, walk in walks.items():
                leg = legs[right]
                if leg.held and not leg.limit:
                    cover(at, right, walk[0][0][0] + market, 0)
                for part in walk if leg.held else ():
                    for price, jumped, turn in part:
                        if leg.held:
                            held(at, right, price, jumped, turn)
            if not any(leg.held for leg in legs.values()):
                break
            continue
        follow: set[str] = set()
        for n in range(4):
            sold = [right for right in walks if legs[right].held]
            for right in sold:
                for i, (price, jumped, turn) in enumerate(walks[right][n]):
                    legs[right].price = price
                    if held(at, right, price, jumped, turn):
                        other = "PE" if right == "CE" else "CE"
                        follow = (follow - {right}) | ({other} if legs[other].held else set())
                        for later, _, end in walks[right][n][i + 1:]:  # the rest of the way counts for its peak
                            if legs[right].asleep:
                                legs[right].asleep = not end
                            else:
                                legs[right].peak = max(legs[right].peak, later)
                        break
                legs[right].price = walks[right][n][-1][0]
            if n == 3:
                for right, walk in walks.items():
                    legs[right].price = walk[3][-1][0]
                if spec.day_stop and result() <= -Fraction(str(spec.day_stop)) or (
                        spec.day_target and result() >= Fraction(str(spec.day_target))):
                    closing = True
                    break
            for right in walks:
                if right not in sold:
                    before = legs[right].price
                    for price, jumped, turn in walks[right][n]:
                        if legs[right].held:
                            held(at, right, price, jumped, turn)
                        else:
                            out(at, right, price, before, jumped, turn)
                        before = price
                    legs[right].price = walks[right][n][-1][0]
        if spec.trail_to_cost:
            for right in follow:
                leg = legs[right]
                if leg.held and not leg.limit:
                    leg.stop = min(leg.stop, leg.sold)
    for right, leg in legs.items():
        if leg.held:
            closing_price = [bars[right][m].close for m in _clock(spec, day) if m in bars[right]][-1]
            cover(last, right, steps(closing_price) + market, 0)
    return deals


def _walk(open_: int, high: int, low: int, close: int) -> Iterator[list[tuple[int, bool, bool]]]:
    """The way to each of the minute's four prices: (price, whether it jumped there, whether it is one of the four)."""
    yield [(open_, True, True)]
    at = open_
    for goal in (*((high, low) if high - open_ <= open_ - low else (low, high)), close):
        way = range(at + 1, goal + 1) if goal > at else range(at - 1, goal - 1, -1)
        yield [(p, False, p == goal) for p in way] or [(goal, False, True)]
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
