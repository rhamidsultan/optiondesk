"""Days at the edges: of the calendar, of the session, and of what the price store holds (B-04, B-09, B-11, F-16)."""
from __future__ import annotations

from datetime import date, time, timedelta
from decimal import Decimal as D

import pytest

from optiondesk.backtest.engine import Backtest, as_text
from optiondesk.prices.quality import Checker
from optiondesk.prices.store import Bar, Instrument, Store
from optiondesk.spec import Spec
from tests.price_files import any_day, fill, report
from tests.unit.test_backtest_random_more import DAY, EXPIRY, STRIKE, Memory, adds_up, costs, flat, option

pytestmark = pytest.mark.req("BT-06", "DATA-10")
tc = pytest.mark.tc
INDEX, VIX = Instrument("index", "NIFTY"), Instrument("index", "INDIAVIX")
on = date.fromisoformat


def memory(root, day: date = DAY, expiry: date = EXPIRY, first: str = "09:15", last: str = "15:29", **odd) -> Memory:
    """A calm day: NIFTY at 23,510, both options at 100, except as named; the check found it complete."""
    store = Memory(root)
    store.add(INDEX, flat(day, usual="23510", first=first, last=last))
    for right in ("CE", "PE"):
        store.add(option(right, expiry), flat(day, odd.get(right), first=first, last=last))
    report(store, day, expiry=expiry)
    return store


def told(day) -> list[str]:
    return [f"{t.at:%H:%M} {t.side} {t.right} {t.price} {t.reason}" for t in day.trades]


CALM = ["09:20 sell CE 99.75 entry", "09:20 sell PE 99.75 entry", "15:15 buy CE 100.25 square-off",
        "15:15 buy PE 100.25 square-off"]


# --- the calendar

@tc("TC-B-09-2")
@pytest.mark.parametrize("day, reason", [
    ("2023-01-02", "a market rule is not known: holiday_list"),  # 2022 has no list, so nobody knows the day before
    ("2027-12-29", "no expiry is known"), ("2027-12-31", "no expiry is known")])  # the next one is in January 2028
def test_the_first_and_the_last_days_of_the_calendar(tmp_path, day, reason):
    store = Memory(tmp_path)
    report(store, on(day))
    left, = Backtest(store, Spec()).run(on(day), on(day))
    assert (left.state, left.reason, left.filtered, left.waited, left.unseen) == ("left", reason, False, 0, 0)


def test_an_empty_period_and_a_period_in_two_halves(tmp_path):
    store = memory(tmp_path)
    for n in (-2, -1, 1):  # 20, 21 and 23 January 2026
        for bars in (INDEX, option("CE"), option("PE")):
            store.add(bars, flat(DAY + timedelta(days=n), usual="23510" if bars == INDEX else "100"))
        report(store, DAY + timedelta(days=n), expiry=EXPIRY)
    first, last, spec = DAY - timedelta(days=4), DAY + timedelta(days=5), any_day(max_gap_pct=0.6)
    whole = as_text(list(Backtest(store, spec).run(first, last)))
    halves = [as_text(list(Backtest(store, spec).run(*p))) for p in ((first, DAY - timedelta(days=1)), (DAY, last))]
    assert whole == "".join(halves) and whole.count('"state": "traded"') == 3  # the 20th: Monday is not stored
    assert list(Backtest(store, spec).run(last, first)) == []


@tc("TC-B-09-5")
@pytest.mark.parametrize("day, min_dte, expiry", [
    # Tue 27 Jan 2026 follows a holiday (Mon the 26th): days are counted by the calendar, not by sessions
    ("2026-01-23", 4, "2026-01-27"), ("2026-01-23", 5, "2026-02-03"),
    # Tue 3 Mar 2026 was Holi: its contract ended on Mon the 2nd
    ("2026-02-27", 3, "2026-03-02"), ("2026-02-27", 4, "2026-03-10"), ("2026-03-02", 0, "2026-03-02"),
    ("2026-01-22", 30, "2026-02-24")])
