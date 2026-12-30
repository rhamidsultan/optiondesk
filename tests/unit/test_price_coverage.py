"""Coverage of each day, the API and the page (PBI F-11, #12). The prices and reports are made up; days, expiries and
holidays come from the real tables."""
import html
import re
import time
from dataclasses import replace
from datetime import date

import pytest

from optiondesk import settings
from optiondesk.prices.coverage import coverage, one_day
from optiondesk.prices.quality import Checker, check
from optiondesk.prices.store import Store
from optiondesk.web import prices_page
from tests.price_files import fill, report
from tests.unit.test_sign_in import A, World, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("DATA-09")
tc = pytest.mark.tc
D = date.fromisoformat
DAY = D("2026-01-28")


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "prices")


def state(store: Store, day: date = DAY, **chosen) -> tuple[str, list[str]]:
    found = one_day(store, "NIFTY", day, replace(settings.prices(), **chosen))
    return found.state, found.reasons


@tc("TC-F-11-1")
def test_a_complete_a_thin_and_an_unreported_day_from_real_files(store):
    for day in (D("2026-01-28"), D("2026-01-29")):
        fill(store, day)
        fill(store, day, underlying="INDIAVIX", spot=13)
        fill(store, day, expiry=D("2026-02-03"), but="TRUE" if day.day == 28 else "NOT (minute(start) % 10 = 0)")
        Checker(store).save("NIFTY", day)
    status, answer = prices_page.as_json(store, {"from": "2026-01-28", "to": "2026-01-30", "underlying": "NIFTY"})
    assert status == 200 and answer == {"underlying": "NIFTY", "days": [
        {"date": "2026-01-28", "state": "complete", "reasons": []},
        {"date": "2026-01-29", "state": "thin", "reasons": ["options_pct=90.1", "money_pct=90.1"]},  # 338 of 375
        {"date": "2026-01-30", "state": "missing", "reasons": ["no_report"]}]}


@tc("TC-F-11-2", "TC-F-11-3", "TC-F-11-4")
@pytest.mark.parametrize("spot, options, expected, complete, want", [
    (375, 950, (375, 1000), 99, ("thin", ["options_pct=95.0", "money_pct=95.0"])),
    (375, 950, (375, 1000), 90, ("complete", [])),
    (99, 1000, (100, 1000), 99, ("complete", [])),
    (98, 1000, (100, 1000), 99, ("thin", ["spot_pct=98.0"])),
    (80, 1000, (100, 1000), 99, ("thin", ["spot_pct=80.0"])),
    (79, 1000, (100, 1000), 99, ("missing", ["spot_pct=79.0"])),
    (381, 1000, (385, 1000), 99, ("thin", ["spot_pct=98.9"])),  # 98.96 is not shown as 99.0
    (70, 500, (100, 1000), 99, ("missing", ["spot_pct=70.0", "options_pct=50.0", "money_pct=50.0"])),
    # without the index no options are expected
    (0, 0, (375, 0), 99, ("missing", ["spot_pct=0.0", "options_pct=0.0", "money_pct=0.0"])),
])
def test_the_exact_share_decides_and_one_decimal_is_shown(store, spot, options, expected, complete, want):
    report(store, DAY, spot=spot, options=options, expected=expected)
    assert state(store, coverage_complete_pct=complete) == want


@tc("TC-F-11-6", "TC-F-11-7")
def test_a_halt_and_a_late_first_trade_leave_the_day_complete(store, tmp_path):
    day = D("2026-01-22")
    halt = "(clock < '11:00' OR clock >= '11:30')"
    fill(store, day, but=halt)
    fill(store, day, but=halt, underlying="INDIAVIX", spot=13)
    fill(store, day, expiry=D("2026-01-27"), but=f"{halt} AND NOT (strike = 23800 AND clock < '12:00')")
    events = tmp_path / "market_events.csv"
    events.write_text("date,exchange,start,end,kind,source\n2026-01-22,NSE,11:00,11:30,halt,made up\n")
    Checker(store, events=events).save("NIFTY", day)
    assert state(store, day) == ("complete", [])
    Checker(store).save("NIFTY", day)
    assert state(store, day) == ("thin", ["spot_pct=92.0", "options_pct=92.3", "money_pct=92.0", "vix_pct=92.0"])


