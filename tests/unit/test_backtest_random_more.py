"""Many made-up days under settings drawn at random, with prices that stay in memory, so that hundreds of days take
seconds. Checked against the second calculation (B-16), against rules that hold on any day, and to the paisa."""
from __future__ import annotations

import random
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path

import pytest

from optiondesk.backtest.engine import Backtest, Day
from optiondesk.backtest.recheck import plain_day, plain_strike
from optiondesk.prices.store import INDIA, Bar, Instrument, Read, Store
from optiondesk.spec import Spec
from tests.price_files import any_day, report
from tests.wild_days import FILLS

pytestmark = pytest.mark.req("BT-08", "BT-09", "STR-01")
tc = pytest.mark.tc
DAY, EXPIRY, STRIKE = date(2026, 1, 22), date(2026, 1, 27), 23_500


class Memory(Store):
    """Bars that never touch the disk. Only the reports of the quality check are files."""

    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.bars: dict[Instrument, list[Bar]] = {}

    def add(self, instrument: Instrument, bars: Sequence[Bar]) -> None:
        self.bars[instrument] = sorted([*self.bars.get(instrument, []), *bars], key=lambda b: b.start)

    def read(self, instrument, first, last, *, as_of=None, sources=None) -> Read:
        return Read([b for b in self.bars.get(instrument, []) if first <= b.start.date() <= last
                     and (as_of is None or b.known_at <= as_of)], [])


def option(right: str, expiry: date = EXPIRY, strike: int = STRIKE) -> Instrument:
    return Instrument("options", "NIFTY", expiry, strike, right)


def flat(day: date, prices: dict[str, str | None] | None = None, usual: str = "100", first: str = "09:15",
         last: str = "15:29", volume: int | None = 65) -> list[Bar]:
    """A day at one price, except in the minutes that are named: "open high low close", one price, or None."""
    at, out = datetime.fromisoformat(f"{day} {first}").replace(tzinfo=INDIA), []
    while at <= datetime.fromisoformat(f"{day} {last}").replace(tzinfo=INDIA):
        text = (prices or {}).get(f"{at:%H:%M}", usual)
        if text:
            numbers = [float(p) for p in text.split()]
            out.append(Bar(at, *(numbers if len(numbers) == 4 else numbers * 4), volume, 0, "truedata"))
        at += timedelta(minutes=1)
    return out


def wild(draw: random.Random, start: int, far: float, holes: float, jumps: float) -> list[Bar]:
    """In price steps, never below 200 (Rs 10): below that a stop can lie inside the slippage (test_..._rules_more)."""
    out, price = [], start
    for n in range(375):
        size = max(1, round(price * far))
        open_ = max(200, price + (draw.randint(-4 * size, 4 * size) if draw.random() < jumps else draw.randint(-1, 1)))
        high, low = open_ + draw.randint(0, size), max(200, open_ - draw.randint(0, size))
        close = draw.choice((high, low, draw.randint(low, high)))
        price = min(close, 8_000)
        if draw.random() >= holes:
            at = datetime(DAY.year, DAY.month, DAY.day, 9, 15, tzinfo=INDIA) + timedelta(minutes=n)
            out.append(Bar(at, *(round(p * 0.05, 2) for p in (open_, high, low, close)),
                           0 if draw.random() < holes / 2 else 65, 0, "truedata"))
    return out


def settings_of(draw: random.Random) -> Spec:
    entry, leave = draw.choice((time(9, 16), time(9, 20), time(11, 0))), draw.choice((time(15, 15), time(15, 29)))
    return any_day(
        entry_time=entry, exit_time=leave, last_entry_time=draw.choice((time(11, 1), time(14, 0), leave)),
        leg_stop_pct=draw.choice((12.5, 30.0, 70.0)), stop_from_low=draw.random() < 0.5,
        trail_to_cost=draw.random() < 0.6, reentries=draw.choice((0, 1, 2, 20)),
        reentry_drop_pct=draw.choice((0.0, 0.0, 3.0, 20.0)), day_stop=draw.choice((0.0, 0.0, 800.0, 3000.5)),
        day_target=draw.choice((0.0, 0.0, 500.25, 3000.0)), lots=draw.choice((1, 1, 3, 28)))


