"""The second calculation (PBI B-16, #39) and the engine, on days that jump, stand still and have holes."""
from dataclasses import replace
from datetime import time

import pytest

from optiondesk import settings
from optiondesk.backtest.engine import Backtest, Day
from optiondesk.backtest.recheck import differences, plain_day
from tests.price_files import any_day
from tests.wild_days import DAY, store_of

pytestmark = pytest.mark.req("BT-13", "STR-01")
tc = pytest.mark.tc
SPECS = [
    any_day(), any_day(reentries=4, last_entry_time=time(15, 0)), any_day(trail_to_cost=False, reentries=2),
    any_day(stop_from_low=True, reentries=3), any_day(leg_stop_pct=15.0, reentries=5, reentry_drop_pct=8.0),
    any_day(stop_from_low=True, reentry_drop_pct=20.0, reentries=3, leg_stop_pct=70.0),
    any_day(day_stop=4000.0, reentries=5, trail_to_cost=False), any_day(day_target=2500.0, reentries=5),
    any_day(day_stop=60000.0, day_target=60000.0, lots=30, reentries=2), any_day(exit_time=time(15, 29), reentries=2),
]


def deals(day: Day) -> list[tuple[str, str, str, int]]:
    return [(f"{t.at:%H:%M}", t.right, t.side, int(t.price * 20)) for t in day.trades]


@tc("TC-B-16-1")
@pytest.mark.parametrize("number", range(len(SPECS)))
def test_both_calculations_make_the_same_trades(tmp_path, number):
    kinds = set()
    for seed in range(6):
        wild, folder = (0.01, 0.03, 0.08, 0.2)[seed % 4], tmp_path / str(seed)
        folder.mkdir()
        store = store_of(folder, seed * 100 + number, wild)
        day = Backtest(store, SPECS[number]).day(DAY)
        assert day.state == "traded", day.reason
        engine, plain = deals(day), plain_day(store, SPECS[number], settings.fills(), day)
        assert engine == plain, (seed, day.moves)
        assert differences(store, SPECS[number], settings.fills(), [day]) == (1, [])
        kinds |= {t.reason for t in day.trades}
    assert {"entry", "stopped"} <= kinds and ("sold again" in kinds or not SPECS[number].reentries)


@tc("TC-B-16-2")
def test_a_difference_names_the_day_the_leg_and_both_results(tmp_path):
    store = store_of(tmp_path, 1, 0.03)
    day = Backtest(store, any_day()).day(DAY)
    first = day.trades[0]
    wrong = replace(day, trades=(replace(first, price=first.price + 1), *day.trades[1:]))
    looked, ((found),) = differences(store, any_day(), settings.fills(), [wrong])
    assert looked == 1 and (found.day, found.right, found.engine - found.plain) == (str(DAY), "CE", 65 * 100)
    assert "09:20 sell" in found.trades
    other = replace(day, strike=23_550 if day.strike == 23_500 else 23_500)
    assert differences(store, any_day(), settings.fills(), [other])[1][0].right == "strike"


@tc("TC-B-16-1")
def test_the_sample_is_the_same_every_time(tmp_path):
    store = store_of(tmp_path, 1, 0.03)
    day = Backtest(store, any_day()).day(DAY)
    many = [day] * 50
    assert differences(store, any_day(), settings.fills(), many, count=3) == (3, [])
    assert differences(store, any_day(), settings.fills(), [replace(day, state="left")] * 5) == (0, [])
