"""One sold option, price by price (PBIs B-06, #29, and B-07, #30). Expected figures are worked out by hand."""
import random
from decimal import Decimal as D
from math import ceil

import pytest

from optiondesk import settings
from optiondesk.backtest.leg import CHASED, REENTERED, STOP_MOVED, STOPPED, Leg, path
from optiondesk.spec import Spec

TICK = D("0.05")
FILLS = settings.Fills(D("0.50"), D("0.25"), D("0.25"), D(3), D(2), 3, 5)
pytestmark = pytest.mark.req("BT-02")


def leg(sold="100", **spec) -> Leg:
    return Leg("CE", Spec(**spec), FILLS, TICK, D(sold))


def walk(x: Leg, *bars: str, may_reenter: bool = True) -> list[tuple[str, D, D]]:
    """Bars as "open high low close"."""
    out = []
    for bar in bars:
        for price, jump in path(*map(D, bar.split())):
            out += [(e.kind, e.price, e.level) for e in x.visit(price, jump, may_reenter)]
    return out


@pytest.mark.tc("TC-B-06-1")
@pytest.mark.parametrize("bar, order", [
    ("100 101 95 97", "100 101 95 97"),  # the high is nearer to the open
    ("100 108 98 97.5", None),
    ("100 108 98 99", "100 98 108 99"),  # the low is nearer
    ("100 105 95 97", "100 105 95 97"),  # equally near: the high first
    ("100 100 100 100", "100 100 100 100"),
])
def test_the_order_inside_a_bar(bar, order):
    if order is None:
        with pytest.raises(ValueError, match="not the prices of a bar"):
            list(path(*map(D, bar.split())))
        return
    steps = list(path(*map(D, bar.split())))
    assert [p for p, _ in steps] == list(map(D, order.split())) and [j for _, j in steps] == [True, False, False, False]


@pytest.mark.tc("TC-B-06-2")
def test_a_stop_is_bought_at_its_level_and_a_little_more():
    x = leg()  # sold at 100, stop 30% above: 130
    assert x.stop == 130 and walk(x, "100 129.95 98 101") == [] and x.low == 98
    assert walk(x, "120 140 119 135") == [(STOPPED, D("130.50"), D(130))]
    assert not x.is_open and x.high == 140


@pytest.mark.tc("TC-B-06-3")
def test_a_price_that_opens_beyond_the_stop_is_paid():
    assert walk(leg(), "133 135 132 133") == [(STOPPED, D("133.50"), D(130))]  # the limit is 133.90


@pytest.mark.req("BT-03")
@pytest.mark.tc("TC-B-07-2")
def test_a_jump_past_the_limit_is_chased_step_by_step():
    # limit 133.90; at 155 raised by 2% to 136.60 (136.578), at 149 to 139.35 (139.332), at 150 to 142.15 (142.137)
    x = leg()
    assert walk(x, "150 155 149 150") == [(CHASED, D("136.60"), D(130)), (CHASED, D("139.35"), D(130)),
                                          (CHASED, D("142.15"), D(130))]
    assert x.is_open and x.move_stop(D(100)) == []  # its order is out already
    assert walk(x, "151 152 150 151") == [(STOPPED, D("151.50"), D(130))]  # the third raise did not help: at the market


@pytest.mark.req("BT-03")
def test_a_price_that_comes_back_to_the_waiting_order_fills_it_there():
    x = leg()  # limit 133.90; at 151 raised to 136.60; on the way down to 90 it passes 136.60
    assert walk(x, "150 151 90 95") == [(CHASED, D("136.60"), D(130)), (STOPPED, D("136.60"), D(130)),
                                        (REENTERED, D("94.75"), D(100))]  # already below 100: at the next price, 95
    y = leg()
    assert walk(y, "150 150 149 150")[-1] == (CHASED, D("142.15"), D(130))
    assert walk(y, "141 142 140 141") == [(STOPPED, D("141.50"), D(130))]  # opened below the limit


@pytest.mark.req("BT-03")
def test_a_raised_limit_that_reaches_the_price_fills():
    # opens at 134, above 133.90, then goes to 133.95: raised to 136.60, bought at 133.95 + 0.50
    assert walk(leg(), "134 136 133.95 135") == [(CHASED, D("136.60"), D(130)), (STOPPED, D("134.45"), D(130))]


@pytest.mark.req("BT-03")
@pytest.mark.tc("TC-B-07-5")
def test_a_stop_stays_below_the_days_upper_price_band():
    x = Leg("CE", Spec(leg_stop_pct=70.0), FILLS, TICK, D(100), highest=D(150))
    assert x.stop == D("149.95")
    assert walk(x, "140 149.95 139 145") == [(STOPPED, D("149.95"), D("149.95"))]  # no order can stand higher
    assert Leg("CE", Spec(), FILLS, TICK, D(100), highest=D(150)).stop == 130