def test_days_to_expiry_over_a_holiday(tmp_path, day, min_dte, expiry):
    store = memory(tmp_path, on(day), on(expiry))
    found = Backtest(store, any_day(min_dte=min_dte)).day(on(day))
    assert (found.state, str(found.expiry)) == ("traded", expiry)


# --- other sessions

@pytest.mark.req("MKT-08")
def test_the_budget_on_a_sunday(tmp_path):
    sunday = on("2026-02-01")
    store = memory(tmp_path, sunday, on("2026-02-03"))
    left, = Backtest(store, any_day(skip_events=True)).run(on("2026-01-31"), sunday)
    assert (left.date, left.state, left.reason, left.filtered) == (sunday, "left", "Union Budget", True)
    traded, = Backtest(store, any_day()).run(on("2026-01-31"), sunday)
    assert told(traded) == CALM and traded.events == ("Union Budget",)


def test_an_hour_of_muhurat_trading(tmp_path):
    """8 Nov 2026, a Sunday, 14:20 to 15:40; the contract of Tuesday the 10th, a holiday, ends on Monday."""
    sunday, monday = on("2026-11-08"), on("2026-11-09")
    store = memory(tmp_path, sunday, monday, first="14:20", last="15:39")
    assert Backtest(store, any_day()).day(sunday).reason == "these options were not traded at the entry time"
    spec = any_day(entry_time=time(14, 25), last_entry_time=time(15, 0), exit_time=time(15, 30))
    day = Backtest(store, spec).day(sunday)
    assert told(day) == [t.replace("09:20", "14:25").replace("15:15", "15:30") for t in CALM]
    # Monday's gap is counted from the end of that hour, not from Friday, of which nothing is stored
    store.add(INDEX, flat(monday, usual="23745", last="15:14"))
    report(store, monday)
    left = Backtest(store, any_day(max_gap_pct=0.6)).day(monday)
    assert left.gap == D("1.00") and left.reason.startswith("NIFTY opened 1.00% above the close before, more than")


def test_a_saturday_in_two_halves(tmp_path):
    """2 Mar 2024: 9:15 to 10:00 and 11:30 to 12:30, then nothing: what is open at the end is closed there."""
    saturday, thursday = on("2024-03-02"), on("2024-03-07")
    store = Memory(tmp_path)
    for start, end in (("09:15", "09:59"), ("11:30", "12:29")):
        for bars, price in ((INDEX, "22510"), *((option(r, thursday, 22_500), "100") for r in ("CE", "PE"))):
            store.add(bars, flat(saturday, usual=price, first=start, last=end))
    report(store, saturday, expiry=thursday)
    day = Backtest(store, any_day()).day(saturday)
    assert told(day)[2:] == ["12:29 buy CE 100.25 last price of the day", "12:29 buy PE 100.25 last price of the day"]
    assert (day.quantity, day.unseen, day.waited) == (50, 0, 0)  # the break is no hole


# --- prices that are odd

def test_prices_between_two_steps_go_to_the_nearest(tmp_path):
    """The step is Rs 0.05; the index has no step."""
    odd = {"09:20": "100.02 100.04 99.98 100.01", "10:00": "100 129.68 100 125.03", "15:15": "80.03"}
    store = memory(tmp_path, CE=odd)
    day = Backtest(store, any_day(reentries=0, trail_to_cost=False)).day(DAY)
    # 100.02 is 100.00: sold at 99.75 with a stop at 129.70, and a high of 129.68 is 129.70: bought at 130.20
    assert told(day)[:3] == ["09:20 sell CE 99.75 entry", "09:20 sell PE 99.75 entry", "10:00 buy CE 130.20 stopped"]
    adds_up(day)


