"""F-02a (#2): NIFTY's lot size, strike step and freeze quantity. Expected values: tests/golden, from NSE circulars."""
import csv
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from optiondesk import calendar, rules
from optiondesk.contracts import atm_strike_step, freeze_qty, lot_size, price_step
from optiondesk.expiries import expiries
from optiondesk.reference import DATA, TableError, load_table
from optiondesk.rules import COLUMNS, RuleMissing, Rules, WrongBasis

pytestmark = pytest.mark.req("MKT-01")
tc = pytest.mark.tc
D = date.fromisoformat
END = D("2026-12-31")
SOURCE = re.compile(r"NSE circular \S*\d\S* \d{4}-\d{2}-\d{2}(; start date assumed)?")
with (Path(__file__).parents[1] / "golden/nifty_contract_rules.csv").open() as f:
    GOLDEN = list(csv.DictReader(f))
SHIPPED = load_table(DATA / "rules/contracts.csv", ["valid_from"])


@pytest.fixture
def make(tmp_path):
    def make(*rows):
        (tmp_path / "a.csv").write_text("\n".join([",".join(COLUMNS), *rows]) + "\n")
        return Rules(tmp_path)
    return make


def too_small(lots, freeze, day):
    """Contracts whose lot is larger than one order may be; empty when all is well."""
    return [f"{day}: freeze {freeze} is less than the lot {lot} of {expiry}" for expiry, lot in lots if freeze < lot]


def bad_sources(rows):
    return [f"{r['name']} {r['valid_from']}: {r['source']}" for r in rows if not SOURCE.fullmatch(r["source"])]


@tc("TC-F-02a-1")
def test_every_trading_day_and_contract_has_its_values():
    day, asked = D("2023-01-02"), 0
    while day <= END:
        if calendar.is_trading("NSE", day):
            found = expiries("NIFTY", on=day, horizon_days=min(90, (END - day).days))
            lots = [(e.date, lot_size("NIFTY", expiry=e.date, on=day)) for e in found]
            assert not too_small(lots, freeze_qty("NIFTY", on=day), day)
            assert atm_strike_step("NIFTY", on=day) == 50
            asked += len(lots)
        day += timedelta(days=1)
    assert asked > 10_000


@tc("TC-F-02a-2")
def test_each_rule_is_asked_the_right_way():
    for name in ("freeze_qty", "atm_strike_step"):
        with pytest.raises(WrongBasis):
            rules.get(name, "NIFTY", expiry=D("2026-01-20"))
    with pytest.raises(WrongBasis):
        rules.get("lot_size", "NIFTY", on=D("2026-01-16"))


@tc("TC-F-02a-3")
def test_a_freeze_quantity_in_lots_is_noticed():
    assert too_small([(D("2025-03-27"), 75)], 24, D("2025-03-03")) == [
        "2025-03-03: freeze 24 is less than the lot 75 of 2025-03-27"]


@tc("TC-F-02a-4")
def test_a_contract_that_changes_lot_in_mid_life(make):
    table = make("lot_size,IDX,25,int,expiry,2025-03-27,2025-03-27,2024-06-01,2024-12-26,s",
                 "lot_size,IDX,75,int,expiry,2025-03-27,2025-03-27,2024-12-27,,s",
                 "lot_size,IDX,40,int,expiry,2025-04-03,2025-04-03,,,s")

    def lot(expiry, on):
        return lot_size("IDX", expiry=D(expiry), on=D(on), table=table)

    assert [lot("2025-03-27", d) for d in ("2024-12-26", "2024-12-27")] == [25, 75]
    assert [lot("2025-04-03", d) for d in ("2024-12-26", "2024-12-27")] == [40, 40]
    with pytest.raises(RuleMissing):
        lot("2025-03-27", "2024-05-31")