@pytest.mark.req("BT-03")
@pytest.mark.tc("TC-B-07-4")
def test_no_stop_is_filled_at_its_trigger_with_the_usual_settings():
    for price in ("0.05", "0.60", "3", "17", "250", "1200"):
        x = leg(price, reentries=0)
        ((_, paid, level),) = walk(x, f"{price} {D(price) * 2} {price} {price}")
        assert level < paid <= max(level * D("1.03"), level + TICK) + TICK


@pytest.mark.tc("TC-B-06-4")
def test_stop_and_reentry_in_one_minute_stop_first():
    # 115 is nearer to 131 than to 60: up to 131 (stopped at 130), down to 60 (sold again at 100)
    x = leg()
    assert walk(x, "115 131 60 90") == [(STOPPED, D("130.50"), D(130)), (REENTERED, D("99.75"), D(100))]
    assert (x.is_open, x.used, x.sold, x.low) == (True, 1, D("99.75"), 60)
    assert x.stop == D("129.70")  # 99.75 x 1.30 = 129.675, up to the next 0.05


def test_the_low_before_the_high_does_not_sell_again():
    x = leg()  # down to 90 first, then up to 140: the stop comes after the low, and the close 135 is above 100
    assert walk(x, "95 140 90 135") == [(STOPPED, D("130.50"), D(130))]
    assert walk(x, "134 134 101 102") == []
    assert walk(x, "101 102 99.95 101") == [(REENTERED, D("99.75"), D(100))]  # a touch is enough, never at the low


def test_reentries_are_counted_and_end():
    x = leg(reentries=1)
    assert len(walk(x, "115 131 99 110", "110 131 98 100")) == 3  # stopped, sold again, stopped: not sold a third time
    assert not x.is_open and x.used == 1
    y = leg(reentries=2)
    assert [k for k, *_ in walk(y, "115 131 99 110", "110 131 98 100")] == [STOPPED, REENTERED, STOPPED, REENTERED]
    assert y.sold == D("99.75") and y.first == 100  # always at its FIRST sold price
    assert walk(leg(reentries=0), "115 131 60 90") == [(STOPPED, D("130.50"), D(130))]


def test_no_reentry_when_it_is_too_late_or_the_leg_is_closed():
    x = leg()
    walk(x, "120 140 119 135")
    assert walk(x, "101 101 90 95", may_reenter=False) == []
    assert walk(x, "95 96 90 95") == [(REENTERED, D("94.75"), D(100))]  # allowed again: at the open, 95 - 0.25
    y = leg()
    y.close()
    assert walk(y, "150 200 10 50") == [] and y.done


def test_reentry_below_the_high_since_the_stop():
    # Hamid's example: sold 100, stop 170, high 200, 20% below: again at 160; a new high of 220 makes that 176
    x = leg(leg_stop_pct=70.0, reentry_drop_pct=20.0)
    assert walk(x, "160 200 159 190") == [(STOPPED, D("170.50"), D(170))] and x.reentry_level() == 160
    assert walk(x, "195 220 194 200") == [] and x.reentry_level() == 176
    assert walk(x, "190 191 175 180") == [(REENTERED, D("175.75"), D(176))]
    assert x.stop == D("298.80")  # 175.75 x 1.70 = 298.775


def test_the_stop_counted_from_the_low_follows_it_down_only():
    # sold 100, stop 170; low 80: stop 136
    x = leg(leg_stop_pct=70.0, stop_from_low=True)
    assert walk(x, "100 101 80 90") == [] and x.stop == 136
    assert walk(x, "95 135.95 94 100") == [] and x.stop == 136
    assert walk(x, "100 140 99 120") == [(STOPPED, D("136.50"), D(136))]


def test_stopped_below_its_first_price_it_must_rise_above_it_first():
    x = leg(stop_from_low=True)  # sold 100, low 50, stop 65
    assert walk(x, "90 91 50 60") == [] and x.stop == 65
    assert walk(x, "60 70 59 62") == [(STOPPED, D("65.50"), D(65))]
    assert x.reentry_level() is None and walk(x, "62 99 40 50") == []  # 99 is not above 100
    assert walk(x, "99 105 98 104") == [] and x.reentry_level() == 100
    assert walk(x, "104 104 99 101") == [(REENTERED, D("99.75"), D(100))]