@pytest.mark.req("BT-01")
def test_a_minute_without_trades_or_with_a_zero_is_no_price_and_an_unknown_volume_is(tmp_path):
    store = memory(tmp_path)
    for right in ("CE", "PE"):
        bars = flat(DAY, {"09:20": "500 500 0 0", "15:15": None}, volume=None)  # its volume is not known
        zero = flat(DAY, usual="400", first="15:15", last="15:15", volume=0)  # nobody traded: an old price
        store.bars[option(right)] = sorted([*bars, *zero], key=lambda b: b.start)
    day = Backtest(store, any_day()).day(DAY)
    assert told(day) == [t.replace("09:20", "09:21").replace("15:15", "15:16") for t in CALM]
    assert (day.waited, day.unseen) == (3, 0)  # the entry waited once, then each leg once


@tc("TC-B-09-7", "TC-B-09-3")
def test_a_hole_in_one_of_the_two_options_is_a_hole(tmp_path):
    store = memory(tmp_path, PE={"11:00": None, "11:01": None})
    day = Backtest(store, any_day()).day(DAY)
    assert (day.state, day.unseen, day.waited) == ("traded", 2, 0)
    report(store, DAY, expiry=EXPIRY, options=9_000)  # the same on a thin day
    assert Backtest(store, any_day()).day(DAY).trades == day.trades
    store = memory(tmp_path, PE={f"11:0{m}": None for m in range(6)})  # one more than a day may have
    left = Backtest(store, any_day()).day(DAY)
    assert (left.state, left.reason) == ("left", "no price of an option it had sold for 6 minutes")
    # nothing was sold, so there is nothing to count, and it was no filter that kept the strategy out
    assert not left.filtered and not left.trades and left.unseen == 6
    zero = ("gross", "charges", "slippage", "net", "waited", "both_crossed", "only_touched", "quantity")
    assert [left.as_json()[name] for name in zero] == [0] * 8


def test_a_pair_that_never_had_a_price_at_the_entry_time(tmp_path):
    store = memory(tmp_path, CE={f"09:{m}": None for m in range(20, 26)})
    day = Backtest(store, any_day()).day(DAY)
    assert (day.state, day.reason) == ("left", "no price of both options at the entry time")
    assert (day.waited, day.unseen, day.both_crossed, day.only_touched, day.net) == (6, 0, 0, 0, 0)


@tc("TC-B-11-3")
def test_a_first_index_price_five_minutes_late_is_the_opening_and_six_is_not(tmp_path):
    before = flat(DAY - timedelta(days=1), usual="23510")
    for first, reason in (("09:20", ""), ("09:21", "the opening is not known")):
        store = memory(tmp_path)
        store.bars[INDEX] = [*before, *flat(DAY, usual="23510", first=first)]
        report(store, DAY - timedelta(days=1))
        assert Backtest(store, any_day(max_gap_pct=0.6, entry_time=time(9, 30))).day(DAY).reason == reason


def test_the_index_of_zero_is_no_index(tmp_path):
    store = memory(tmp_path)
    store.bars[INDEX] = flat(DAY, {"09:19": "0", "09:15": "0"}, usual="23560")
    day = Backtest(store, any_day()).day(DAY)
    assert (day.index, day.strike) == (D("23560.00"), 23_550)


@tc("TC-B-09-3")
def test_two_sources_in_one_day_zerodha_first(tmp_path):
    store = Store(tmp_path)
    fill(store, DAY, price="23510")
    for source, price, but in (("truedata", 100, "clock != '12:00'"), ("zerodha", 110, "clock >= '12:00'")):
        fill(store, DAY, expiry=EXPIRY, strikes=range(23_500, 23_550, 50), price=str(price), source=source, but=but)
    report(store, DAY, expiry=EXPIRY)
    day = Backtest(store, any_day()).day(DAY)
    assert day.sources == {"truedata": 2 * 165, "zerodha": 2 * 210}
    assert told(day)[2:] == ["15:15 buy CE 110.25 square-off", "15:15 buy PE 110.25 square-off"]
    alone = Backtest(store, any_day(), sources=["truedata"]).day(DAY)
    assert alone.sources == {"truedata": 2 * 374} and alone.unseen == 1 and told(alone) == CALM