@tc("TC-F-02a-5")
@pytest.mark.parametrize("g", GOLDEN, ids=lambda g: f"{g['name']} {g['expiry']} on {g['on']}")
def test_the_values_in_the_circulars(g):
    on = D(g["on"])
    got = {"lot_size": lambda: lot_size("NIFTY", expiry=D(g["expiry"]), on=on),
           "atm_strike_step": lambda: atm_strike_step("NIFTY", on=on),
           "freeze_qty": lambda: freeze_qty("NIFTY", on=on)}[g["name"]]()
    assert got == int(g["value"])


@tc("TC-F-02a-5")
def test_both_sides_of_every_change_are_in_the_golden_file():
    """For a lot: the first and last contract of every row, and the first and last trade date of its window."""
    lines = {(g["name"], g["expiry"], g["on"]) for g in GOLDEN}
    contracts = [e.date for e in expiries("NIFTY", on=D("2023-01-02"), horizon_days=(END - D("2023-01-02")).days)]
    missing = []
    for r in SHIPPED:
        first, last = r["valid_from"], D(r["valid_to"]) if r["valid_to"] else END
        if r["name"] != "lot_size":
            days = [max(first, D("2023-01-02"))]
            if last < END:
                days.append(calendar.previous_trading_day("NSE", last + timedelta(days=1)))
            missing += [(r["name"], str(d)) for d in days if (r["name"], "", str(d)) not in lines]
            continue
        inside = [(expiry, on) for name, expiry, on in lines if name == "lot_size" and first <= D(expiry) <= last
                  and (r["traded_from"] or "0") <= on <= (r["traded_to"] or "9")]
        row = [d for d in contracts if first <= d <= last]
        edges = [row[0], row[-1]] if r["valid_to"] else [row[0]]
        missing += [("lot_size", str(first), str(d)) for d in edges if str(d) not in {expiry for expiry, _ in inside}]
        missing += [("lot_size", str(first), edge) for edge in (r["traded_from"], r["traded_to"])
                    if edge and edge not in {on for _, on in inside}]
    assert not missing


def test_a_lot_is_not_known_before_nse_announced_it():
    with pytest.raises(RuleMissing):  # 26 Mar 2026: the old Thursday of a quarterly that still had 75 that day
        lot_size("NIFTY", expiry=D("2026-03-26"), on=D("2025-07-01"))


@tc("TC-F-02a-7")
def test_a_weekly_of_january_2026():
    assert lot_size("NIFTY", expiry=D("2026-01-20"), on=D("2026-01-16")) == 65
    assert "NSE/FAOP/70616" in lot_size.__doc__


@tc("TC-F-02a-8")
def test_every_row_names_its_nse_circular():
    assert bad_sources(SHIPPED) == []
    for source in ("NSE 2024-10-18", "NSE circular 2024-10-18", "Zerodha support page 2024-10-20"):
        assert bad_sources([{"name": "lot_size", "valid_from": "2024-10-18", "source": source}]) == [
            f"lot_size 2024-10-18: {source}"]


def test_what_is_not_there_or_makes_no_sense_is_refused(make):
    for index, on in (("BANKNIFTY", "2026-01-16"), ("NIFTY", "2022-12-30")):
        with pytest.raises(RuleMissing):
            freeze_qty(index, on=D(on))
        with pytest.raises(RuleMissing):
            atm_strike_step(index, on=D(on))
    with pytest.raises(ValueError):
        lot_size("NIFTY", expiry=D("2026-01-20"), on=D("2026-01-21"))
    for value, kind in (("0", "int"), ("-75", "int"), ("75.0", "decimal")):
        table = make(f"freeze_qty,IDX,{value},{kind},trade_date,2025-01-01,,,,s")
        with pytest.raises(TableError, match="above 0"):
            freeze_qty("IDX", on=D("2025-01-01"), table=table)


def test_the_price_step():
    assert price_step("NFO", on=D("2026-12-29")) == Decimal("0.05")
    with pytest.raises(RuleMissing):
        price_step("BFO", on=D("2026-12-29"))