@tc("TC-F-11-10", "TC-F-11-12")
def test_only_trading_days_are_listed(store):
    days = coverage(store, "NIFTY", D("2026-01-23"), D("2026-02-02"))
    assert [str(d.date)[5:] for d in days] == ["01-23", "01-27", "01-28", "01-29", "01-30", "02-01", "02-02"]
    assert {(d.state, *d.reasons) for d in days} == {("missing", "no_report")}  # 26 Jan holiday, 1 Feb a Budget Sunday


@tc("TC-F-11-13")
@pytest.mark.parametrize("query, status, answer", [
    ({"from": "2028-01-03", "to": "2028-01-07"}, 422,
     {"error": "rule_missing", "rule": "holiday_list", "key": "NSE", "date": "2028-01-03"}),
    ({"underlying": "BANKNIFTY"}, 422,
     {"error": "rule_missing", "rule": "index_exchange", "key": "BANKNIFTY", "date": "2026-01-28"}),
    ({"to": "2026-01-01"}, 400, {"error": "from is after to", "parameter": "from"}),
    ({"underlying": ""}, 400, {"error": "underlying is missing", "parameter": "underlying"}),
    ({"to": "tomorrow"}, 400, {"error": "to must be a day like 2026-01-31", "parameter": "to"}),
])
def test_what_the_api_refuses(store, query, status, answer):
    asked = {"from": "2026-01-28", "to": "2026-01-30", "underlying": "NIFTY"} | query
    assert prices_page.as_json(store, asked) == (status, answer)


def fault(kind: str, count: int = 1, instrument: str = "NIFTY index", label: str = "fault") -> dict:
    return {"date": str(DAY), "instrument": instrument, "kind": kind, "label": label, "count": count,
            "example": f"{DAY} 11:00"}


@pytest.mark.parametrize("more, want", [
    ({"issues": [fault("flat", 165), fault("spike", 2, "NIFTY 2026-02-03 25300 CE")]}, ("thin", ["faults=167"])),
    ({"issues": [fault("outside_session", 200), fault("missing", 3), fault("flat", 9, label="market_event"),
                 fault("high_low", 5, "NIFTY futures")]}, ("complete", [])),  # nothing a straddle uses is wrong
    ({"vix": 0}, ("thin", ["vix_pct=0.0"])),
    ({"money": 9_600}, ("thin", ["money_pct=98.4"])),  # a hole at the money, small among all options
    ({"money": 7_000}, ("missing", ["money_pct=71.7"])),
    ({"options": 5_000, "issues": [fault("parity")]}, ("missing", ["options_pct=51.2", "money_pct=51.2", "faults=1"])),
])
def test_wrong_prices_no_vix_or_a_hole_at_the_money_spoil_a_complete_day(store, more, want):
    report(store, DAY, **more)
    assert state(store) == want


def test_a_day_whose_hours_are_not_known_is_missing_and_says_why(store):
    report(store, D("2026-11-08"), coverage=None, unknown="no rule special_session/NSE|CM on 2026-11-08")
    assert state(store, D("2026-11-08")) == ("missing", ["not_known"])


# --- the page

@pytest.fixture
def autumn(store) -> Store:
    """November 2026, as the owner's files are: a late start, days without the last minutes, a Muhurat Sunday."""
    fill(store, D("2026-10-30"))
    fill(store, D("2026-12-01"))
    late = [["09:15", "09:29"], ["15:30", "15:39"]]
    faults = [{"date": "2026-11-09", "instrument": f"NIFTY 2026-11-09 {k} CE", "kind": "missing", "label": "fault",
               "count": 25, "example": "2026-11-09 09:15"} for k in range(25_000, 25_650, 50)]
    faults += [{"date": "2026-11-09", "instrument": "INDIAVIX index", "kind": "outside_session", "label": "fault",
                "count": 1, "example": "2026-11-09 15:47"},
               {"date": "2026-11-09", "instrument": "NIFTY index", "kind": "outside_session", "label": "market_event",
                "count": 15, "example": "2026-11-09 15:15"}]
    for d in coverage(store, "NIFTY", D("2026-10-30"), D("2026-12-01")):
        if str(d.date) == "2026-11-09":
            report(store, d.date, options=9_360, expected=(360, 10_010), spot=360, empty=late, issues=faults,
                   source="from_1s")
        elif str(d.date) == "2026-11-08":
            report(store, d.date, coverage=None, unknown="no rule")
        elif str(d.date) == "2026-11-12":
            report(store, d.date, options=0, expected=(360, 10_010), spot=360, empty=[["09:15", "15:39"]],
                   expiry=D("2026-11-17"))
        elif str(d.date) != "2026-11-13":
            report(store, d.date, expiry=D("2026-11-17"))
    return store


