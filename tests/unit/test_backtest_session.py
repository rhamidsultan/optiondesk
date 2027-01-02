"""A day of the straddle by hand (PBI B-10, #33; docs/STRATEGY.md). One lot of 10 units, every order costs ₹1."""
import re
from datetime import datetime, time, timedelta
from decimal import Decimal as D

import pytest

from optiondesk import settings
from optiondesk.backtest.cycle import Prices
from optiondesk.backtest.leg import STOP_MOVED
from optiondesk.backtest.session import Session
from optiondesk.settings import Fills
from optiondesk.spec import Spec

pytestmark = pytest.mark.req("STR-01")
tc = pytest.mark.tc
FILLS = Fills(D("0.50"), D("0.25"), D(3), 5, 5)
CALM = "100 100 100 100"


def session(**spec) -> Session:
    return Session(Spec(**spec), FILLS, D("0.05"), 10, lambda side, price: 100)


def bar(text: str | None) -> Prices | None:
    return Prices(*map(D, text.split())) if text else None


def run(s: Session, calls: dict[str, str | None], puts: dict[str, str | None], first: str = "09:15",
        last: str = "15:29") -> Session:
    """A day at 100 and 100, except in the minutes that are named."""
    at, end = (datetime.fromisoformat(f"2026-01-22T{t}") for t in (first, last))
    while at <= end:
        clock = f"{at:%H:%M}"
        s.minute(at, {"CE": bar(calls.get(clock, CALM)), "PE": bar(puts.get(clock, CALM))})
        at += timedelta(minutes=1)
    s.finish(end)
    return s


def told(s: Session) -> list[str]:
    return [f"{t.at:%H:%M} {t.side} {t.right} {t.price} {t.reason}" for t in s.trades]


SOLD = ["09:20 sell CE 99.75 entry", "09:20 sell PE 99.75 entry"]  # stops at 129.675 -> 129.70


@tc("TC-B-10-1")
def test_a_calm_day():
    s = run(session(), {}, {})
    assert told(s) == [*SOLD, "15:15 buy CE 100.25 square-off", "15:15 buy PE 100.25 square-off"]
    # sold 199.50, bought 200.50: 10 units lose Rs 10, of which all is slippage; four orders cost Rs 4
    assert (s.gross, s.slippage, s.charges, s.net) == (-1000, 1000, 400, -1400)
    assert s.over and not s.skipped and s.waited == 0


@tc("TC-B-10-2", "TC-B-10-3")
def test_a_stop_the_other_to_cost_and_a_reentry():
    s = run(session(), {"10:00": "100 130 100 125", "10:01": "125 126 95 96"}, {"10:00": "100 100 80 80"})
    # 10:00 the call stops at 129.70 (+0.50) and the put's stop comes to its sold price, 99.75, from 10:01 on;
    # at 10:01 the put is back at 100: it opens above its stop. The call falls to its first price, 99.75, and is sold.
    # The put stays out: its price never came down to 99.75 again.
    assert told(s) == [*SOLD, "10:00 buy CE 130.20 stopped", "10:01 buy PE 100.50 stopped",
                       "10:01 sell CE 99.50 sold again", "15:15 buy CE 100.25 square-off"]
    assert [(f"{at:%H:%M}", e.right, e.kind, e.price) for at, e in s.log] == [("10:00", "PE", STOP_MOVED, D("99.75"))]
    assert s.cycle.legs["CE"].stop == D("129.35")  # 99.50 x 1.30
    assert s.gross == 10 * (9975 + 9975 - 13020 - 10050 + 9950 - 10025)


@tc("TC-B-10-3")
@pytest.mark.parametrize("at, again", [("13:59", True), ("14:00", False)])
def test_no_reentry_from_the_last_entry_time_on(at, again):
    minutes = {f"{h}:{m:02d}": "125 125 125 125" for h in range(10, 16) for m in range(60)}
    s = run(session(trail_to_cost=False), minutes | {"10:00": "100 130 100 125", at: "125 125 90 91"}, {})
    assert (f"{at} sell CE 99.50 sold again" in told(s)) == again


@tc("TC-B-10-4")
def test_the_day_stop_closes_at_the_next_price():
    # both at 100: closing them now would leave 2 x (99.75 - 100.25) x 10 - 4 orders = -14; then each rupee costs Rs 10
    s = run(session(day_stop=100.0), {"09:30": "100 110 100 108.55", "09:31": "108.55 108.65 108.55 108.65",
                                      "09:32": "111 120 80 90"}, {})
    # 09:30: -14 - 85.50 = -99.50; 09:31: -14 - 86.50 = -100.50, so everything is bought at 09:32's first price
    assert told(s) == [*SOLD, "09:32 buy CE 111.25 day stop", "09:32 buy PE 100.25 day stop"]
    assert s.over and s.net == s.gross - 400


@tc("TC-B-10-4")
def test_the_day_target_and_exactly_the_limit():
    # the call at 80.70: -14 + 193 = 179, exactly the target
    s = run(session(day_target=179.0), {"11:00": "100 100 80.70 80.70", "11:01": "81 82 81 82"}, {})
    assert told(s)[2:] == ["11:01 buy CE 81.25 day target", "11:01 buy PE 100.25 day target"]
    s = run(session(day_target=179.01), {"11:00": "100 100 80.70 80.70", "11:01": "81 82 81 82"}, {})
    assert "day target" not in " ".join(told(s))