def exact(rupees: Fraction) -> int:
    """Whole paise, half up."""
    return int((rupees * 100 + Fraction(1, 2)) // 1)


def costs(side: str, price: D, units: int) -> int:
    """Paise of one order on 22 Jan 2026: Rs 20; STT 0.1% of a sale; NSE 0.03503%, its investors' fund 0.0005% and SEBI
    0.0001%; stamp duty 0.003% of a purchase; GST 18% of brokerage and fees. Every part is rounded once."""
    amount, percent = Fraction(price) * units, [Fraction(x) / 100 for x in ("0.03503", "0.0005", "0.0001")]
    fees = [amount * p for p in percent]
    tax = amount * (Fraction("0.001") if side == "sell" else Fraction("0.00003"))
    return 2_000 + exact(tax) + sum(map(exact, fees)) + exact((20 + sum(fees)) * Fraction("0.18"))


def adds_up(day: Day) -> None:
    """Every paisa of the day, from its list of trades alone."""
    signs = [1 if t.side == "sell" else -1 for t in day.trades]
    most = 27 * 65  # whole lots within the 1,800 units NSE takes in one order
    units = [most] * (day.quantity // most) + [day.quantity % most] * (day.quantity % most > 0)
    for t in day.trades:
        assert t.charges == sum(costs(t.side, t.price, n) for n in units), t
    assert day.gross == sum(s * int(t.price * 100) for s, t in zip(signs, day.trades, strict=True)) * day.quantity
    assert day.charges == sum(t.charges for t in day.trades) and day.net == day.gross - day.charges
    assert day.slippage == sum(int(abs(t.price - t.traded) * 100) for t in day.trades) * day.quantity


DEAR, CHEAP = (1_000, 2_000, 4_000), (2, 8, 30)  # steps of 0.05: from 50 rupees, and from 10 paise


def holds(day: Day, spec: Spec, bars: dict[str, dict[str, Bar]]) -> None:
    """What docs/STRATEGY.md says of any day, whatever the prices did."""
    leave, late = f"{spec.exit_time:%H:%M}", f"{spec.last_entry_time:%H:%M}"
    limits = [f"{t.at:%H:%M}" for t in day.trades if t.reason in ("day stop", "day target")]
    for right in ("CE", "PE"):
        mine = [t for t in day.trades if t.right == right]
        assert [t.side for t in mine] == ["sell", "buy"] * (len(mine) // 2)  # in turn, and nothing is left open
        assert mine[0].reason == "entry" and sum(t.reason == "sold again" for t in mine) <= spec.reentries
        for t in mine:
            at, bar = f"{t.at:%H:%M}", bars[right].get(f"{t.at:%H:%M}")
            assert t.price % D("0.05") == 0 and (t.price <= t.traded if t.side == "sell" else t.price >= t.traded), t
            if t.reason != "last price of the day":
                assert bar and bar.volume and D(str(bar.low)) <= t.traded <= D(str(bar.high)), t
            if t.reason == "sold again":
                assert at < late and (not limits or at < min(limits)), t
            if t.reason == "square-off":
                assert at >= leave, t
            assert t.reason not in ("day stop", "day target") or getattr(spec, t.reason.replace(" ", "_")), t


@tc("TC-B-16-1", "TC-B-06-5", "TC-B-04-3")
@pytest.mark.parametrize("part, starts", [(0, DEAR), (1, DEAR), (2, DEAR), (3, DEAR), (4, CHEAP), (5, CHEAP)])
def test_random_settings_on_random_days(tmp_path, part, starts):
    kinds: set[str] = set()
    report(Store(tmp_path), DAY, expiry=EXPIRY)
    for seed in range(part * 1_000, part * 1_000 + 40):
        draw = random.Random(seed)
        spec, store = settings_of(draw), Memory(tmp_path)
        far, holes, jumps = draw.choice((0.005, 0.01, 0.02)), draw.choice((0, 0.02, 0.3)), draw.choice((0.02, 0.1, 0.4))
        store.add(Instrument("index", "NIFTY"), flat(DAY, usual="23510"))
        for right in ("CE", "PE"):
            store.add(option(right), wild(draw, draw.choice(starts), far, holes, jumps))
        day = Backtest(store, spec, fills=FILLS).day(DAY)
        if day.state != "traded":
            assert day.reason == "no price of both options at the entry time" and holes, (seed, day.reason)
            continue
        bars = {r: {f"{b.start:%H:%M}": b for b in store.bars[option(r)]} for r in ("CE", "PE")}
        holds(day, spec, bars)
        adds_up(day)
        engine = [(f"{t.at:%H:%M}", t.right, t.side, int(t.price * 20)) for t in day.trades]
        assert engine == plain_day(store, spec, FILLS, day), (seed, spec)
        assert plain_strike(store, spec, day) == day.strike == STRIKE
        kinds |= {t.reason for t in day.trades}
    assert kinds >= {"entry", "stopped", "sold again", "square-off"}
    assert starts == CHEAP or kinds & {"day stop", "day target"}
