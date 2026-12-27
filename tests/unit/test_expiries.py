"""F-04 (#4): weekly and monthly expiry dates from dated rules, moved for holidays."""
from datetime import date, datetime, timedelta

import pytest

from optiondesk import calendar as cal
from optiondesk.calendar import Calendar
from optiondesk.expiries import expiries
from optiondesk.reference import TableError
from optiondesk.rules import COLUMNS, RuleMissing, Rules

pytestmark = pytest.mark.req("MKT-04")
tc = pytest.mark.tc
D = date.fromisoformat


def nifty(first, last, kind=None):
    got = expiries("NIFTY", on=D(first), horizon_days=(D(last) - D(first)).days)
    return [str(e.date) for e in got if kind in (None, e.kind)]


@pytest.fixture
def ask(tmp_path):
    def ask(on, horizon, holidays=("2025-12-25",), special=(), rows=(), weekly="tuesday", monthly="tuesday"):
        (tmp_path / "years.csv").write_text(
            "exchange,year,first_day,last_day,source\nTX,2025,2025-01-01,2025-12-31,s\n")
        (tmp_path / "holidays.csv").write_text(
            "exchange,date,name,source\n" + "".join(f"TX,{d},x,s\n" for d in holidays))
        (tmp_path / "special_sessions.csv").write_text(
            "exchange,date,kind,segment,pre_open,open,close,source\n"
            + "".join(f"TX,{d},{kind},FO,,09:15,10:00,s\n" for d, kind in special))
        folder = tmp_path / "rules"
        folder.mkdir(exist_ok=True)
        rows = rows or (f"expiry_day_weekly,IDX,{weekly},text,trade_date,2025-01-01,,,,s",
                        f"expiry_day_monthly,IDX,{monthly},text,trade_date,2025-01-01,,,,s")
        (folder / "a.csv").write_text("\n".join(
            [",".join(COLUMNS), "index_exchange,IDX,TX,text,trade_date,2025-01-01,,,,s", *rows]) + "\n")
        table = Rules(folder)
        return expiries("IDX", on=D(on), horizon_days=horizon, table=table, days=Calendar(tmp_path, lambda: table))
    return ask


@tc("TC-F-04-5")
def test_ninety_days_from_2_november_2026():
    got = expiries("NIFTY", on=D("2026-11-02"))
    dates = [e.date for e in got]
    assert dates == sorted(set(dates)) and D("2026-11-02") <= dates[0] and dates[-1] <= D("2027-01-31")
    assert [str(e.date) for e in got if e.kind == "monthly"] == ["2026-11-23", "2026-12-29", "2027-01-25"]
    assert [str(e.date) for e in got if e.kind == "weekly"] == [
        "2026-11-03", "2026-11-09", "2026-11-17", "2026-12-01", "2026-12-08", "2026-12-15", "2026-12-22",
        "2027-01-05", "2027-01-12", "2027-01-19"]


@tc("TC-F-04-1")
def test_the_six_mondays_of_2026():
    moved = [d for d in nifty("2026-01-01", "2026-12-31") if D(d).weekday() != 1]
    assert moved == ["2026-03-02", "2026-03-30", "2026-04-13", "2026-10-19", "2026-11-09", "2026-11-23"]


@tc("TC-F-04-7")
def test_two_holidays_in_a_row_go_back_to_friday(ask):
    got = ask("2025-06-05", 10, holidays=("2025-06-09", "2025-06-10"))
    assert [(str(e.date), str(e.due)) for e in got] == [("2025-06-06", "2025-06-10")]


@tc("TC-F-04-2")
def test_october_2025_with_the_muhurat_holiday():
    assert nifty("2025-10-01", "2025-10-31") == ["2025-10-07", "2025-10-14", "2025-10-20", "2025-10-28"]


def test_the_change_from_thursday_to_tuesday():
    assert nifty("2025-08-14", "2025-09-16") == [
        "2025-08-14", "2025-08-21", "2025-08-28", "2025-09-02", "2025-09-09", "2025-09-16"]
    assert nifty("2025-08-01", "2025-09-30", "monthly") == ["2025-08-28", "2025-09-30"]


