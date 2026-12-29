"""Both legs through a day's minutes (PBI B-06, #29), worked out by hand."""
from decimal import Decimal as D

import pytest

from optiondesk.backtest.cycle import Cycle, Prices
from optiondesk.backtest.leg import REENTERED, STOP_MOVED, STOPPED
from optiondesk.settings import Fills
from optiondesk.spec import Spec

pytestmark = pytest.mark.req("BT-02", "STR-01")
FILLS = Fills(D("0.50"), D("0.25"), D("0.25"), D(3), D(2), 3, 5)


def cycle(**spec) -> Cycle:
    """Both sold at 100: stops at 130."""
    return Cycle(Spec(**spec), FILLS, D("0.05"), {"CE": D(100), "PE": D(100)})


def bars(call: str | None, put: str | None) -> dict[str, Prices | None]:
    return {r: Prices(*map(D, text.split())) if text else None for r, text in (("CE", call), ("PE", put))}


def step(c: Cycle, call: str | None, put: str | None, may_reenter: bool = True) -> list[tuple[str, str, D]]:
    return [(e.right, e.kind, e.price) for e in c.minute(bars(call, put), may_reenter)]


def test_the_other_stop_moves_to_cost_from_the_next_minute_on():
    c = cycle()
    # the put touches 101 in the minute the call stops: its stop is still 130 then
    assert step(c, "120 131 119 125", "80 101 79 80") == [("CE", STOPPED, D("130.50")), ("PE", STOP_MOVED, D(100))]
    assert step(c, "125 126 124 125", "80 99.95 79 90") == []
    assert step(c, "125 126 124 125", "90 100 89 90") == [("PE", STOPPED, D("100.50"))]
    assert c.both_crossed == 0


@pytest.mark.tc("TC-B-06-7")
def test_both_stops_in_one_minute_both_are_paid():
    c = cycle()
    assert step(c, "120 131 119 125", "120 135 118 126") == [("CE", STOPPED, D("130.50")), ("PE", STOPPED, D("130.50"))]
    assert c.both_crossed == 1 and not any(leg.is_open for leg in c.legs.values())


def test_without_trail_to_cost_the_other_stop_stays():
    c = cycle(trail_to_cost=False)
    assert step(c, "120 131 119 125", "80 81 79 80") == [("CE", STOPPED, D("130.50"))] and c.legs["PE"].stop == 130


def test_a_leg_sold_again_after_the_others_stop_keeps_its_own_new_stop():
    c = cycle()
    # step by step: opens 120 and 129; highs: the call stops at 130, then the put too; lows: the put falls to 90 and is
    # sold again at 99.75. The call stopped before that sale, so the new sale's stop is 30% above it: 129.70
    assert step(c, "120 131 101 125", "129 131 90 95") == [
        ("CE", STOPPED, D("130.50")), ("PE", STOPPED, D("130.50")), ("PE", REENTERED, D("99.75"))]
    assert c.legs["PE"].stop == D("129.70") and c.both_crossed == 1


def test_a_leg_that_was_sold_again_follows_to_cost_when_the_other_stops_later():
    c = cycle()
    step(c, "120 131 119 125", "80 81 79 80")  # the call stops; the put's stop is at 100
    assert step(c, "105 106 99 104", "95 96 94 95") == [("CE", REENTERED, D("99.75"))] and c.only_touched == 1
    assert step(c, "100 101 99 100", "99 101 98 99") == [
        ("PE", STOPPED, D("100.50")), ("PE", REENTERED, D("99.75")), ("CE", STOP_MOVED, D("99.75"))]
    assert step(c, "100 101 99 100", None) == [  # it opened above 99.75: 100 + 0.50
        ("CE", STOPPED, D("100.50")), ("PE", STOP_MOVED, D("99.75"))]


@pytest.mark.tc("TC-B-06-8")
def test_reentries_seen_only_by_the_low_are_counted():
    c = cycle(reentries=2)
    step(c, "120 131 119 125", None)
    step(c, "110 111 99 100", None)  # closed at the level: a look at the end of the minute sees it too
    assert c.only_touched == 0
    step(c, "110 131 109 125", None)
    step(c, "110 111 99 100.05", None)
    assert c.only_touched == 1


def test_a_leg_without_a_trade_in_the_minute_waits():
    c = cycle()
    assert step(c, None, None) == [] and step(c, None, "120 131 119 125") == [
        ("PE", STOPPED, D("130.50")), ("CE", STOP_MOVED, D(100))]
    assert step(c, None, "99 99 90 95", may_reenter=False) == []
    assert step(c, None, "95 96 90 95") == [("PE", REENTERED, D("94.75"))]