def page(store: Store | None, day: str | None = None, today: str = "2026-12-02") -> tuple[int, str, str]:
    status, body = prices_page.body(store, day, D(today))
    return status, body, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


def test_the_month_shows_each_day_in_words_marks_and_colour(autumn):
    status, body, text = page(autumn, "2026-11-09")
    assert status == 200
    assert "22 trading days: 18 complete, 1 thin, 2 missing, 1 not known." in text
    assert ('<a href="/data?date=2026-11-09#day" class="d thin" aria-label="Mon 9 Nov 2026, thin" aria-current="date">9'
            "<small>~</small></a>") in body
    for day, css, state, mark in (("11", "complete", "Wed 11 Nov 2026, complete", "✓"),
                                  ("12", "missing", "Thu 12 Nov 2026, missing", "✕"),
                                  ("13", "missing", "Fri 13 Nov 2026, missing", "✕"),
                                  ("08", "known", "Sun 8 Nov 2026, not known", "?")):
        assert (f'<a href="/data?date=2026-11-{day}#day" class="d {css}" aria-label="{state}">{int(day)}'
                f"<small>{mark}</small></a>") in body
    assert "Missing: 12, 13 Nov 2026" in text and "Not known: 8 Nov 2026" in text
    assert '<a href="/data?date=2026-11-12#day" aria-label="Thu 12 Nov 2026">12,</a>' in body
    assert body.count('<th scope="col">') == 7  # the month has a Sunday session
    assert body.count('class="d closed"') == 30 - 20  # 8 weekend days without the Sunday, and the holidays
    assert '<a href="/data?date=2026-10-30">‹ October 2026</a>' in body
    assert '<a href="/data?date=2026-12-01">December 2026 ›</a>' in body


def test_one_day_in_words(autumn):
    _, body, text = page(autumn, "2026-11-09")
    assert "Mon 9 Nov 2026: thin" in text and "Index All 360 minutes" in text
    assert "Options 93.5% of 10,010 prices" in text and "No option price 09:15–09:29 , 15:30–15:39" in text
    assert "Nearest expiry this day" in text and "Options from 1-second recordings" in text
    assert "Options near the money: 325 prices missing, in 13 contracts" in text
    assert "India VIX index: a price outside trading hours, 1 time, first at 15:47 (not counted)" in text
    assert "15:15" not in text  # what the market explains is not a fault
    assert "Nearest expiry Tue 17 Nov 2026" in page(autumn, "2026-11-11")[2]


@pytest.mark.parametrize("today, says", [
    ("2026-12-02", ""), ("2026-12-03", "1 trading day since then is not here yet."),
    ("2026-12-29", "18 trading days since then are not here yet.")])  # 2 to 28 December, without Christmas
def test_days_that_were_not_brought_in_are_counted(autumn, today, says):
    text = page(autumn, today=today)[2]
    assert says in text and ("not here yet" in text) == bool(says)


def test_a_report_of_an_older_check_is_named(autumn):
    (autumn.root / "imports.json").write_text('{"units": {}, "last_change": {"at": "2026-12-01T21:40:00+05:30"}}')
    assert "brought in and checked on Tue 1 Dec 2026, 21:40 IST." in page(autumn)[2]
    assert "older version" not in page(autumn)[2]
    report(autumn, D("2026-11-03"), basis="another")
    assert "An older version of the check was used. On the Mac, run bash ~/Trading" in page(autumn)[2]


@pytest.mark.parametrize("content", ["", "{", "[]", '{"coverage": {"spot": {"expected": 1}}}'])
def test_a_damaged_or_older_report_is_no_report(autumn, content):
    (autumn.root / "dq" / "NIFTY" / "2026-11-03.json").write_text(content)
    assert state(autumn, D("2026-11-03")) == ("missing", ["no_report"])
    assert "Tue 3 Nov 2026: missing Its prices are not here, or not checked yet" in page(autumn, "2026-11-03")[2]


