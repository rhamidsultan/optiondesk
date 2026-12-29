"""F-03 (#3): trading days, special sessions and session times by date."""
from datetime import date, datetime, time, timedelta

import pytest

from optiondesk import calendar as cal
from optiondesk.reference import DATA, TableError, load_table
from optiondesk.rules import COLUMNS, RuleMissing, Rules

pytestmark = pytest.mark.req("MKT-03")
tc = pytest.mark.tc
D, T = date.fromisoformat, time.fromisoformat
H = "TST,2025-12-25,x,s\n"
YEARS = "exchange,year,first_day,last_day,source\n"
HOLIDAYS = "exchange,date,name,source\n"
SPECIAL = "exchange,date,kind,segment,pre_open,open,close,source\n"


@pytest.fixture
def make(tmp_path):
    def make(holidays=H, special="", years="TST,2025,2025-01-01,2025-12-31,s\n", times=()):
        (tmp_path / "years.csv").write_text(YEARS + years)
        (tmp_path / "holidays.csv").write_text(HOLIDAYS + holidays)
        (tmp_path / "special_sessions.csv").write_text(SPECIAL + special)
        folder = tmp_path / "rules"
        folder.mkdir(exist_ok=True)
        (folder / "a.csv").write_text("\n".join([",".join(COLUMNS), *times]) + "\n")
        return cal.Calendar(tmp_path, lambda: Rules(folder))
    return make


@tc("TC-F-03-1")
def test_holidays_and_weekends_are_closed(make):
    for d in ("2026-01-15", "2026-01-26", "2026-01-17", "2026-01-18", "2024-01-22", "2024-05-20", "2024-11-20"):
        assert not cal.is_trading("NSE", D(d)), d
    for d in ("2026-01-16", "2023-06-28", "2026-12-28"):
        assert cal.is_trading("NSE", D(d)), d
    assert make(special="TST,2025-03-01,other,FO,,09:15,10:00,s\n").is_trading("TST", D("2025-03-01"))


@tc("TC-F-03-7")
def test_a_mock_session_is_not_a_trading_day(make):
    c = make(special="TST,2025-03-01,mock,FO,,09:15,15:30,s\n")
    assert not c.is_trading("TST", D("2025-03-01"))
    with pytest.raises(cal.NotTradingDay):
        c.session("TST", "FO", D("2025-03-01"))


@tc("TC-F-03-5")
@tc("TC-F-03-2")
def test_times_across_3_august_2026():
    fo = cal.session("NSE", "FO", D("2026-08-04"))
    assert (fo.open, fo.close, fo.auction, fo.index_frozen_from) == (T("09:15"), T("15:40"), None, None)
    cm = cal.session("NSE", "CM", D("2026-08-03"))
    assert (cm.pre_open, cm.close, cm.auction) == (T("09:00"), T("15:15"), (T("15:15"), T("15:35")))
    assert cm.index_frozen_from == T("15:15")
    old = cal.session("NSE", "CM", D("2026-07-31"))
    assert (old.close, old.auction, old.index_frozen_from) == (T("15:30"), None, None)
    assert cal.session("NSE", "FO", D("2026-07-31")).close == T("15:30")


def test_times_across_7_december_2026():
    """NSE/FAOP/77356, NSE/CMTR/77355: a later, shorter auction; F&O to 15:45, expiring index contracts to 15:30."""
    def fo(d):
        s = cal.session("NSE", "FO", D(d))
        return s.close, s.close_expiring

    assert [fo(d) for d in ("2026-07-31", "2026-08-03", "2026-12-04", "2026-12-07", "2026-12-29")] == [
        (T("15:30"), T("15:30")), (T("15:40"), T("15:40")), (T("15:40"), T("15:40")),
        (T("15:45"), T("15:30")), (T("15:45"), T("15:30"))]
    old, new = (cal.session("NSE", "CM", D(d)) for d in ("2026-12-04", "2026-12-07"))
    assert (old.close, old.auction) == (T("15:15"), (T("15:15"), T("15:35")))
    assert (new.close, new.auction, new.index_frozen_from) == (T("15:30"), (T("15:30"), T("15:40")), T("15:30"))
    assert new.close_expiring is None


