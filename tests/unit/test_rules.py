"""F-01a (#1): market rules are read from dated tables. All rows here are made up (TESTIDX, TESTSEG)."""
import inspect
from datetime import date, datetime, time
from decimal import Decimal

import pytest

from optiondesk import rules
from optiondesk.reference import TableError, load_table
from optiondesk.rules import COLUMNS, RuleMissing, Rules, WrongBasis

pytestmark = pytest.mark.req("MKT-01")
tc = pytest.mark.tc
D = date.fromisoformat
STT = ["stt_sell,TESTSEG,0.001,decimal,trade_date,2025-01-01,2026-03-31,,,s",
       "stt_sell,TESTSEG,0.0015,decimal,trade_date,2026-04-01,,,,s"]
LOTS = ["lot_size,TESTIDX,25,int,expiry,2024-01-01,2024-12-26,,,s",
        "lot_size,TESTIDX,25,int,expiry,2024-12-27,,,2024-12-26,s",
        "lot_size,TESTIDX,75,int,expiry,2024-12-27,,2024-12-27,,s"]


@pytest.fixture
def make(tmp_path):
    def make(*rows, **files):
        folder = tmp_path / "rules"
        folder.mkdir(exist_ok=True)
        for name, lines in {"a": rows, **files}.items():
            (folder / f"{name}.csv").write_text("\n".join([",".join(COLUMNS), *lines]) + "\n")
        return Rules(folder)
    return make


@tc("TC-F-01a-1")
@tc("TC-F-01a-2")
def test_value_of_the_day_across_a_change(make):
    r = make(*STT)
    for day, want in (("2025-01-01", "0.001"), ("2026-03-31", "0.001"), ("2026-04-01", "0.0015"),
                      ("2099-12-31", "0.0015")):
        got = r.get("stt_sell", "TESTSEG", on=D(day))
        assert got == Decimal(want) and type(got) is Decimal


@tc("TC-F-01a-3")
@pytest.mark.parametrize("kind,text,want", [
    ("int", "65", 65), ("time", "15:40", time(15, 40)), ("date", "2026-01-20", date(2026, 1, 20)),
    ("bool", "true", True), ("bool", "false", False), ("text", "SL", "SL"), ("decimal", "-2.50", Decimal("-2.50"))])
def test_every_type(make, kind, text, want):
    got = make(f"x,k,{text},{kind},trade_date,2025-01-01,,,,s").get("x", "k", on=D("2025-01-01"))
    assert got == want and type(got) is type(want)


@tc("TC-F-01a-4")
def test_a_contract_rule_depends_on_expiry_and_trade_date(make):
    r = make(*LOTS)
    for expiry, on, want in (("2024-12-26", "2024-12-20", 25), ("2025-01-30", "2024-12-26", 25),
                             ("2025-01-30", "2024-12-27", 75), ("2025-01-30", "2025-01-30", 75)):
        assert r.get("lot_size", "TESTIDX", expiry=D(expiry), on=D(on)) == want


@tc("TC-F-01a-5")
def test_a_contract_does_not_trade_after_its_expiry(make):
    with pytest.raises(ValueError, match="no longer exists"):
        make(*LOTS).get("lot_size", "TESTIDX", expiry=D("2025-01-30"), on=D("2025-01-31"))


@tc("TC-F-01a-6")
def test_wrong_basis(make):
    r = make(*STT, *LOTS)
    for name, basis, dates in (("lot_size", "expiry", {"on": D("2025-01-02")}),
                               ("lot_size", "expiry", {"expiry": D("2025-01-30")}), ("lot_size", "expiry", {}),
                               ("stt_sell", "trade_date", {"expiry": D("2026-04-07"), "on": D("2026-04-01")})):
        with pytest.raises(WrongBasis) as e:
            r.get(name, "TESTIDX", **dates)
        assert e.value.args == (name, basis)


@tc("TC-F-01a-7")
def test_a_missing_rule_is_never_guessed(make):
    r = make(*STT, *LOTS, "gap,k,1,int,trade_date,2025-01-01,2025-06-30,,,s", "gap,k,2,int,trade_date,2025-07-02,,,,s",
             "closed,k,1,int,trade_date,2025-01-01,2025-12-31,,,s")
    for name, key, on in (("stt_sell", "TESTSEG", "2024-12-31"), ("stt_sell", "OTHER", "2025-06-01"),
                          ("nope", "k", "2025-06-01"), ("gap", "k", "2025-07-01"), ("closed", "k", "2026-01-01")):
        with pytest.raises(RuleMissing) as e:
            r.get(name, key, on=D(on))
        assert e.value.args == (name, key, D(on), None) and on in str(e.value)
    with pytest.raises(RuleMissing) as e:
        r.get("lot_size", "TESTIDX", expiry=D("2023-12-28"), on=D("2023-12-20"))
    assert e.value.expiry == D("2023-12-28")
    for f in (rules.get, Rules.get):
        assert set(inspect.signature(f).parameters) <= {"self", "name", "key", "on", "expiry"}