def test_thursday_holidays_before_the_change():
    moved = [d for d in nifty("2023-01-01", "2025-08-31") if D(d).weekday() != 3]
    assert moved == ["2023-01-25", "2023-03-29", "2023-06-28", "2024-04-10", "2024-08-14", "2025-04-09", "2025-04-30"]


def test_every_month_has_one_monthly_and_every_expiry_is_an_ordinary_day():
    got = expiries("NIFTY", on=D("2023-01-01"), horizon_days=(D("2027-12-31") - D("2023-01-01")).days)
    months = [(e.due.year, e.due.month) for e in got if e.kind == "monthly"]
    assert months == [(y, m) for y in range(2023, 2028) for m in range(1, 13)]
    assert len(got) == 261 and all(cal.session("NSE", "FO", e.date).kind == "regular" for e in got)


def test_the_first_and_last_day_belong_to_the_period():
    assert nifty("2026-12-22", "2026-12-22") == ["2026-12-22"]
    assert nifty("2026-12-23", "2026-12-28") == []
    assert nifty("2026-11-23", "2026-11-23") == ["2026-11-23"]  # due the day after the period
    assert nifty("2026-11-24", "2026-11-24") == []  # due that day, but it expired the day before


@tc("TC-F-04-3")
def test_an_index_without_weekly_contracts(ask):
    got = ask("2025-01-01", 90, weekly="none")
    assert [(str(e.date), e.kind) for e in got] == [
        ("2025-01-28", "monthly"), ("2025-02-25", "monthly"), ("2025-03-25", "monthly")]


def test_a_saturday_session_can_take_an_expiry_but_a_muhurat_hour_cannot(ask):
    closed = {"holidays": ("2025-06-06", "2025-06-09", "2025-06-10")}
    assert ask("2025-06-05", 5, special=[("2025-06-07", "other")], **closed)[0].date == D("2025-06-07")
    assert ask("2025-06-05", 5, special=[("2025-06-07", "muhurat")], **closed)[0].date == D("2025-06-05")


def test_what_is_not_in_the_tables_raises(ask):
    for index, on in (("SENSEX", "2026-11-02"), ("BANKNIFTY", "2026-11-02"), ("nifty", "2026-11-02"),
                      ("NIFTY", "2022-12-01"), ("NIFTY", "2027-10-15")):
        with pytest.raises(RuleMissing):
            expiries(index, on=D(on))
    assert nifty("2027-12-28", "2027-12-31") == ["2027-12-28"]  # the last days before the lists end still answer


def test_due_right_after_the_lists_end_raises(ask):
    with pytest.raises(RuleMissing):  # Thursday 1 Jan 2026 could be a holiday and move into the period
        ask("2025-12-26", 5, weekly="thursday", monthly="thursday")
    assert ask("2025-12-26", 5, weekly="friday", monthly="tuesday")  # 1 Jan lies in between


def test_wrong_questions_and_rows_are_refused(ask):
    with pytest.raises(TypeError):
        expiries("NIFTY", on=datetime(2026, 11, 2, 9, 15))
    with pytest.raises(ValueError):
        expiries("NIFTY", on=D("2026-11-02"), horizon_days=-1)
    with pytest.raises(TableError, match="Tuesday"):
        ask("2025-06-01", 20, weekly="Tuesday")


@pytest.mark.parametrize("old, new, count", [("thursday", "tuesday", 0), ("tuesday", "thursday", 2)])
def test_a_change_in_the_last_week_of_a_month_is_refused(ask, old, new, count):
    rows = ["expiry_day_weekly,IDX,none,text,trade_date,2025-01-01,,,,s",
            f"expiry_day_monthly,IDX,{old},text,trade_date,2025-01-01,2025-06-24,,,s",
            f"expiry_day_monthly,IDX,{new},text,trade_date,2025-06-25,,,,s"]
    with pytest.raises(TableError, match=f"2025-06, which then has {count} monthly"):
        ask("2025-06-26", 3, rows=rows)
    assert len(ask("2025-03-01", 60, rows=rows)) == 2


def test_two_contracts_never_share_a_date(ask):
    week = tuple(str(D("2025-06-04") + timedelta(days=n)) for n in (0, 1, 2, 5, 6))
    with pytest.raises(TableError, match="both expire"):
        ask("2025-06-01", 15, holidays=week)
