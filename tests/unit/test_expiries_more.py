"""F-04 (#4), tester's cases: a second, simpler calculation of the dates, and made-up tables that try to break it."""
import csv
import random
from datetime import date, timedelta
from functools import cache

import pytest

from optiondesk.calendar import Calendar
from optiondesk.expiries import DAYS, expiries
from optiondesk.reference import DATA
from optiondesk.rules import COLUMNS, RuleMissing, Rules

pytestmark = pytest.mark.req("MKT-04")
tc = pytest.mark.tc
D = date.fromisoformat
ONE = timedelta(days=1)
MONDAY, TUESDAY, WEDNESDAY, THURSDAY, FRIDAY = range(5)


def second_opinion(first, last, closed, weekday_of, monthly_only=lambda d: False):
    """Every (expiry, kind) due in the years around the period: weeks from Monday, holidays from a plain set."""
    out = []
    monday = first - timedelta(days=first.weekday() + 28)
    while monday <= last + timedelta(days=35):
        for n in range(5):
            due = monday + timedelta(days=n)
            if weekday_of(due) != n:
                continue
            next_month = date(due.year + due.month // 12, due.month % 12 + 1, 1)
            kind = "monthly" if (next_month - due).days <= 7 else "weekly"
            day = due
            while day in closed or day.weekday() > 4:
                day -= ONE
            if first <= day <= last and not (kind == "weekly" and monthly_only(due)):
                out.append((day, kind))
        monday += timedelta(days=7)
    return sorted(out)


@cache
def nse_closed():
    with (DATA / "calendar" / "holidays.csv").open() as f:
        return frozenset(D(r["date"]) for r in csv.DictReader(f) if r["exchange"] == "NSE")


def nifty_weekday(due):
    return THURSDAY if due < D("2025-09-01") else TUESDAY


def pairs(got):
    return [(e.date, e.kind) for e in got]


def text(got, kind=None):
    return [str(e.date) for e in got if kind in (None, e.kind)]


@pytest.fixture
def world(tmp_path):
    """Made-up tables. `weekly` and `monthly`: a list of (weekday, from, to)."""
    count = iter(range(10_000))

    def world(weekly, monthly=None, holidays=(), special=(), index="IDX", years=(2024, 2025)):
        folder = tmp_path / str(next(count))
        (folder / "rules").mkdir(parents=True)
        (folder / "years.csv").write_text("exchange,year,first_day,last_day,source\n" + "".join(
            f"TX,{y},{y}-01-01,{y}-12-31,s\n" for y in years))
        holidays = {*holidays, *(f"{y}-12-25" for y in years if date(y, 12, 25).weekday() < 5)}
        (folder / "holidays.csv").write_text(
            "exchange,date,name,source\n" + "".join(f"TX,{d},x,s\n" for d in sorted(holidays)))
        (folder / "special_sessions.csv").write_text(
            "exchange,date,kind,segment,pre_open,open,close,source\n"
            + "".join(f"TX,{d},{kind},FO,,09:15,10:00,s\n" for d, kind in special))
        lines = [",".join(COLUMNS), f"index_exchange,{index},TX,text,trade_date,2020-01-01,,,,s"]
        for name, periods in (("weekly", weekly), ("monthly", monthly or weekly)):
            lines += [f"expiry_day_{name},{index},{d},text,trade_date,{a},{b},,,s" for d, a, b in periods]
        (folder / "rules" / "a.csv").write_text("\n".join(lines) + "\n")
        table = Rules(folder / "rules")
        days = Calendar(folder, lambda: table)

        def ask(first, last):
            return expiries(index, on=D(first), horizon_days=(D(last) - D(first)).days, table=table, days=days)
        return ask
    return world


ALWAYS_TUESDAY = [("tuesday", "2020-01-01", "")]
ALWAYS_THURSDAY = [("thursday", "2020-01-01", "")]


# --- the cases of the PBI -------------------------------------------------------------------------------------------

@tc("TC-F-04-5")
def test_2_november_2026_ordered_within_90_days_and_flagged():
    got = expiries("NIFTY", on=D("2026-11-02"))
    dates = [e.date for e in got]
    assert dates == sorted(dates) and all(D("2026-11-02") <= d <= D("2027-01-31") for d in dates)
    assert {e.kind for e in got} == {"weekly", "monthly"}
    assert text(got, "monthly") == ["2026-11-23", "2026-12-29", "2027-01-25"]
    assert got == expiries("NIFTY", on=D("2026-11-02"), horizon_days=90)


@tc("TC-F-04-1")
def test_the_two_mondays_of_november_2026():
    got = {e.due: e.date for e in expiries("NIFTY", on=D("2026-11-02"), horizon_days=28)}
    assert got[D("2026-11-10")] == D("2026-11-09")  # Sunday 8 Nov is the Muhurat hour, Monday an ordinary day
    assert got[D("2026-11-24")] == D("2026-11-23")


@tc("TC-F-04-7")
def test_tuesday_and_monday_closed_means_friday(world):
    ask = world(ALWAYS_TUESDAY, holidays=("2025-06-09", "2025-06-10"))
    assert text(ask("2025-06-04", "2025-06-16")) == ["2025-06-06"]
    ask = world(ALWAYS_TUESDAY, holidays=("2025-06-06", "2025-06-09", "2025-06-10"))
    assert text(ask("2025-06-04", "2025-06-16")) == ["2025-06-05"]


@tc("TC-F-04-2")
def test_october_2025():
    got = expiries("NIFTY", on=D("2025-10-01"), horizon_days=30)
    assert text(got) == ["2025-10-07", "2025-10-14", "2025-10-20", "2025-10-28"]
    assert text(got, "monthly") == ["2025-10-28"]


@tc("TC-F-04-3")
@pytest.mark.parametrize("index", ["BANKNIFTY", "FINNIFTY"])
def test_only_monthlies_after_the_last_weekly_made_up_table(world, index):
    ask = world([("wednesday", "2020-01-01", "2024-11-13"), ("none", "2024-11-14", "")],
                [("wednesday", "2020-01-01", "2024-12-31"), ("thursday", "2025-01-01", "")], index=index)
    assert text(ask("2025-01-01", "2025-01-31"), "weekly") == []
    assert text(ask("2025-01-01", "2025-01-31"), "monthly") == ["2025-01-30"]
    got = ask("2024-11-01", "2025-01-31")
    assert text(got, "weekly") == ["2024-11-06", "2024-11-13"]
    assert text(got, "monthly") == ["2024-11-27", "2024-12-24", "2025-01-30"]


@tc("TC-F-04-6")
def test_three_weekdays_in_three_periods_made_up_table(world):
    ask = world([("friday", "2020-01-01", "2024-12-31"), ("tuesday", "2025-01-01", "2025-08-31"),
                 ("thursday", "2025-09-01", "")], index="SENSEX")
    for day, weekday in (("2024-06-03", FRIDAY), ("2025-03-03", TUESDAY), ("2025-10-06", THURSDAY)):
        assert [e.date.weekday() for e in ask(day, str(D(day) + 6 * ONE))] == [weekday]
    assert text(ask("2024-12-23", "2025-01-08")) == ["2024-12-27", "2025-01-07"]
    assert text(ask("2025-08-25", "2025-09-05")) == ["2025-08-26", "2025-09-04"]


@pytest.mark.parametrize("index", ["BANKNIFTY", "FINNIFTY", "SENSEX"])
def test_only_nifty_answers_for_now(index):
    for on in ("2023-01-02", "2024-06-03", "2025-01-01", "2026-11-02", "2027-06-01"):
        for horizon in (0, 90):
            with pytest.raises(RuleMissing):
                expiries(index, on=D(on), horizon_days=horizon)


# --- against the second calculation -----------------------------------------------------------------------------------

def test_every_day_of_five_years_agrees_with_the_second_calculation():
    everything = second_opinion(D("2023-01-01"), D("2027-12-31"), nse_closed(), nifty_weekday)
    assert len(everything) == 261
    on = D("2023-01-01")
    while on <= D("2027-12-31"):
        for horizon in (0, 1, 6, 90):
            end = on + horizon * ONE
            if end.year < 2028:
                want = [e for e in everything if on <= e[0] <= end]
                assert pairs(expiries("NIFTY", on=on, horizon_days=horizon)) == want, (on, horizon)
            else:
                with pytest.raises(RuleMissing):
                    expiries("NIFTY", on=on, horizon_days=horizon)
        on += ONE


def test_random_holidays_and_weekdays_agree_with_the_second_calculation(world):
    rnd = random.Random(4)
    weekdays = [D("2024-01-08") + n * ONE for n in range(700) if (D("2024-01-08") + n * ONE).weekday() < 5]
    for _ in range(60):
        closed = set(rnd.sample(weekdays, 40))
        for start in rnd.sample(range(len(weekdays) - 3), 5):  # and some chains of three
            closed |= set(weekdays[start:start + 3])
        closed |= {date(y, 12, 25) for y in (2024, 2025)}
        before, after = rnd.sample(range(5), 2)
        change = date(2024, rnd.randint(4, 12), 1)
        ask = world([(DAYS[before], "2020-01-01", change - ONE), (DAYS[after], change, "")],
                    holidays={str(d) for d in closed})

        def weekday_of(due, before=before, after=after, change=change):
            return before if due < change else after
        for _ in range(12):
            first = D("2024-01-15") + rnd.randrange(550) * ONE
            last = first + rnd.randrange(91) * ONE
            want = second_opinion(first, last, closed, weekday_of)
            if len({d for d, _ in want}) < len(want):
                continue  # two on one date: refused, see test_expiries.py
            assert pairs(ask(str(first), str(last))) == want, (first, last, before, after, change)


# --- edges ------------------------------------------------------------------------------------------------------------

def test_a_weekday_changed_inside_a_month_keeps_one_monthly(world):
    ask = world([("thursday", "2020-01-01", "2025-06-15"), ("tuesday", "2025-06-16", "")])
    got = ask("2025-06-01", "2025-06-30")
    assert text(got) == ["2025-06-05", "2025-06-12", "2025-06-17", "2025-06-24"]
    assert text(got, "monthly") == ["2025-06-24"]


def test_an_expiry_that_moves_into_the_month_or_year_before(world):
    ask = world(ALWAYS_TUESDAY, holidays=("2025-07-01", "2024-12-31", "2024-12-30"))
    july = [e for e in ask("2025-06-25", "2025-07-05")]
    assert [(str(e.date), e.kind, str(e.due)) for e in july] == [("2025-06-30", "weekly", "2025-07-01")]
    assert text(ask("2024-12-27", "2024-12-27"), "monthly") == ["2024-12-27"]
    assert ask("2024-12-28", "2025-01-06") == []


def test_a_holiday_chain_over_the_end_of_the_period(world):
    ask = world(ALWAYS_TUESDAY, holidays=("2025-06-06", "2025-06-09", "2025-06-10"))
    assert text(ask("2025-06-05", "2025-06-05")) == ["2025-06-05"]
    for first, last in (("2025-06-06", "2025-06-10"), ("2025-06-10", "2025-06-10"), ("2025-06-04", "2025-06-04")):
        assert ask(first, last) == []


def test_a_chain_back_into_a_year_without_a_list_raises(world):
    ask = world([("wednesday", "2020-01-01", "")], holidays=("2025-01-01",), years=(2025,))
    with pytest.raises(RuleMissing):
        ask("2025-01-01", "2025-01-10")


def test_a_rule_that_stops_or_starts_inside_the_period_raises(world):
    for periods, first, last in (([("tuesday", "2020-01-01", "2025-06-15")], "2025-06-01", "2025-06-30"),
                                 ([("tuesday", "2025-06-15", "")], "2025-06-01", "2025-06-30")):
        with pytest.raises(RuleMissing):
            world(periods)(first, last)


def test_the_next_list_is_missing_and_the_last_days_of_the_year_are_closed(world):
    """Thursday 1 Jan 2026 is due and its list is not out. Were it a holiday, the expiry would move over the holiday of
    31 Dec to 30 Dec, inside the period: not known, so it must raise and not say "nothing expires"."""
    ask = world(ALWAYS_THURSDAY, holidays=("2025-12-31",))
    with pytest.raises(RuleMissing):
        ask("2025-12-30", "2025-12-30")