def test_a_stop_only_moves_down():
    x = leg(reentries=0)
    assert x.move_stop(D(140)) == [] and x.stop == 130
    assert [(e.kind, e.price) for e in x.move_stop(D(100))] == [(STOP_MOVED, 100)] and x.stop == 100
    assert walk(x, "100 101 99 100") == [(STOPPED, D("100.50"), D(100))]


def test_stopped_at_cost_it_is_sold_again_only_after_it_was_higher():
    x = leg()
    x.move_stop(D(100))
    assert walk(x, "99 100 98 98") == [(STOPPED, D("100.50"), D(100))]  # touched 100 and fell: it never came back to it
    assert walk(x, "98 101 97 98") == [(REENTERED, D("99.75"), D(100))]


def test_very_cheap_options_never_sell_for_nothing():
    x = leg("0.10")  # stop 0.13 -> 0.15, its limit 0.1545 -> 0.20
    assert x.stop == D("0.15")
    assert walk(x, "0.10 0.20 0.05 0.05") == [(STOPPED, D("0.20"), D("0.15")), (REENTERED, D("0.05"), D("0.10"))]
    with pytest.raises(ValueError, match="above 0"):
        x.visit(D(0), True, True)


@pytest.mark.tc("TC-B-06-5")
@pytest.mark.parametrize("spec", [{}, {"stop_from_low": True}, {"reentry_drop_pct": 20.0, "leg_stop_pct": 70.0},
                                  {"stop_from_low": True, "reentry_drop_pct": 10.0, "reentries": 5}])
def test_random_days_against_a_plain_second_calculation(spec):
    """A walk in steps of one tick, which knows nothing of levels between two prices, must find the same trades."""
    draw = random.Random(7)
    for _ in range(60):
        x, bars, price = leg(**{"reentries": 3, **spec}), [], 2000  # in ticks of 0.05
        for _ in range(40):
            open_ = max(4, price + draw.randint(-60, 60))
            high, low = open_ + draw.randint(0, 500), max(1, open_ - draw.randint(0, 500))
            price = draw.randint(low, high)
            bars.append((open_, high, low, price))
        found = walk(x, *(" ".join(str(p * TICK) for p in bar) for bar in bars))
        assert found == _plain(bars, Spec(**{"reentries": 3, **spec}))


def _plain(bars: list[tuple[int, int, int, int]], spec: Spec) -> list[tuple[str, D, D]]:
    """In ticks. `turn` marks the four prices of a bar, the only moments at which a limit is raised."""
    part, drop = 1 + D(str(spec.leg_stop_pct)) / 100, 1 - D(str(spec.reentry_drop_pct)) / 100
    first, slip = 2000, 10
    out: list[tuple[str, D, D]] = []
    is_open, stop, low, high, used, limit, tries, skip = True, ceil(first * part), first, 0, 0, 0, 0, False
    for o, h, lo, c in bars:
        prices, at = [(o, True, True)], o
        for goal in (*([h, lo] if h - o <= o - lo else [lo, h]), c):
            if at == goal:
                prices.append((at, False, True))
            while at != goal:
                at += 1 if goal > at else -1
                prices.append((at, False, at == goal))
        for n, (p, jumped, turn) in enumerate(prices):
            paid, before = 0, prices[n - 1][0] if n else 0
            if limit:
                if p <= limit:
                    paid = min(p + slip, limit)
                elif turn and tries == 3:
                    paid = p + slip
                elif turn:
                    tries, limit = tries + 1, ceil(limit * D("1.02"))
                    out.append((CHASED, limit * TICK, stop * TICK))
                    paid = min(p + slip, limit) if p <= limit else 0
            elif is_open and p >= stop:
                most = ceil(stop * D("1.03"))
                if jumped and p > most:
                    limit, tries = most, 0
                else:
                    paid = min((p if jumped else stop) + slip, most)
            elif is_open:
                low = min(low, p)
                if spec.stop_from_low:
                    stop = min(stop, ceil(low * part))
            if paid:
                out.append((STOPPED, paid * TICK, stop * TICK))
                skip = bool(limit) and not turn  # filled on the way down: sold again after this turn at the soonest
                is_open, high, limit = False, max(stop, p), 0
                continue
            if is_open:
                continue
            if skip:
                skip = not turn
                continue
            high = max(high, p)
            level = int(high * drop) if spec.reentry_drop_pct else (first if high > first else 0)
            if used < spec.reentries and level and p <= level and (p == level < before or jumped or turn):
                sold = max(1, p - 5)
                out.append((REENTERED, sold * TICK, level * TICK))
                is_open, used, stop, low = True, used + 1, ceil(sold * part), min(sold, p)
                if spec.stop_from_low:
                    stop = min(stop, ceil(low * part))
    return out
