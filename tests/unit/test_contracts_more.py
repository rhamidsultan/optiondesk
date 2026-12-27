"""F-02a (#2), written by the tester: NIFTY against a second reading of the circulars, which uses none of the tables."""
import threading
from datetime import date, datetime, timedelta

import pytest
import test_contracts as shipped

from optiondesk import calendar, rules
from optiondesk.contracts import atm_strike_step, freeze_qty, lot_size
from optiondesk.expiries import expiries
from optiondesk.rules import RuleMissing

pytestmark = pytest.mark.req("MKT-01")
tc = pytest.mark.tc
START, END = date(2023, 1, 2), date(2026, 12, 31)
# Quarterly contracts, which are listed long before the 90 days of expiries()
QUARTERLY = [date(2024, 6, 27), date(2024, 12, 26), date(2025, 3, 27), date(2025, 6, 26), date(2025, 12, 30),
             date(2026, 3, 30), date(2026, 6, 30), date(2026, 12, 29)]


def expected_lot(expiry, on):
    """NSE/FAOP/61415, 64625 and 70616, as rules. Only quarterly contracts change in mid-life after April 2024."""
    if expiry <= date(2024, 4, 25) or on <= date(2024, 4, 25):
        return 50
    if expiry <= date(2024, 12, 26) or expiry == date(2025, 1, 30):
        return 25
    if expiry in QUARTERLY and on <= date(2024, 12, 26):
        return 25
    if expiry <= date(2025, 12, 30):
        return 75
    return 75 if expiry in QUARTERLY and on <= date(2025, 12, 30) else 65


def expected_freeze(on):
    return 3510 if date(2026, 10, 5) <= on < date(2026, 11, 2) else 1800


def trading_days():
    days = (START + timedelta(days=n) for n in range((END - START).days + 1))
    return [d for d in days if calendar.is_trading("NSE", d)]


@tc("TC-F-02a-1")
@tc("TC-F-02a-4")
def test_every_lot_agrees_with_a_second_reading_of_the_circulars():
    wrong, asked = [], 0
    for on in trading_days():
        listed = {e.date for e in expiries("NIFTY", on=on, horizon_days=min(90, (END - on).days))}
        for expiry in listed | {q for q in QUARTERLY if q >= on}:
            got, want = lot_size("NIFTY", expiry=expiry, on=on), expected_lot(expiry, on)
            asked += 1
            if got != want:
                wrong.append(f"{expiry} on {on}: {got}, not {want}")
    assert asked > 10_000
    assert not wrong, f"{len(wrong)} wrong, first: {wrong[:5]}"


@tc("TC-F-02a-1")
def test_every_freeze_quantity_and_step_agrees():
    days = trading_days()
    assert len(days) > 950
    assert [d for d in days if freeze_qty("NIFTY", on=d) != expected_freeze(d)] == []
    assert [d for d in days if atm_strike_step("NIFTY", on=d) != 50] == []


@tc("TC-F-02a-5")
@pytest.mark.parametrize("name,expiry,on", [
    ("lot_size", "2025-03-27", "2024-04-25"), ("lot_size", "2025-03-27", "2024-04-26"),
    ("lot_size", "2025-03-27", "2024-12-26"), ("lot_size", "2025-03-27", "2024-12-27"),
    ("lot_size", "2026-03-30", "2025-12-30"), ("lot_size", "2026-03-30", "2025-12-31"),
    ("freeze_qty", "", "2026-10-01"), ("freeze_qty", "", "2026-10-05"),
    ("freeze_qty", "", "2026-10-30"), ("freeze_qty", "", "2026-11-02"),
])
def test_a_change_without_its_golden_line_is_noticed(monkeypatch, name, expiry, on):
    """Each is the only line for that side of a change, so the completeness test must fail without it."""
    rest = [g for g in shipped.GOLDEN if (g["name"], g["expiry"], g["on"]) != (name, expiry, on)]
    assert len(rest) == len(shipped.GOLDEN) - 1
    monkeypatch.setattr(shipped, "GOLDEN", rest)
    try:
        shipped.test_both_sides_of_every_change_are_in_the_golden_file()
    except AssertionError as e:
        assert name in str(e)
    else:
        pytest.fail(f"nobody notices that the golden line {name} {expiry} on {on} is gone")


def test_odd_questions_are_refused():
    day = date(2026, 1, 16)
    for index in ("nifty", "NIFTY ", "", "FINNIFTY", "SENSEX"):
        with pytest.raises(RuleMissing):
            lot_size(index, expiry=date(2026, 1, 20), on=day)
    with pytest.raises(TypeError):
        freeze_qty("NIFTY", on=datetime(2026, 1, 16, 9, 15))
    with pytest.raises(TypeError):
        lot_size("NIFTY", expiry="2026-01-20", on=day)
    with pytest.raises(RuleMissing):
        lot_size("NIFTY", expiry=date(2022, 12, 29), on=date(2022, 12, 28))


def test_first_lookups_from_many_threads_agree():
    rules.current.cache_clear()
    got, gate = [], threading.Barrier(8)

    def ask():
        gate.wait()
        got.append(lot_size("NIFTY", expiry=date(2026, 1, 20), on=date(2026, 1, 16)))

    threads = [threading.Thread(target=ask) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert got == [65] * 8