def test_when_one_contract_stops(make):
    def stop(expiry, day):
        return cal.contract_close("NSE", D(expiry), D(day))

    assert [stop("2026-12-29", d) for d in ("2026-12-04", "2026-12-28", "2026-12-29")] == [
        T("15:40"), T("15:45"), T("15:30")]
    assert stop("2027-01-05", "2026-12-29") == T("15:45") and stop("2026-12-01", "2026-12-01") == T("15:40")
    with pytest.raises(ValueError, match="no longer exists"):
        stop("2026-12-22", "2026-12-23")
    with pytest.raises(cal.NotTradingDay):
        stop("2026-12-29", "2026-12-25")
    c = make(times=["session_open,TST|FO,09:15,time,trade_date,2025-01-01,,,,s",
                    "session_close,TST|FO,15:45,time,trade_date,2025-01-01,,,,s"])
    assert c.contract_close("TST", D("2025-03-04"), D("2025-03-03")) == T("15:45")
    with pytest.raises(RuleMissing, match="close_expiring"):
        c.contract_close("TST", D("2025-03-03"), D("2025-03-03"))


def test_an_expiring_close_outside_the_session_is_refused(make):
    for close in ("09:15", "15:31"):
        c = make(times=["session_open,TST|FO,09:15,time,trade_date,2025-01-01,,,,s",
                        "session_close,TST|FO,15:30,time,trade_date,2025-01-01,,,,s",
                        f"session_close_expiring,TST|FO,{close},time,trade_date,2025-01-01,,,,s"])
        with pytest.raises(TableError, match="outside the session"):
            c.session("TST", "FO", D("2025-03-03"))


def test_zerodhas_closing_times():
    def at(segment, d):
        return cal.square_off("zerodha", segment, D(d)).value

    assert at("FO", "2026-08-03") == at("FO", "2026-12-29") == T("15:26") and at("CM", "2026-12-07") == T("15:25")
    for segment, d in (("FO", "2026-07-31"), ("CM", "2026-12-04")):  # shares in the auction closed earlier then
        with pytest.raises(RuleMissing):
            at(segment, d)


@pytest.mark.req("MKT-11")
@tc("TC-F-03-3")
def test_square_off_has_a_source_and_no_guess(make):
    c = make(times=["square_off,brk|FO,15:20,time,trade_date,2025-06-01,,,,page X"])
    row = c.square_off("brk", "FO", D("2025-06-02"), "TST")
    assert (row.value, row.source) == (T("15:20"), "page X")
    with pytest.raises(RuleMissing):
        c.square_off("brk", "FO", D("2025-05-30"), "TST")


@tc("TC-F-03-4")
def test_a_year_or_exchange_without_a_list_is_not_open():
    for exchange, d in (("NSE", "2028-01-04"), ("NSE", "2022-12-30"), ("BSE", "2026-01-16")):
        for ask in (lambda e, d: cal.is_trading(e, d), lambda e, d: cal.session(e, "FO", d)):
            with pytest.raises(RuleMissing):
                ask(exchange, D(d))
    with pytest.raises(RuleMissing):
        cal.previous_trading_day("NSE", D("2023-01-01"))


def test_special_sessions():
    assert cal.session("NSE", "FO", D("2024-03-02")).windows == (
        (T("09:15"), T("10:00")), (T("11:30"), T("12:30")))
    assert cal.session("NSE", "FO", D("2024-01-20")).windows == ((T("09:15"), T("15:30")),)  # became a full day
    muhurat = cal.session("NSE", "FO", D("2026-11-08"))
    assert (muhurat.kind, muhurat.open, muhurat.close) == ("muhurat", T("14:20"), T("15:40"))
    assert cal.session("NSE", "FO", D("2026-02-01")).kind == "budget"
    for d in ("2024-05-18", "2026-11-08"):  # the cash-market times of these two are not confirmed yet
        with pytest.raises(RuleMissing):
            cal.session("NSE", "CM", D(d))


def test_every_day_has_an_answer_and_the_counts_are_right():
    day, days = D("2023-01-01"), {}
    while day.year < 2028:
        if cal.is_trading("NSE", day):
            days[day.year] = days.get(day.year, 0) + 1
            assert cal.session("NSE", "FO", day).open < cal.session("NSE", "FO", day).close
        day += timedelta(days=1)
    # weekdays - weekday holidays + special days: 260-15+1, 262-17+4, 261-14+2, 261-16+2, 261-10
    assert days == {2023: 246, 2024: 249, 2025: 249, 2026: 247, 2027: 251}