@tc("TC-B-10-8")
@pytest.mark.parametrize("day_stop, then", [
    (310.0, ["10:01 buy PE 100.25 day stop"]),
    (330.0, ["10:00 sell CE 99.50 sold again", "15:15 buy CE 100.25 square-off", "15:15 buy PE 100.25 square-off"])])
def test_the_day_stop_wins_over_a_reentry_at_the_same_price(day_stop, then):
    # the call: 100, 99.75, up to 130 (stopped) and 99.75 as the minute's last price, where it would be sold again. Then
    # the day stands at 10 x (99.75 + 99.75 - 130.20) - 10 x 100.25 to close the put - 4 orders = -313.50
    s = run(session(day_stop=day_stop, trail_to_cost=False), {"10:00": "100 130 99.75 99.75"}, {})
    assert told(s)[2:] == ["10:00 buy CE 130.20 stopped", *then]


def test_after_a_day_limit_nothing_is_sold_again():
    s = run(session(day_stop=300.0, trail_to_cost=False), {"10:00": "100 131 100 130"}, {})
    assert told(s)[2:] == ["10:00 buy CE 130.20 stopped", "10:01 buy PE 100.25 day stop"]  # the call is at 100 again


@tc("TC-B-10-6")
def test_a_late_start_and_a_missing_entry_price():
    late = run(session(), {}, {}, first="09:21")
    assert late.trades == [] and late.skipped == "started after the entry time"
    gone = {f"09:{m}": None for m in range(20, 26)}
    s = run(session(), {k: None for k in list(gone)[:5]}, {})
    assert told(s)[:2] == ["09:25 sell CE 99.75 entry", "09:25 sell PE 99.75 entry"] and s.waited == 5
    s = run(session(), {}, gone)
    assert s.trades == [] and s.skipped == "no price of both options at the entry time" and s.net == 0


def test_a_leg_without_a_price_at_the_end_waits_and_is_never_left_open():
    s = run(session(), {"15:15": None, "15:16": None, "15:17": "104 105 104 105"}, {})
    assert told(s)[2:] == ["15:15 buy PE 100.25 square-off", "15:17 buy CE 104.25 square-off"] and s.waited == 2
    s = run(session(), {f"15:{m}": None for m in range(15, 30)} | {"15:14": "103 103 103 103"}, {})
    assert told(s)[2:] == ["15:15 buy PE 100.25 square-off", "15:29 buy CE 103.25 last price of the day"]
    assert s.net == 10 * (9975 + 9975 - 10025 - 10325) - 400


@tc("TC-I232-01-2")
def test_the_running_result_is_what_closing_now_would_leave():
    s = session()
    run_to = datetime.fromisoformat("2026-01-22T09:20")
    s.minute(run_to, {"CE": bar("100 100 90 90"), "PE": bar("100 105 100 104")})
    assert s.net == 10 * (9975 + 9975 - 9025 - 10425) - 400 and s.is_open("CE")


@tc("TC-I232-01-1")
@pytest.mark.real_fills
def test_an_ordinary_order_costs_half_the_measured_distance():
    fills = settings.fills()
    assert [str(fills.market(D(p))) for p in ("0.05", "50", "50.05", "100", "100.05", "150.05", "200.05", "300.05",
                                              "400.05", "9000")] == [
        "0.05", "0.05", "0.10", "0.10", "0.20", "0.25", "0.40", "0.60", "0.80", "0.80"]
    s = Session(Spec(), fills, D("0.05"), 10, lambda side, price: 100)
    run(s, {"15:15": "40 40 40 40"}, {"15:15": "220 220 220 220", "15:14": "100 100 100 100"})
    assert told(s) == ["09:20 sell CE 99.90 entry", "09:20 sell PE 99.90 entry", "15:15 buy CE 40.05 square-off",
                       "15:15 buy PE 220.40 square-off"]


@tc("TC-I232-01-1")
@pytest.mark.parametrize("table", ["[]", "[[50, 0.05], [50, 0.10]]", "1", "[[50, 0.10], [100, 0.05]]",
                                   "[[50, -0.05]]", "[[50]]", '[["a", 0.1]]',
                                   "[50, 0.05]"])
def test_a_table_that_cannot_be_is_refused(tmp_path, table):
    (tmp_path / "s.toml").write_text(re.sub(r"market_slippage = .*", f"market_slippage = {table}",
                                            settings.FILE.read_text()))
    with pytest.raises(settings.SettingsError):
        settings.load_fills(tmp_path / "s.toml")


def test_minutes_in_which_a_stop_could_not_be_seen():
    s = run(session(), {f"11:{m:02d}": None for m in range(7)}, {f"11:{m:02d}": None for m in range(5, 9)})
    assert s.unseen == 9 and s.waited == 0
    # the call is out from 10:00 on: what it does without a trade no longer matters
    day = {"10:00": "100 130 100 125"} | {f"{h}:{m:02d}": None for h in (11, 12) for m in range(60)}
    assert run(session(reentries=0), day, {}).unseen == 0


def test_the_wait_for_an_entry_ends_with_the_time_for_entries():
    s = run(session(entry_time=time(15, 12), last_entry_time=time(15, 14), exit_time=time(15, 15)),
            {"15:12": None, "15:13": None}, {})
    assert s.trades == [] and s.skipped == "no price of both options at the entry time"
