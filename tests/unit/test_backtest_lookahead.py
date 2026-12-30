"""Nothing later than a decision may change it (PBI B-05, #28; BT-01)."""
from datetime import date, time
from decimal import Decimal as D

import pytest

from optiondesk.backtest.engine import Backtest, Day
from optiondesk.prices.store import Store
from tests.price_files import any_day, fill, report
from tests.wild_days import DAY, EXPIRY, FILLS, store_of

pytestmark = [pytest.mark.req("BT-01"), pytest.mark.req("DATA-06")]
tc = pytest.mark.tc


def until(day: Day, clock: str) -> list[object]:
    """Everything the strategy did before `clock`."""
    return [x for x in (*day.trades, *day.moves) if f"{x.at:%H:%M}" < clock]


@tc("TC-B-05-2")
@pytest.mark.parametrize("spec", [
    any_day(reentries=5, last_entry_time=time(15, 0)), any_day(stop_from_low=True, reentries=5, reentry_drop_pct=10.0),
    any_day(day_stop=4000.0, day_target=2500.0, reentries=5, trail_to_cost=False)])
def test_other_prices_from_some_minute_on_change_nothing_before_it(tmp_path, spec):
    acted = 0
    for seed in range(4):
        for name in ("real", "09:20", "09:21", "10:07", "12:30", "15:14"):
            (tmp_path / f"{seed} {name}").mkdir()
        wild = (0.02, 0.05, 0.1, 0.03)[seed]
        real = Backtest(store_of(tmp_path / f"{seed} real", seed, wild), spec, fills=FILLS).day(DAY)
        for clock in ("09:20", "09:21", "10:07", "12:30", "15:14"):
            other = Backtest(store_of(tmp_path / f"{seed} {clock}", seed, wild, clock), spec, fills=FILLS).day(DAY)
            assert other.strike == real.strike and until(other, clock) == until(real, clock), (seed, clock)
            acted += len(until(real, clock))
    assert acted > 30


@tc("TC-B-05-1")
def test_the_strike_comes_from_the_minute_that_was_over(tmp_path):
    """The index leaps in the minute that begins at 09:20: whoever sells at 09:20 cannot know."""
    store = Store(tmp_path)
    fill(store, DAY, price="CASE WHEN clock < '09:20' THEN 23510 ELSE 23990 END")
    fill(store, DAY, expiry=EXPIRY, strikes=range(23_400, 24_100, 50), price="100")
    report(store, DAY, expiry=EXPIRY)
    day = Backtest(store, any_day()).day(DAY)
    assert (day.strike, day.index) == (23_500, D("23510.00"))
    assert Backtest(store, any_day(entry_time=time(9, 21))).day(DAY).strike == 24_000


@tc("TC-B-05-3")
def test_what_is_decided_at_the_end_of_a_minute_is_filled_in_the_next(tmp_path):
    # both at 100 until 10:00; then the call closes at 110, a loss of more than Rs 500 on 65 units, and opens at 120
    store = Store(tmp_path)
    call = "CASE WHEN \"right\" = 'PE' OR clock < '10:00' THEN 100 WHEN clock = '10:00' THEN 110"
    fill(store, DAY, price="23500")
    fill(store, DAY, expiry=EXPIRY, strikes=range(23_500, 23_550, 50), price=f"{call} ELSE 120 END")
    report(store, DAY, expiry=EXPIRY)
    day = Backtest(store, any_day(day_stop=500.0)).day(DAY)
    assert [(f"{t.at:%H:%M}", str(t.price), t.reason) for t in day.trades if t.right == "CE"] == [
        ("09:20", "99.75", "entry"), ("10:01", "120.25", "day stop")]


def test_the_wild_days_are_what_they_should_be(tmp_path):
    """The two stores really differ from the minute on, and only from there."""
    from optiondesk.prices.store import Instrument
    call = Instrument("options", "NIFTY", EXPIRY, 23_500, "CE")
    read = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        store = store_of(tmp_path / name, 3, 0.05, "24:00" if name == "a" else "12:30")
        read.append({f"{b.start:%H:%M}": b for b in store.read(call, DAY, DAY).bars})
    a, b = read
    assert all(a.get(k) == b.get(k) for k in {*a, *b} if k < "12:30") and len(a) > 340
    assert sum(a.get(k) == b.get(k) for k in {*a, *b} if k >= "12:30") < 5 and DAY == date(2026, 1, 22)
