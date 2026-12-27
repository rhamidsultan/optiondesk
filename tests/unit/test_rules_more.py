"""F-01a (#1): the tester's additions: exact case values the first tests leave out, and attempts to break the tables."""
import inspect
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal

import pytest

from optiondesk import rules
from optiondesk.reference import TableError, load_table
from optiondesk.rules import COLUMNS, RuleMissing, Rules, WrongBasis

pytestmark = pytest.mark.req("MKT-01")
tc = pytest.mark.tc
D = date.fromisoformat
HEAD = ",".join(COLUMNS)
STT = "stt_sell,TESTSEG,0.001,decimal,trade_date,2025-01-01,2026-03-31,,,s"
LOT = "lot_size,TESTIDX,25,int,expiry,2024-12-27,,,2024-12-26,s"


@pytest.fixture
def load(tmp_path):
    def load(*rows, head=HEAD):
        folder = tmp_path / "rules"
        folder.mkdir(exist_ok=True)
        (folder / "a.csv").write_text("\n".join([head, *rows]) + "\n", encoding="utf-8")
        return Rules(folder)
    return load


@tc("TC-F-01a-6")
def test_wrong_basis_with_the_key_of_the_case(load):
    with pytest.raises(WrongBasis) as e:
        load(STT).get("stt_sell", "TESTSEG", expiry=D("2026-04-07"), on=D("2026-04-01"))
    assert (e.value.name, e.value.basis) == ("stt_sell", "trade_date")


@tc("TC-F-01a-7")
def test_missing_contract_rule_carries_everything_asked(load):
    r = load("lot_size,TESTIDX,25,int,expiry,2024-01-01,2024-12-26,,,s")
    with pytest.raises(RuleMissing) as e:
        r.get("lot_size", "TESTIDX", expiry=D("2023-12-28"), on=D("2023-12-20"))
    assert e.value.args == ("lot_size", "TESTIDX", D("2023-12-20"), D("2023-12-28"))
    assert "default" not in inspect.signature(rules.get).parameters


@tc("TC-F-01a-4")
def test_the_expiry_picks_the_row_not_the_trade_date(load):
    """The rows of the case give 25 for A and for B, so they cannot show which of the two was used."""
    r = load("lot_size,TESTIDX,25,int,expiry,2024-01-01,2024-12-26,,,s",
             "lot_size,TESTIDX,50,int,expiry,2024-12-27,,,2024-12-26,s")
    assert r.get("lot_size", "TESTIDX", expiry=D("2025-01-30"), on=D("2024-12-26")) == 50


@tc("TC-F-01a-7")
def test_outside_the_trade_window_is_missing(load):
    with pytest.raises(RuleMissing):
        load(LOT).get("lot_size", "TESTIDX", expiry=D("2025-01-30"), on=D("2024-12-27"))


@tc("TC-F-01a-9")
@pytest.mark.parametrize("column,row", [
    ("valid_to", "x,k,1,int,trade_date,2025-01-01,2025-02-30,,,s"),
    ("traded_from", "x,k,1,int,expiry,2025-01-01,,2025-2-1,,s"),
    ("traded_to", "x,k,1,int,expiry,2025-01-01,,,20250201,s"),
    ("traded_to", "x,k,1,int,trade_date,2025-01-01,,,2025-02-01,s"),
    ("value", "x,k,2026-02-30,date,trade_date,2025-01-01,,,,s"),
    ("value", "x,k,NaN,decimal,trade_date,2025-01-01,,,,s"),
    ("value", "x,k,1_000,int,trade_date,2025-01-01,,,,s"),
    ("value", "x,k,65.0,int,trade_date,2025-01-01,,,,s"),
    ("value", "x,k,,text,trade_date,2025-01-01,,,,s"),
    ("source", "x,k,1,int,trade_date,2025-01-01,,,,  "),
    ("key", "x,,1,int,trade_date,2025-01-01,,,,s")])
def test_more_malformed_cells(load, column, row):
    with pytest.raises(TableError, match=rf"^a\.csv:3: column {column}: "):
        load("ok,k,1,int,trade_date,2025-01-01,,,,s", row)


@tc("TC-F-01a-8")
def test_overlap_is_found_in_any_row_order(load):
    with pytest.raises(TableError, match=r"a\.csv:2 and a\.csv:4 overlap"):
        load("x,k,1,int,trade_date,2025-07-01,,,,s", "x,k,2,int,trade_date,2024-01-01,2024-12-31,,,s",
             "x,k,3,int,trade_date,2025-01-01,2025-07-01,,,s")


@tc("TC-F-01a-1")
def test_columns_in_another_order_and_an_excel_mark_read_the_same(load):
    order = COLUMNS[::-1]
    cells = dict(zip(COLUMNS, STT.split(","), strict=True))
    r = load(",".join(cells[c] for c in order), head="\ufeff" + ",".join(order))
    assert r.get("stt_sell", "TESTSEG", on=D("2026-03-31")) == Decimal("0.001")


@tc("TC-F-01a-5")
def test_expiry_day_itself_trades_and_a_datetime_expiry_is_refused(load):
    r = load("lot_size,TESTIDX,75,int,expiry,2024-12-27,,,,s")
    assert r.get("lot_size", "TESTIDX", expiry=D("2025-01-30"), on=D("2025-01-30")) == 75
    with pytest.raises(TypeError):
        r.get("lot_size", "TESTIDX", expiry=datetime(2025, 1, 30), on=D("2025-01-30"))


@pytest.fixture
def product_tables(tmp_path, monkeypatch):
    """The module's own `rules.get`, over a made-up reference folder."""
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "a.csv").write_text(f"{HEAD}\n{STT}\n{LOT}\n")
    monkeypatch.setattr(rules, "DATA", tmp_path)
    rules.current.cache_clear()
    yield tmp_path
    rules.current.cache_clear()


@tc("TC-F-01a-10")
def test_the_public_get_works_next_to_a_broken_table_and_from_many_threads(product_tables):
    broken = product_tables / "market_events.csv"
    broken.write_text("date,kind,source\n2026-13-01,a,\n")
    with pytest.raises(TableError):
        load_table(broken, ["date"])
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(lambda _: rules.get("stt_sell", "TESTSEG", on=D("2026-03-31")), range(50)))
    assert set(got) == {Decimal("0.001")}
    assert rules.get("lot_size", "TESTIDX", expiry=D("2025-01-30"), on=D("2024-12-26")) == 25


@tc("TC-F-01a-9")
def test_a_bad_table_keeps_failing_until_it_is_mended(product_tables):
    path = product_tables / "rules" / "a.csv"
    good = path.read_text()
    path.write_text(good.replace("0.001", "O.001"))
    for _ in range(2):
        with pytest.raises(TableError, match=r"^a\.csv:2: column value"):
            rules.get("lot_size", "TESTIDX", expiry=D("2025-01-30"), on=D("2024-12-26"))
    path.write_text(good)
    assert rules.get("stt_sell", "TESTSEG", on=D("2026-03-31")) == Decimal("0.001")


@tc("TC-F-01a-9")
def test_line_number_of_a_row_whose_source_spans_two_lines(load):
    with pytest.raises(TableError, match=r"^a\.csv:2: column value"):
        load('x,k,7O,int,trade_date,2025-01-01,,,,"circular\n12"')
