"""Which days are traded, with which lot, expiry and hours (PBI B-09, #32). Prices are made up, the rules are not."""
from datetime import date, time

import pytest

from optiondesk.backtest.engine import Backtest
from optiondesk.prices.store import Store
from tests.price_files import any_day, fill, report

pytestmark = pytest.mark.req("BT-06", "DATA-10")
tc = pytest.mark.tc
D = date.fromisoformat
DAY, EXPIRY = D("2026-01-22"), D("2026-01-27")
NEAR = "NIFTY 2026-01-27"


def calm(store: Store, day: date, expiry: date, but: str = "TRUE", **how) -> None:
    last = "15:44" if day >= D("2026-12-07") else "15:39" if day >= D("2026-08-03") else "15:29"
    fill(store, day, price="24000")
    fill(store, day, expiry=expiry, strikes=range(24_000, 24_050, 50), price="100", last=last, but=but)
    report(store, day, expiry=expiry, **how)


def fault(instrument: str, kind: str = "spike", label: str = "fault", clock: str = "11:00") -> dict:
    return {"date": str(DAY), "instrument": instrument, "kind": kind, "label": label, "count": 1,
            "example": f"{DAY} {clock}"}


@tc("TC-B-09-1")
@pytest.mark.parametrize("day, expiry, lot", [
    ("2024-11-19", "2024-11-21", 25), ("2025-12-30", "2025-12-30", 75), ("2025-12-31", "2026-01-06", 65),
    ("2026-01-22", "2026-01-27", 65)])
def test_the_lot_is_that_of_the_contract(tmp_path, day, expiry, lot):
    calm(Store(tmp_path), D(day), D(expiry))
    found = Backtest(Store(tmp_path), any_day(lots=2)).day(D(day))
    assert (found.state, found.expiry, found.quantity) == ("traded", D(expiry), 2 * lot)


@tc("TC-B-09-5")
@pytest.mark.parametrize("day, min_dte, expiry", [
    ("2026-11-06", 0, "2026-11-09"), ("2026-11-09", 0, "2026-11-09"),  # Tuesday the 10th was a holiday
    ("2026-11-09", 1, "2026-11-17"), ("2026-11-06", 4, "2026-11-17"), ("2026-11-06", 3, "2026-11-09")])
def test_the_nearest_expiry_far_enough_away(tmp_path, day, min_dte, expiry):
    calm(Store(tmp_path), D(day), D(expiry))
    found = Backtest(Store(tmp_path), any_day(min_dte=min_dte)).day(D(day))
    assert (found.state, str(found.expiry)) == ("traded", expiry)


@tc("TC-B-09-2")
def test_closed_days_are_not_listed_and_unusable_ones_say_why(tmp_path):
    store = Store(tmp_path)
    calm(store, DAY, EXPIRY)
    calm(store, D("2026-01-21"), EXPIRY, options=5_000)
    calm(store, D("2026-01-23"), EXPIRY)
    (store.root / "dq" / "NIFTY" / "2026-01-23.json").unlink()
    fill(store, D("2026-01-27"), price="24000")
    report(store, D("2026-01-27"))  # said to be complete, but its options are not there
    days = list(Backtest(store, any_day()).run(D("2026-01-20"), D("2026-01-27")))
    assert [(str(d.date), d.state, d.reason) for d in days] == [
        ("2026-01-20", "left", "its prices are not here, or not checked"),
        ("2026-01-21", "left", "its prices are missing: only 51.2% of the option prices, "
                               "only 51.2% of the prices at the money"),
        ("2026-01-22", "traded", ""),
        ("2026-01-23", "left", "its prices are not here, or not checked"),
        ("2026-01-27", "left", "no price of both options at the entry time")]  # the 26th was a holiday
    assert not any(d.trades or d.net for d in days if d.state == "left")


@tc("TC-B-09-7")
@pytest.mark.parametrize("issues, reason", [
    ([], ""), ([fault(f"{NEAR} 24050 CE")], ""), ([fault("NIFTY 2026-02-03 24000 CE")], ""),  # not ours
    ([fault(f"{NEAR} 24000 CE")], "the call does not look right at 11:00"),
    ([fault(f"{NEAR} 24000 CE and PE", "parity")], "the call and the put do not look right at 11:00"),
    ([fault(f"{NEAR} options", "shifted")], "an option price does not look right at 11:00"),
    ([fault("NIFTY index", "flat")], "the index does not look right at 11:00"),
    ([fault("INDIAVIX index"), fault("NIFTY futures"), fault("NIFTY index", "outside_session")], ""),
])
def test_a_thin_day_is_used_unless_its_own_prices_are_wrong(tmp_path, issues, reason):
    store = Store(tmp_path)
    calm(store, DAY, EXPIRY, options=9_000, issues=issues)  # 92.3% of the options: thin
    day = Backtest(store, any_day()).day(DAY)
    assert (day.state, day.reason) == ("left" if reason else "traded", reason)