@tc("TC-F-01a-8")
def test_overlaps_are_refused(make):
    one = "x,k,1,int,trade_date,2025-01-01,2025-06-30,,,s"
    with pytest.raises(TableError, match=r"a\.csv:2 and b\.csv:2 overlap"):
        make(one, b=["x,k,2,int,trade_date,2025-06-30,,,,s"])
    make(one, b=["x,k,2,int,trade_date,2025-07-01,,,,s", "x,other,2,int,trade_date,2025-01-01,,,,s"])
    with pytest.raises(TableError, match="overlap"):
        make("x,k,1,int,trade_date,2025-01-01,,,,s", b=["x,k,2,int,trade_date,2025-07-01,,,,s"])
    make(*LOTS, b=[])
    with pytest.raises(TableError, match=r"a\.csv:3 and a\.csv:4 overlap"):
        make(LOTS[0], LOTS[1], LOTS[2].replace("2024-12-27,,s", "2024-12-26,,s"))


BAD = {
    "source": "x,k,1,int,trade_date,2025-01-01,,,,", "basis": "x,k,1,int,,2025-01-01,,,,s",
    "type": "x,k,1,,trade_date,2025-01-01,,,,s", "value": "x,k,,int,trade_date,2025-01-01,,,,s",
    "valid_from": "x,k,1,int,trade_date,,,,,s", "basis ": "x,k,1,int,trade,2025-01-01,,,,s",
    "type ": "x,k,1,float,trade_date,2025-01-01,,,,s", "value ": "x,k,7O,int,trade_date,2025-01-01,,,,s",
    "valid_from ": "x,k,1,int,trade_date,2026-02-30,,,,s", "valid_to": "x,k,1,int,trade_date,2025-01-02,2025-01-01,,,s",
    "traded_to": "x,k,1,int,expiry,2025-01-01,,2025-01-02,2025-01-01,s",
    "traded_from": "x,k,1,int,trade_date,2025-01-01,,2025-01-01,,s",
    "basis  ": "ok,k,1,int,expiry,2025-01-01,,,,s", "type  ": "ok,k2,1.5,decimal,trade_date,2025-01-01,,,,s",
    "value  ": "x,k,1e3,decimal,trade_date,2025-01-01,,,,s", "value   ": "x,k,25:00,time,trade_date,2025-01-01,,,,s",
    "value    ": "x,k,yes,bool,trade_date,2025-01-01,,,,s", "name": ",k,1,int,trade_date,2025-01-01,,,,s"}


@tc("TC-F-01a-9")
@pytest.mark.parametrize("column", BAD)
def test_a_malformed_row_names_file_line_and_column(make, column):
    with pytest.raises(TableError, match=rf"^b\.csv:3: column {column.strip()}: "):
        make("ok,k,1,int,trade_date,2025-01-01,,,,s", b=["fine,k,1,int,trade_date,2025-01-01,,,,s", BAD[column]])


def test_broken_files_are_refused(make, tmp_path):
    with pytest.raises(TableError, match=r"a\.csv:2: 9 cells"):
        make("x,k,1,int,trade_date,2025-01-01,,,s")
    (tmp_path / "rules" / "a.csv").write_text("name,key\nx,k\n")
    with pytest.raises(TableError, match=r"a\.csv:1: the columns must be"):
        Rules(tmp_path / "rules")
    with pytest.raises(TableError, match="no rule tables"):
        Rules(tmp_path / "elsewhere")


@pytest.mark.parametrize("name", ["b.CSV", "b.csv.txt", "more/b.csv"])
def test_a_file_that_would_be_skipped_is_refused(make, tmp_path, name):
    make(*STT)
    path = tmp_path / "rules" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text("x")
    with pytest.raises(TableError, match="only .csv files belong"):
        Rules(tmp_path / "rules")


def test_a_time_of_day_is_not_a_date(make):
    with pytest.raises(TypeError):
        make(*STT).get("stt_sell", "TESTSEG", on=datetime(2026, 4, 1, 9, 15))
    with pytest.raises(TypeError):
        make(*STT).get("stt_sell", "TESTSEG")


def test_the_source_comes_with_the_row(make):
    row = make(*STT).row("stt_sell", "TESTSEG", on=D("2026-04-01"))
    assert (row.source, row.where) == ("s", "a.csv:3")


@tc("TC-F-01a-10")
def test_other_tables_have_a_source_and_cannot_break_the_rules(make, tmp_path):
    path = tmp_path / "market_events.csv"
    path.write_text("date,kind,source\n2026-01-15,holiday,s\n")
    assert load_table(path, ["date"]) == [{"date": date(2026, 1, 15), "kind": "holiday", "source": "s"}]
    for text, why in (("date,kind,source\n2026-01-15,a,s\n2026-01-16,b,\n", r"market_events\.csv:3: column source"),
                      ("date,kind,source\n2026-13-01,a,s\n", r"market_events\.csv:2: column date"),
                      ("date,kind\n2026-01-15,a\n", r"market_events\.csv:1: there is no column source")):
        path.write_text(text)
        with pytest.raises(TableError, match=why):
            load_table(path, ["date"])
    assert make(*STT).get("stt_sell", "TESTSEG", on=D("2026-04-01")) == Decimal("0.0015")
