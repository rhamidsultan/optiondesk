"""Settings that work together, and the edges of the day (docs/STRATEGY.md). Every figure is worked out by hand from
that page: legs of 100, stops 30% above, a stop fills 0.50 worse, any other order 0.25."""
from datetime import time
from decimal import Decimal as D

import pytest

from optiondesk.backtest.leg import REENTERED, STOP_MOVED, STOPPED
from optiondesk.backtest.session import paise
from tests.unit.test_backtest_cycle import cycle, step
from tests.unit.test_backtest_leg import leg, walk
from tests.unit.test_backtest_session import SOLD, run, session, told

pytestmark = pytest.mark.req("STR-01", "BT-02")
tc = pytest.mark.tc


@tc("TC-B-10-2")
def test_a_stop_that_followed_the_low_is_not_raised_to_cost():
    c = cycle(stop_from_low=True)
    assert step(c, "100 100 100 100", "100 100 60 70") == [] and c.legs["PE"].stop == 78  # 60 x 1.30
    # the call stops; the put's sold price, 100, is above its stop: that stays
    assert step(c, "120 131 119 125", "70 71 69 70") == [("CE", STOPPED, D("130.50"))] and c.legs["PE"].stop == 78
    assert step(c, "125 126 124 125", "70 78 70 75") == [("PE", STOPPED, D("78.50"))]
    # below its first price since: it is sold again only after it was above 100
    assert step(c, "125 126 124 125", "75 99 74 76") == []
    assert step(c, "125 126 124 125", "76 104 76 99") == [("PE", REENTERED, D("99.75"))]
    assert c.legs["PE"].stop == D("128.70")  # 30% above the 99 it fell to, which is lower than the 99.75 it was sold at


@tc("TC-B-10-2")
def test_after_the_move_to_cost_the_stop_still_follows_new_lows():
    c = cycle(stop_from_low=True)
    step(c, None, "100 100 95 96")
    assert c.legs["PE"].stop == D("123.50")
    assert step(c, "120 131 119 125", "96 96 96 96")[1:] == [("PE", STOP_MOVED, D(100))]
    assert step(c, None, "96 96 70 72") == [] and c.legs["PE"].stop == 91
    assert step(c, None, "72 91 72 90") == [("PE", STOPPED, D("91.50"))]


def test_a_stop_that_is_at_cost_already_does_not_move():
    x = leg("130", stop_from_low=True)
    assert walk(x, "120 121 100 101") == [] and x.stop == 130  # 100 x 1.30: at its sold price
    assert x.move_stop(D(130)) == [] and x.stop == 130


@tc("TC-B-10-3")
def test_a_stop_from_the_low_and_a_reentry_below_the_high():
    x = leg(stop_from_low=True, reentry_drop_pct=20.0)
    assert walk(x, "90 91 50 60") == [] and x.stop == 65
    # it stops at 65 and reaches 70: 20% below that is 56, far below its first price, and it need not come back to 100
    assert walk(x, "60 70 59 62") == [(STOPPED, D("65.50"), D(65))] and x.reentry_level() == 56
    assert walk(x, "62 62.50 56.05 57") == []
    assert walk(x, "57 57 55.50 56") == [(REENTERED, D("55.75"), D(56))]
    assert x.stop == D("72.15") and x.first == 100  # 55.50 x 1.30


@tc("TC-B-10-3")
def test_the_high_that_a_reentry_is_counted_from_starts_anew_with_each_stop():
    x = leg(leg_stop_pct=50.0, reentry_drop_pct=20.0, reentries=2)
    # stop 150, high 200, again at 160 - 0.25 with a stop at 239.65 (239.625)
    assert walk(x, "140 200 139 150", "150 150 149 150")[:2] == [(STOPPED, D("150.50"), D(150)),
                                                                 (REENTERED, D("159.75"), D(160))]
    # the next stop is reached at 239.65 and the price goes no higher than 240: 20% below is 192, not 160
    assert walk(x, "230 240 229 230", "230 230 192.05 193") == [(STOPPED, D("240.15"), D("239.65"))]
    assert walk(x, "193 193 191 192") == [(REENTERED, D("191.75"), D(192))]


@tc("TC-B-10-3")
def test_each_leg_has_its_own_number_of_reentries():
    up, back, again = "100 130 100 125", "100 100 99 100", "120 130 119 125"
    s = run(session(reentries=1, trail_to_cost=False), *[{"10:00": up, "10:01": back, "10:02": again}] * 2)
    # sold again at 99.75 - 0.25 with a stop at 129.35; at 10:03 both are at 100 and at 10:04 at 99: nobody sells
    both = ["10:00 buy {} 130.20 stopped", "10:01 sell {} 99.50 sold again", "10:02 buy {} 129.85 stopped"]
    assert told(s) == SOLD + [line.format(right) for line in both for right in ("CE", "PE")]
    assert s.cycle.both_crossed == 3


@tc("TC-B-06-4")
def test_a_stop_and_a_reentry_in_the_entry_minute():
    # opens at 112: sold at 111.75, stop 145.275 -> 145.30; up to 146, down to 70: sold again at 111.75 - 0.25
    s = run(session(trail_to_cost=False), {"09:20": "112 146 70 100"}, {})
    assert told(s) == ["09:20 sell CE 111.75 entry", SOLD[1], "09:20 buy CE 145.80 stopped",
                       "09:20 sell CE 111.50 sold again", "15:15 buy CE 100.25 square-off",
                       "15:15 buy PE 100.25 square-off"]