def test_a_muhurat_day_is_a_holiday_and_a_trading_day():
    assert cal.is_holiday("NSE", D("2025-10-21")) and cal.is_trading("NSE", D("2025-10-21"))
    assert not cal.is_holiday("NSE", D("2025-10-20"))
    with pytest.raises(RuleMissing):
        cal.is_holiday("NSE", D("2028-01-26"))


def test_previous_trading_day_skips_holidays_and_weekends():
    assert cal.previous_trading_day("NSE", D("2025-10-23")) == D("2025-10-21")  # Muhurat day counts
    assert cal.previous_trading_day("NSE", D("2026-11-24")) == D("2026-11-23")
    assert cal.previous_trading_day("NSE", D("2024-01-23")) == D("2024-01-20")  # a Saturday session


@pytest.mark.parametrize("tables, says", [
    ({"holidays": "TST,2025-03-01,x,s\n"}, "weekend"),
    ({"holidays": "TST,2025-03-03,x,s\nTST,2025-03-03,y,s\n"}, "twice"),
    ({"holidays": "TST,2026-03-03,x,s\n"}, "no holiday list"),
    ({"special": "TST,2025-03-03,other,FO,,09:15,10:00,s\n"}, "ordinary trading day"),
    ({"special": "TST,2025-03-01,party,FO,,09:15,10:00,s\n"}, "kind"),
    ({"special": "TST,2025-03-01,other,FO,,10:00,09:15,s\n"}, "end after"),
    ({"special": "TST,2025-03-01,other,FO,,09:15,11:00,s\nTST,2025-03-01,other,FO,,10:00,12:00,s\n"}, "follow"),
    ({"special": "TST,2025-03-01,other,FO,,09:15,10:00,s\nTST,2025-03-01,mock,CM,,09:15,10:00,s\n"}, "two kinds"),
    ({"special": "TST,2025-03-03,mock,FO,,09:15,10:00,s\n"}, "ordinary trading day"),
    ({"special": "TST,2025-03-01,other,FO,09:30,09:15,10:00,s\n"}, "pre-open"),
    ({"special": "TST,2025-03-01,other,FO,,9am,10:00,s\n"}, "not a time"),
    ({"years": "TST,2025,2025-01-01,2025-06-30,s\n"}, "whole year"),
])
def test_a_wrong_table_stops_the_load(make, tables, says):
    with pytest.raises(TableError, match=says):
        make(**tables)


def test_square_off_needs_an_ordinary_session():
    for d, error in (("2026-12-25", cal.NotTradingDay), ("2026-11-08", RuleMissing), ("2028-01-04", RuleMissing)):
        with pytest.raises(error):
            cal.square_off("zerodha", "FO", D(d))
    assert cal.square_off("zerodha", "FO", D("2026-12-24")).value == T("15:26")


def test_a_special_day_does_not_hide_that_the_auction_is_unknown(make):
    c = make(special="TST,2025-03-01,other,CM,,09:15,15:15,s\n",
             times=["session_auction_open,TST|CM,15:15,time,trade_date,2025-01-01,,,,s",
                    "session_auction_close,TST|CM,15:35,time,trade_date,2025-01-01,,,,s"])
    with pytest.raises(RuleMissing, match="special_session"):
        c.session("TST", "CM", D("2025-03-01"))


def test_half_an_auction_raises(make):
    c = make(times=["session_open,TST|CM,09:15,time,trade_date,2025-01-01,,,,s",
                    "session_close,TST|CM,15:15,time,trade_date,2025-01-01,,,,s",
                    "session_auction_open,TST|CM,15:15,time,trade_date,2025-01-01,,,,s"])
    with pytest.raises(RuleMissing, match="auction_close"):
        c.session("TST", "CM", D("2025-03-03"))


def test_odd_questions_are_refused():
    with pytest.raises(TypeError):
        cal.is_trading("NSE", datetime(2026, 1, 16, 9, 15))
    with pytest.raises(ValueError, match="segment"):
        cal.session("NSE", "NFO", D("2026-01-16"))


def test_every_source_can_be_looked_up():
    for name, dates in (("years", ["first_day"]), ("holidays", ["date"]), ("special_sessions", ["date"])):
        for row in load_table(DATA / "calendar" / f"{name}.csv", dates):
            assert "NSE/" in row["source"] or "https://" in row["source"], row