# --- the same day, looked at by the real check of the prices

WORTH = "greatest(CASE \"right\" WHEN 'CE' THEN 23510 - strike ELSE strike - 23510 END, 0)"


def checked(tmp_path, *odd: Bar, twice: str = "") -> Store:
    """A whole day that fits together, then bars of the call at the money (at Rs 20) that do not, then the check."""
    store = Store(tmp_path)
    fill(store, DAY, twice=twice == "index")
    fill(store, DAY, underlying="INDIAVIX", spot=13)
    fill(store, DAY, segment="futures", twice=twice == "futures")
    fill(store, DAY, expiry=EXPIRY, strikes=range(23_150, 23_900, 50), twice=twice == "options",
         price=f"{WORTH} + 10")
    if odd:
        store.write(option("CE"), odd)
    Checker(store).save("NIFTY", DAY)
    return store


@tc("TC-B-09-7")
def test_a_high_below_the_low_keeps_the_day_out_and_does_not_stop_the_run(tmp_path):
    at = flat(DAY, first="12:00", last="12:00")[0].start
    store = checked(tmp_path, Bar(at, 20, 19, 21, 20, 65, 0, "truedata"))
    day, = Backtest(store, any_day()).run(DAY, DAY)
    assert (day.state, day.reason) == ("left", "an option price does not look right at 12:00")


@tc("TC-B-09-7")
@pytest.mark.parametrize("twice, reason", [
    ("", ""), ("index", "the index does not look right at 09:15"),
    ("options", "an option price does not look right at 09:15"),
    ("futures", "")])
def test_a_minute_that_is_stored_twice(tmp_path, twice, reason):
    """A day is left if its own prices are in doubt. The future is not used by the straddle (coverage.py, `wrong`)."""
    day = Backtest(checked(tmp_path, twice=twice), any_day()).day(DAY)
    assert (day.state, day.reason) == ("left" if reason else "traded", reason)


@tc("TC-B-09-7")
def test_a_price_below_half_a_step_does_not_stop_the_run(tmp_path):
    """The check takes 0.02 for a price (it is above 0), so the day is complete; one such bar ends a run of years."""
    at = flat(DAY, first="12:00", last="12:00")[0].start
    store = checked(tmp_path, Bar(at, 20, 21, 0.02, 20, 65, 0, "truedata"))
    assert len(list(Backtest(store, any_day()).run(DAY, DAY))) == 1  # traded or left, but not an exception


# --- prices that are old or not there

@pytest.mark.req("STR-09")
@tc("TC-B-11-2")
def test_a_day_before_that_was_cut_short_has_no_close(tmp_path):
    """B-11: what is not known keeps the strategy out. The recording of the 21st stops at 11:00; where NIFTY and VIX
    closed is not known, and still the gap (0.04%) and the jump of VIX are "measured"."""
    before, store = date(2026, 1, 21), memory(tmp_path)
    store.add(INDEX, flat(before, usual="23500", last="10:59"))
    store.add(VIX, [*flat(before, usual="14", last="10:59"), *flat(DAY, usual="14")])
    report(store, before, expiry=EXPIRY, spot=105, vix=105, options=2_730)
    day = Backtest(store, Spec()).day(DAY)
    assert day.state == "left" and not day.filtered


@tc("TC-B-09-7")
def test_the_expiry_that_min_dte_chooses_must_have_prices_too(tmp_path):
    """B-09, notes: "The run also checks the minutes of the strikes it holds, and of its own expiry when min_dte is 1
    or more." Here that expiry has two minutes of the day, so no stop could ever be seen."""
    store, later = memory(tmp_path), date(2026, 2, 3)
    for right in ("CE", "PE"):
        store.add(option(right, later), flat(DAY, dict.fromkeys(("09:20", "15:15"), "150"), usual=""))
    day = Backtest(store, any_day(min_dte=7)).day(DAY)
    assert day.unseen == 354 and day.state == "left"  # it is traded: sold and bought back at 150