def test_sold_one_minute_before_the_exit_time():
    s = run(session(entry_time=time(15, 14), last_entry_time=time(15, 15)), {}, {})
    assert told(s) == [line.replace("09:20", "15:14") for line in SOLD] + [
        "15:15 buy CE 100.25 square-off", "15:15 buy PE 100.25 square-off"]


def test_a_pair_that_still_waits_when_the_day_ends_says_why():
    late = {f"15:{m}": None for m in (27, 28, 29)}
    s = run(session(entry_time=time(15, 27), last_entry_time=time(15, 28), exit_time=time(15, 40)), late, {})
    assert told(s) == [] and s.over and s.skipped == "no price of both options at the entry time" and s.waited == 1


def test_a_pair_that_waited_until_the_exit_time_is_not_sold():
    """STRATEGY.md, Exit: "Square off whatever is open at the exit time." Nobody opens a straddle at that time."""
    s = run(session(entry_time=time(15, 13), last_entry_time=time(15, 15)), {"15:13": None, "15:14": None}, {})
    assert told(s) == [] and s.skipped  # it is sold at 15:15 and bought back at 15:16, for Rs 10 of slippage and Rs 4


# --- money



def test_money_is_in_whole_paise():
    assert paise(D("0.05"), 65) == 325 and paise(D("0.005"), 2) == 1
    with pytest.raises(ValueError, match="whole paise"):
        paise(D("0.005"), 65)


# --- day limits

@tc("TC-B-10-4")
@pytest.mark.parametrize("day_stop, again", [(613.0, 0), (613.01, 2)])
def test_a_day_limit_reached_by_the_stops_themselves_ends_the_day(day_stop, again):
    # both stop at 129.70: 10 x (2 x 99.75 - 2 x 130.20) = -609, less four orders: -613 with nothing open any more
    both = {"10:00": "100 130 100 125", "10:01": "100 100 99 99"}
    s = run(session(day_stop=day_stop, trail_to_cost=False), both, both)
    assert sum("sold again" in line for line in told(s)) == again
    assert again or (len(s.trades) == 4 and s.net == -61_300)


@tc("TC-B-10-4")
def test_a_day_limit_just_before_the_exit_time_and_in_the_last_minute():
    s = run(session(day_stop=100.0), {"15:14": "100 110 100 109.35"}, {})  # -7 - 93.50
    assert told(s)[2:] == ["15:15 buy CE 100.25 day stop", "15:15 buy PE 100.25 day stop"]
    # reached when the last minute is over: there is no next price, so the last one it is
    s = run(session(day_stop=100.0, exit_time=time(15, 40)), {"15:29": "100 110 100 110"}, {})
    assert told(s)[2:] == ["15:29 buy CE 110.25 last price of the day", "15:29 buy PE 100.25 last price of the day"]


@tc("TC-B-10-4")
def test_a_day_limit_waits_for_the_leg_that_has_no_price_and_sells_nothing_meanwhile():
    # at 10:00 the call stops and the day stop is reached; the put has no price until 10:03, and the call is back at 99
    calls = {"10:00": "100 131 100 130"} | {f"10:0{m}": "99 99 99 99" for m in range(1, 6)}
    puts = {"10:01": None, "10:02": None, "10:03": "104 104 104 104"}
    s = run(session(day_stop=300.0, trail_to_cost=False), calls, puts)
    assert told(s)[2:] == ["10:00 buy CE 130.20 stopped", "10:03 buy PE 104.25 day stop"] and s.waited == 2


# --- options of a few paise, as on the afternoon of an expiry day

def test_a_very_cheap_option_is_not_sold_again_before_it_fell_far_enough():
    """STRATEGY.md, Re-entry: "when its price is that % below the highest price it reached since the stop"."""
    x = leg("0.05", reentry_drop_pct=60.0, reentries=5)  # stop 0.065 -> 0.10
    assert [k for k, *_ in walk(x, "0.05 0.10 0.05 0.10")] == [STOPPED]
    assert walk(x, "0.05 0.05 0.05 0.05") == []  # 50% below 0.10, not 60%: it is sold again at 0.05


@pytest.mark.req("BT-03")
def test_a_stop_is_never_bought_below_every_price_of_its_minute():
    """A leg sold again a little below its level can have its stop below the market too: the slippage of 0.25 is more
    than 30% of 0.25. B-07 AC1: a price beyond the stop is paid."""
    x = leg("0.50", reentries=1)  # stop 0.65
    assert walk(x, "0.55 0.90 0.55 0.85") == [(STOPPED, D("0.70"), D("0.65"))]
    # back at 0.50: sold at 0.25, stop 0.325 -> 0.35, and the minute ends at 0.55
    (again, (kind, paid, _)) = walk(x, "0.85 0.85 0.50 0.55")
    assert (again[0], again[1], kind) == (REENTERED, D("0.25"), STOPPED)
    assert paid >= D("0.50")  # the lowest price of the minute; the engine books 0.40