def test_a_day_whose_prices_changed_since_its_check_has_no_verdict(autumn):
    """An import that was stopped, or is still running."""
    assert state(autumn, D("2026-11-03")) == ("complete", [])
    (autumn.root / "imports.json").write_text('{"units": {}, "to_check": ["2026-11-03", "2026-11-04"]}')
    found = {str(d.date): (d.state, *d.reasons) for d in coverage(autumn, "NIFTY", D("2026-11-03"), D("2026-11-05"))}
    assert found == {"2026-11-03": ("missing", "no_report"), "2026-11-04": ("missing", "no_report"),
                     "2026-11-05": ("complete",)}
    assert state(autumn, D("2026-11-03")) == ("missing", ["no_report"])


def test_dates_name_their_month_once():
    found = [D(d) for d in ("2025-10-30", "2025-10-31", "2026-10-31", "2026-11-02")]
    assert re.sub("<.*?>", "", prices_page._dates(found)) == "30, 31 Oct 2025 31 Oct 2026 2 Nov 2026"


def test_days_still_to_come_do_not_look_closed(autumn):
    body = page(autumn, "2026-12-01")[1]
    assert '<span class="d closed">2</span>' in body and 'aria-label="closed"' not in body


@pytest.mark.parametrize("day, says", [
    ("2026-11-10", "Tue 10 Nov 2026: closed NSE was closed: Diwali Balipratipada"),
    ("2026-11-14", "Sat 14 Nov 2026: closed NSE was closed: weekend"),
    ("2026-11-13", "Fri 13 Nov 2026: missing Its prices are not here, or not checked yet"),
    ("2026-11-08", "Sun 8 Nov 2026: not known The trading hours of this day are not in the market rules"),
    ("2026-12-02", "No prices of Wed 2 Dec 2026"),
    (None, "Tue 1 Dec 2026: complete"),
])
def test_other_days_say_what_they_are(autumn, day, says):
    status, _, text = page(autumn, day)
    assert status == 200 and says in text


def test_a_wrong_date_and_an_empty_store(autumn, tmp_path):
    assert page(autumn, "<script>")[0] == 400 and "<script>" not in page(autumn, "<script>")[1]
    for nothing in (None, Store(tmp_path / "empty")):
        assert page(nothing)[0] == 200 and "No prices here yet" in page(nothing)[2]
    assert prices_page.as_json(None, {"from": "2026-01-28", "to": "2026-01-30", "underlying": "NIFTY"})[0] == 503


@tc("TC-F-11-14")
def test_a_year_of_reports_is_quick(store):
    days = coverage(store, "NIFTY", D("2025-12-29"), D("2026-12-29"))
    for d in days:
        report(store, d.date, issues=[{"date": str(d.date), "instrument": f"NIFTY {d.date} {k} CE", "kind": "missing",
                                       "label": "fault", "count": 3, "example": f"{d.date} 11:00"} for k in range(40)])
    assert len(days) >= 245
    for _ in range(3):
        start = time.perf_counter()
        status, answer = prices_page.as_json(store, {"from": "2025-12-29", "to": "2026-12-29", "underlying": "NIFTY"})
        assert status == 200 and len(answer["days"]) == len(days) and time.perf_counter() - start < 1


def test_page_and_api_need_a_sign_in(w):  # noqa: F811
    for path, code in (("/data", 303), ("/api/data/coverage?from=2026-01-28&to=2026-01-30&underlying=NIFTY", 401)):
        assert w.browser(A).get(path).status_code == code
    phone = w.browser(A)
    w.enrol(phone)
    assert "No prices here yet" in phone.get("/data").text
    assert phone.get("/api/data/coverage?from=2026-01-28&to=2026-01-30&underlying=NIFTY").status_code == 503
    assert 'href="/data"' in phone.get("/").text


def test_checked_days_without_prices_still_get_a_report(store):
    fill(store, D("2026-01-27"))
    fill(store, D("2026-01-29"))
    check(Checker(store), "NIFTY", set(), lambda _: None)
    assert state(store, D("2026-01-28")) == (
        "missing", ["spot_pct=0.0", "options_pct=0.0", "money_pct=0.0", "vix_pct=0.0"])