@tc("TC-B-05-1")
def test_a_strike_is_not_taken_from_an_index_price_of_an_hour_ago(tmp_path):
    """STRATEGY.md: "At the entry time, sell the ATM call and the ATM put". From 10:00 to 10:59 the index is missing (84
    percent of it is there: a thin day, whose two options are whole); it was 23,510 before and is 23,900 after."""
    store = memory(tmp_path)
    store.bars[INDEX] = [*flat(DAY, usual="23510", last="09:59"), *flat(DAY, usual="23900", first="11:00")]
    report(store, DAY, expiry=EXPIRY, spot=315)
    day = Backtest(store, any_day(entry_time=time(11, 0))).day(DAY)
    assert day.state == "left"  # it sells the 23,500 pair


# --- money

@tc("TC-B-04-3")
def test_large_orders_are_split_into_whole_lots(tmp_path):
    """contracts.freeze_qty: "It need not be whole lots: 1,800 is 27 lots of 65 (1,755)". So 55 lots, 3,575 units, need
    three orders (27 + 27 + 1 lots), and each pays its own brokerage."""
    day = Backtest(memory(tmp_path), any_day(lots=55)).day(DAY)
    first = day.trades[0]
    assert day.quantity == 3_575 and first.charges == sum(costs("sell", first.price, n) for n in (1_755, 1_755, 65))


def test_the_charges_are_those_of_the_day(tmp_path):
    """STT on a sale was 0.1% until 31 Mar 2026 and is 0.15% from 1 Apr on."""
    paid = []
    for day, expiry in (("2026-03-30", "2026-03-30"), ("2026-04-01", "2026-04-07")):
        found = Backtest(memory(tmp_path / day, on(day), on(expiry)), any_day()).day(on(day))
        assert found.quantity == 65, found.reason
        paid.append(found.trades[0].charges)
    assert paid[1] - paid[0] == 973 - 648  # of 6,483.75 rupees: 9.725625 and 6.48375, each to a whole paisa


def test_the_strike_nearest_to_the_index_a_tie_goes_up(tmp_path):
    for index, strike in (("23524.95", 23_500), ("23525", 23_550), ("23475", 23_500), ("23474.95", 23_450)):
        store = Memory(tmp_path)
        store.add(INDEX, flat(DAY, usual=index))
        report(store, DAY, expiry=EXPIRY)
        assert Backtest(store, any_day()).day(DAY).strike == strike, index
    assert STRIKE == 23_500


# --- what no test noticed in the mutation run

@tc("TC-B-11-3")
def test_a_small_limit_on_the_jump_of_vix_is_a_limit(tmp_path):
    store, before = memory(tmp_path), DAY - timedelta(days=1)
    store.add(INDEX, flat(before, usual="23510"))
    store.add(Instrument("index", "INDIAVIX"), [*flat(before, usual="13"), *flat(DAY, usual="13.10")])  # +0.77%
    report(store, before)
    left = Backtest(store, any_day(vix_jump_pct=0.5)).day(DAY)
    assert left.state == "left" and left.filtered and "India VIX" in left.reason
    assert Backtest(store, any_day(vix_jump_pct=0.8)).day(DAY).state == "traded"


def test_no_index_price_and_one_that_is_too_old(tmp_path):
    for last, reason in (("09:14", "no index price before the entry time"), ("09:15", ""),
                         ("09:20", "the last index price before the entry time is of 09:20")):
        store = memory(tmp_path)
        store.bars[INDEX] = [*flat(DAY, usual="23510", last=last), *flat(DAY, usual="23510", first="11:00")]
        entry = time(9, 26) if last == "09:20" else time(9, 20)
        assert Backtest(store, any_day(entry_time=entry)).day(DAY).reason == reason, last