@tc("TC-I211-01-3")
@pytest.mark.parametrize("kind", ["index_apart", "parity"])
@pytest.mark.parametrize("clock, state", [("15:25", "left"), ("15:26", "traded")])
def test_prices_that_drift_apart_went_wrong_before_it_is_noticed(tmp_path, kind, clock, state):
    """A call that stands still from 15:10 is noticed at 15:18: the price at 15:15 was wrong too."""
    calm(Store(tmp_path), DAY, EXPIRY, issues=[fault(f"{NEAR} options", kind, clock=clock)])
    assert Backtest(Store(tmp_path), any_day()).day(DAY).state == state


@tc("TC-I211-01-3")
@pytest.mark.parametrize("clock, how, but, reason", [
    ("15:15", {}, "TRUE", "the index does not look right at 15:15"),  # it is closed in that minute
    ("15:16", {}, "TRUE", ""),
    ("15:16", {}, "clock NOT IN ('15:15', '15:16')", "the index does not look right at 15:16"),  # closed at 15:17
    ("15:18", {}, "clock NOT IN ('15:15', '15:16')", ""),
    ("14:31", {"exit_time": time(14, 30)}, "TRUE", ""),
    ("15:14", {}, "TRUE", "the index does not look right at 15:14"),
])
def test_what_is_wrong_after_the_exit_does_not_cost_the_day(tmp_path, clock, how, but, reason):
    store = Store(tmp_path)
    calm(store, DAY, EXPIRY, but, issues=[fault("NIFTY index", "flat", clock=clock)])
    day = Backtest(store, any_day(**how)).day(DAY)
    assert (day.state, day.reason) == ("left" if reason else "traded", reason)
    assert bool(day.trades) != bool(reason)


@tc("TC-B-09-7")
@pytest.mark.parametrize("options", [9_000, 9_750])
@pytest.mark.parametrize("last, state", [("11:04", "traded"), ("11:05", "left")])
def test_a_stop_that_could_not_be_seen_for_long_costs_the_day_also_a_complete_one(tmp_path, options, last, state):
    store = Store(tmp_path)
    calm(store, DAY, EXPIRY, f"NOT (clock BETWEEN '11:00' AND '{last}' AND \"right\" = 'CE')", options=options)
    day = Backtest(store, any_day()).day(DAY)
    assert day.state == state and day.unseen == int(last[-1]) + 1
    if state == "left":
        assert day.reason == "no price of an option it had sold for 6 minutes" and day.trades == ()


@tc("TC-B-09-3")
def test_a_hole_on_a_complete_day_is_counted_and_an_order_waits(tmp_path):
    store = Store(tmp_path)
    calm(store, DAY, EXPIRY, "clock NOT IN ('11:00', '15:15', '15:16')")
    day = Backtest(store, any_day()).day(DAY)
    assert (day.unseen, day.waited) == (1, 4)  # both legs waited two minutes to be closed
    assert {f"{t.at:%H:%M} {t.reason}" for t in day.trades} == {"09:20 entry", "15:17 square-off"}


@tc("TC-B-09-6")
def test_a_leg_open_when_its_contract_stops_is_closed_at_its_last_price(tmp_path):
    """Since 7 Dec 2026 a contract stops at 15:30 on its last day; there is no settlement price in the store."""
    store, day = Store(tmp_path), D("2026-12-29")
    calm(store, day, day)
    found = Backtest(store, any_day(exit_time=time(15, 40))).day(day)
    assert [(f"{t.at:%H:%M}", t.reason) for t in found.trades[2:]] == [("15:29", "last price of the day")] * 2


def test_a_session_at_another_hour_is_left_alone(tmp_path):
    store, muhurat = Store(tmp_path), D("2025-10-21")  # 13:45 to 14:45
    fill(store, muhurat, first="13:45", last="14:44")
    report(store, muhurat)
    assert Backtest(store, any_day()).day(muhurat).reason == "these options were not traded at the entry time"


def test_a_day_without_rules_is_left_alone(tmp_path):
    left = Backtest(Store(tmp_path), any_day(underlying="SENSEX")).day(DAY)
    assert left.reason.startswith("a market rule is not known")
