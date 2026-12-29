"""The day filters of the straddle (PBI B-11, #34). The limits are the defaults of docs/STRATEGY.md: India VIX 10 to
25, not up more than 10%, NIFTY not opened more than 0.6% away from the close before, no event."""
from dataclasses import replace
from datetime import date
from decimal import Decimal as D

import pytest

from optiondesk.backtest.engine import Backtest
from optiondesk.backtest.filters import Morning, refusal
from optiondesk.prices.store import Store
from optiondesk.spec import Spec
from tests.price_files import any_day, fill, report

pytestmark = pytest.mark.req("STR-09", "MKT-08", "RISK-10")
tc = pytest.mark.tc
CALM = Morning(D("14"), D("14"), D("24000"), D("24000"), ())
DAY, BEFORE, EXPIRY = date(2026, 1, 22), date(2026, 1, 21), date(2026, 1, 27)


def why(spec: Spec | None = None, **changes) -> str:
    found = refusal(spec or Spec(), replace(CALM, **changes))
    return found.why if found else ""


@tc("TC-B-11-1")
@pytest.mark.parametrize("changes, reason", [
    ({}, ""),
    ({"vix": D("10")}, ""), ({"vix": D("9.99")}, "India VIX 9.99 is below 10"),
    ({"vix": D("25"), "vix_before": D("25")}, ""),
    ({"vix": D("25.01"), "vix_before": D("25")}, "India VIX 25.01 is above 25"),
    ({"vix": D("15.40")}, ""),
    ({"vix": D("15.41")}, "India VIX rose 10.1% since the close before, more than the 10% allowed"),
    ({"vix": D("11")}, ""),  # a fall is no reason
    ({"opening": D("24144")}, ""),
    ({"opening": D("24144.05")}, "NIFTY opened 0.60% above the close before, more than the 0.6% allowed"),
    ({"opening": D("23800")}, "NIFTY opened 0.83% below the close before, more than the 0.6% allowed"),
    ({"events": ("RBI policy decision",)}, "RBI policy decision"),
    ({"events": ("Union Budget", "RBI policy decision"), "vix": D("40")}, "Union Budget, RBI policy decision"),
])
def test_the_limits(changes, reason):
    assert why(**changes) == reason


@tc("TC-B-11-2")
@pytest.mark.parametrize("missing, reason", [
    ("vix", "India VIX is not known"), ("vix_before", "India VIX of the day before is not known"),
    ("opening", "the opening is not known"), ("close_before", "the close before is not known"),
    ("events", "the event calendar does not reach that day")])
def test_what_is_not_known_keeps_it_out_unless_its_filter_is_off(missing, reason):
    found = refusal(Spec(), replace(CALM, **{missing: None}))
    assert found.why == reason and not found.measured and refusal(Spec(), replace(CALM, vix=D(9))).measured
    assert refusal(any_day(), Morning()) is None


@pytest.mark.parametrize("off, changes", [
    ({"vix_jump_pct": 0.0}, {"vix": D("20")}), ({"max_gap_pct": 0.0}, {"opening": D("25000")}),
    ({"skip_events": False}, {"events": ("Union Budget",)}),
    ({"vix_max": 100.0}, {"vix": D("60"), "vix_before": D("60")})])
def test_each_filter_can_be_switched_off(off, changes):
    assert why(**changes) and not why(Spec(**off), **changes)


@pytest.fixture
def store(tmp_path) -> Store:
    """The day before ended at 24,000 and VIX at 14; then came the exchange's closing values, 24,010 and 14.2."""
    s = Store(tmp_path)
    for name, usual, closing in (("NIFTY", 24_000, 24_010), ("INDIAVIX", 14, 14.2)):
        price = f"CASE WHEN clock = '15:31' THEN {closing} ELSE {usual} END"
        fill(s, BEFORE, underlying=name, last="15:31", price=price)
    report(s, BEFORE)
    fill(s, DAY, price="CASE WHEN clock = '09:15' THEN 24050 ELSE 24020 END")
    fill(s, DAY, underlying="INDIAVIX", price="CASE WHEN clock < '09:20' THEN 14.5 ELSE 40 END")
    fill(s, DAY, expiry=EXPIRY, strikes=range(24_000, 24_050, 50), price="100")
    report(s, DAY, expiry=EXPIRY)
    return s


@tc("TC-B-11-3")
def test_a_day_is_judged_on_what_was_known_at_the_entry_time(store):
    day = Backtest(store, Spec()).day(DAY)
    # opened at 24,050 after a close of 24,010; VIX was 14.5 when the minute before 09:20 ended and leapt to 40 after it
    assert (day.state, day.gap, day.vix, day.events, day.filtered) == ("traded", D("0.17"), D("14.50"), (), False)
    left = Backtest(store, Spec(max_gap_pct=0.1)).day(DAY)
    assert (left.state, left.filtered) == ("left", True)
    assert left.reason == "NIFTY opened 0.17% above the close before, more than the 0.1% allowed"
    assert left.trades == () and left.net == 0
    assert Backtest(store, Spec(vix_jump_pct=2.0)).day(DAY).reason.startswith("India VIX rose 2.1% since")


@tc("TC-B-11-2")
def test_the_first_day_and_a_day_after_a_missing_one(store):
    fill(store, BEFORE, expiry=EXPIRY, strikes=range(24_000, 24_050, 50), price="100")
    report(store, BEFORE, expiry=EXPIRY)
    day = Backtest(store, Spec()).day(BEFORE)
    assert (day.state, day.filtered) == ("left", False)
    assert day.reason == "India VIX of the day before is not known"


def test_a_recording_without_its_first_minutes_still_has_an_opening(tmp_path):
    for late, reason in (("09:17", ""), ("09:19", ""), ("09:21", "the opening is not known")):
        s = Store(tmp_path / late.replace(":", ""))
        fill(s, BEFORE)
        report(s, BEFORE)
        fill(s, DAY, first=late)
        fill(s, DAY, expiry=EXPIRY, price="100")
        report(s, DAY, expiry=EXPIRY)
        assert Backtest(s, any_day(max_gap_pct=0.6)).day(DAY).reason == reason


@tc("TC-B-11-1")
@pytest.mark.parametrize("day, reason", [("2026-10-07", "RBI policy decision"), ("2024-09-30", "the event calendar")])
def test_events_come_from_the_dated_table(tmp_path, day, reason):
    s, d = Store(tmp_path), date.fromisoformat(day)
    report(s, d)
    assert Backtest(s, any_day(skip_events=True)).day(d).reason.startswith(reason)


@tc("TC-B-11-2")
@pytest.mark.parametrize("last, checked, reason", [
    ("15:29", {}, ""), ("15:27", {}, ""), ("15:26", {}, "the close before is not known"),
    ("15:29", {"options": 5_000}, "the close before is not known")])
def test_a_day_before_that_ended_early_or_is_missing_has_no_close(tmp_path, last, checked, reason):
    s = Store(tmp_path)
    fill(s, BEFORE, last=last)
    report(s, BEFORE, **checked)
    fill(s, DAY)
    fill(s, DAY, expiry=EXPIRY, price="100")
    report(s, DAY, expiry=EXPIRY)
    assert Backtest(s, any_day(max_gap_pct=0.6)).day(DAY).reason == reason
