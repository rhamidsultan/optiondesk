"""F-03 (#3): the tester's cases; expected values come from the issue, not from the code."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time

import pytest

from optiondesk import calendar as cal
from optiondesk.reference import TableError
from optiondesk.rules import COLUMNS, RuleMissing, Rules

pytestmark = pytest.mark.req("MKT-03")
tc = pytest.mark.tc
D, T = date.fromisoformat, time.fromisoformat
HEADS = {"years": "exchange,year,first_day,last_day,source", "holidays": "exchange,date,name,source",
         "special_sessions": "exchange,date,kind,segment,pre_open,open,close,source"}
Y25, Y26 = "TST,2025,2025-01-01,2025-12-31,s", "TST,2026,2026-01-01,2026-12-31,s"
HOLIDAY = "TST,2025-12-25,x,s"


@pytest.fixture
def make(tmp_path):
    def make(years=(Y25,), holidays=(HOLIDAY,), special=(), times=(), heads=None):
        special = [",".join([*r.split(",")[:4], "", *r.split(",")[4:]]) for r in special]  # no pre-open
        for name, rows in (("years", years), ("holidays", holidays), ("special_sessions", special)):
            head = (heads or {}).get(name, HEADS[name])
            (tmp_path / f"{name}.csv").write_text("\n".join([head, *rows]) + "\n")
        folder = tmp_path / "rules"
        folder.mkdir(exist_ok=True)
        (folder / "a.csv").write_text("\n".join([",".join(COLUMNS), *times]) + "\n")
        return cal.Calendar(tmp_path, lambda: Rules(folder))
    return make


def row(name, key, value, since="2025-01-01", until=""):
    return f"{name},{key},{value},time,trade_date,{since},{until},,,s"


# --- the cases of the issue

@tc("TC-F-03-1")
def test_nse_holidays_are_closed_and_a_special_session_is_open(make):
    assert not cal.is_trading("NSE", D("2026-01-15"))
    assert not cal.is_trading("NSE", D("2026-01-26"))
    for kind in ("budget", "muhurat", "other"):
        c = make(special=[f"TST,2025-02-01,{kind},FO,09:15,15:30,s", f"TST,2025-12-25,{kind},FO,18:00,19:00,s"])
        assert c.is_trading("TST", D("2025-02-01"))  # a Saturday
        assert c.is_trading("TST", D("2025-12-25"))  # a holiday
        assert not c.is_trading("TST", D("2025-02-02"))


@tc("TC-F-03-7")
def test_a_mock_session_stays_closed_on_a_weekend_and_a_holiday(make):
    c = make(special=["TST,2025-02-01,mock,FO,09:15,15:30,s", "TST,2025-12-25,mock,FO,09:15,15:30,s"])
    for d in ("2025-02-01", "2025-12-25"):
        assert not c.is_trading("TST", D(d))
        with pytest.raises(cal.NotTradingDay):
            c.session("TST", "FO", D(d))


def test_bse_is_unknown_until_its_table_exists():
    for ask in (lambda d: cal.is_trading("BSE", d), lambda d: cal.session("BSE", "FO", d),
                lambda d: cal.previous_trading_day("BSE", d)):
        for d in ("2026-01-26", "2026-01-27", "2026-01-25"):  # holiday, weekday, Sunday
            with pytest.raises(RuleMissing):
                ask(D(d))


@tc("TC-F-03-5")
def test_fo_on_4_august_2026():
    s = cal.session("NSE", "FO", D("2026-08-04"))
    assert (s.open, s.close) == (T("09:15"), T("15:40"))


@tc("TC-F-03-2")
def test_the_closing_auction_starts_on_3_august_2026():
    new, old = cal.session("NSE", "CM", D("2026-08-03")), cal.session("NSE", "CM", D("2026-07-31"))
    assert (new.auction, new.index_frozen_from) == ((T("15:15"), T("15:35")), T("15:15"))
    assert (old.auction, old.index_frozen_from) == (None, None)
    assert cal.session("NSE", "FO", D("2026-08-03")).close == T("15:40")
    assert cal.session("NSE", "FO", D("2026-07-31")).close != T("15:40")


@pytest.mark.req("MKT-11")
@tc("TC-F-03-3")
def test_square_off_changes_on_the_day_and_raises_before(make):
    c = make(times=["square_off,zerodha|FO,15:20,time,trade_date,2025-06-02,2025-06-30,,,page A",
                    "square_off,zerodha|FO,15:26,time,trade_date,2025-07-01,,,,page B"])
    days = [D("2025-06-30"), D("2025-07-01")]
    got = [(r.value, r.source) for r in (c.square_off("zerodha", "FO", d, "TST") for d in days)]
    assert got == [(T("15:20"), "page A"), (T("15:26"), "page B")]
    for broker, segment, d in (("zerodha", "FO", "2025-05-30"), ("zerodha", "CM", "2025-07-01"),
                               ("other", "FO", "2025-07-01")):
        with pytest.raises(RuleMissing):
            c.square_off(broker, segment, D(d), "TST")


@tc("TC-F-03-4")
def test_only_the_listed_years_answer_and_a_weekend_is_no_exception():
    for d in ("2022-12-31", "2027-01-01", "2027-01-02", "2027-01-26"):
        with pytest.raises(RuleMissing):
            cal.is_trading("NSE", D(d))
        with pytest.raises(RuleMissing):
            cal.session("NSE", "CM", D(d))
    assert cal.is_trading("NSE", D("2026-12-31"))
    assert not cal.is_trading("NSE", D("2023-01-01"))


# --- trying to break it

@tc("TC-F-03-4")
def test_a_year_named_in_years_but_without_one_holiday_is_not_all_open(make):
    """The next year added to years.csv and its holidays forgotten: Republic Day would be a trading day."""
    with pytest.raises((TableError, RuleMissing)):
        make(years=[Y25, Y26]).is_trading("TST", D("2026-01-26"))


def test_a_budget_day_has_the_pre_open_of_its_circular():
    """AC2; rules/sessions.csv cites the budget-day circular itself (NSE/CMTR/72349) for 09:00."""
    assert cal.session("NSE", "CM", D("2026-02-01")).pre_open == T("09:00")


@pytest.mark.parametrize("times", [
    {"session_open": "15:30", "session_close": "09:15"},
    {"session_open": "09:15", "session_close": "15:15", "session_auction_open": "15:35",
     "session_auction_close": "15:15"},
    {"session_open": "09:15", "session_close": "15:30", "session_auction_open": "15:15",
     "session_auction_close": "15:35"},  # the old close left in place
    {"session_pre_open": "09:30", "session_open": "09:15", "session_close": "15:30"},
], ids=["closes before it opens", "auction ends before it starts", "auction before the close", "pre-open after open"])
def test_ordinary_times_that_contradict_each_other_are_refused(make, times):
    """The special sessions have this check; the ordinary days, which are nearly all days, do not."""
    c = make(times=[row(n, "TST|CM", v) for n, v in times.items()])
    with pytest.raises((TableError, RuleMissing)):
        c.session("TST", "CM", D("2025-03-03"))


def test_ordinary_day_without_open_or_close_raises(make):
    for only in ("session_open", "session_close"):
        with pytest.raises(RuleMissing):
            make(times=[row(only, "TST|FO", "09:15")]).session("TST", "FO", D("2025-03-03"))


def test_a_special_day_never_borrows_ordinary_times(make):
    c = make(special=["TST,2025-02-01,other,FO,09:15,10:00,s"],
             times=[row("session_open", "TST|CM", "09:15"), row("session_close", "TST|CM", "15:30")])
    with pytest.raises(RuleMissing):
        c.session("TST", "CM", D("2025-02-01"))


@pytest.mark.parametrize("second", ["10:00,12:30", "09:15,10:00", "08:00,09:00"])
def test_split_sessions_must_run_in_order_without_touching(make, second):
    with pytest.raises(TableError, match="follow"):
        make(special=["TST,2025-02-01,other,FO,09:15,10:00,s", f"TST,2025-02-01,other,FO,{second},s"])


def test_a_split_session_keeps_its_break(make):
    s = make(special=["TST,2025-02-01,other,FO,09:15,10:00,s", "TST,2025-02-01,other,CM,09:20,10:05,s",
                      "TST,2025-02-01,other,FO,11:30,12:30,s"]).session("TST", "FO", D("2025-02-01"))
    assert s.windows == ((T("09:15"), T("10:00")), (T("11:30"), T("12:30")))
    assert (s.open, s.close) == (T("09:15"), T("12:30"))


@pytest.mark.parametrize("tables", [
    {"years": ["TST,2025,2025-01-01,2026-12-31,s"]},
    {"years": ["TST,2024,2025-01-01,2025-12-31,s"]},
    {"holidays": ["TST,2025-02-30,x,s"]},
    {"holidays": ["TST,25-12-2025,x,s"]},
    {"holidays": ["tst,2025-12-25,x,s"]},
    {"holidays": ["TST,2025-12-25,x,"]},
    {"holidays": ["TST,2025-12-25,x"]},
    {"special": ["TST,2025-02-01,other,FO,,15:30,s"]},
    {"special": ["TST,2025-02-01,other,FO,09:15,24:30,s"]},
    {"special": ["TST,2025-02-01,other,FO,09:15,09:15,s"]},
    {"special": ["TST,2025-02-01,Other,FO,09:15,15:30,s"]},
    {"special": ["TST,2025-02-01,other,NFO,09:15,15:30,s"]},
    {"special": ["TST,2027-02-06,other,FO,09:15,15:30,s"]},
    {"heads": {"holidays": "exchange,date,title,source"}},
])
def test_a_malformed_table_stops_the_load(make, tables):
    with pytest.raises(TableError):
        make(**tables)


def test_year_edges():
    assert cal.previous_trading_day("NSE", D("2024-01-01")) == D("2023-12-29")
    assert cal.previous_trading_day("NSE", D("2026-12-28")) == D("2026-12-24")
    assert cal.previous_trading_day("NSE", D("2027-01-01")) == D("2026-12-31")
    with pytest.raises(RuleMissing):
        cal.previous_trading_day("NSE", D("2027-01-02"))


def test_a_time_or_text_is_not_a_day():
    for ask in (lambda d: cal.session("NSE", "FO", d), lambda d: cal.previous_trading_day("NSE", d),
                lambda d: cal.square_off("zerodha", "FO", d)):
        with pytest.raises(TypeError):
            ask(datetime(2026, 11, 2, 9, 15))
        with pytest.raises(TypeError):
            ask("2026-11-02")


def test_first_use_from_many_threads_agrees():
    cal.current.cache_clear()
    with ThreadPoolExecutor(8) as pool:
        assert set(pool.map(lambda _: cal.session("NSE", "FO", D("2026-08-04")).close, range(50))) == {T("15:40")}
