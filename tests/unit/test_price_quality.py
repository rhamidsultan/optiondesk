"""The check of a day's bars (PBI F-10, #11). Prices are made up; days, hours and expiries come from the real tables."""
import json
from dataclasses import replace
from datetime import date

import pytest

from optiondesk import settings
from optiondesk.prices.quality import Checker, basis, check, load_events
from optiondesk.prices.store import COLUMNS, Store
from optiondesk.reference import TableError
from tests.price_files import fill

THURSDAY, EXPIRY = date(2026, 1, 22), date(2026, 1, 27)
pytestmark = pytest.mark.req("DATA-08")


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "store")


@pytest.fixture
def events(tmp_path):
    path = tmp_path / "market_events.csv"
    path.write_text("date,exchange,start,end,kind,source\n2026-01-22,NSE,11:00,11:30,halt,made up\n")
    return path


def good(store: Store, day: date = THURSDAY, expiry: date = EXPIRY, last: str = "15:29", **options) -> None:
    fill(store, day)
    fill(store, day, underlying="INDIAVIX", spot=13)
    fill(store, day, segment="futures", last=last)
    fill(store, day, expiry=expiry, last=last, **options)


def issues(report, *kinds):
    return [(i["instrument"], i["kind"], i["label"], i["count"], i["example"][11:]) for i in report["issues"]
            if not kinds or i["kind"] in kinds]


def test_a_complete_day_has_no_issues(store):
    good(store)
    report = Checker(store).day("NIFTY", THURSDAY)
    assert report["issues"] == [] and report["expiry"] == "2026-01-27"
    assert report["coverage"] == {
        "spot": {"expected": 375, "present": 375, "empty": [], "sources": {"truedata": 375}},
        "vix": {"expected": 375, "present": 375, "empty": [], "sources": {"truedata": 375}},
        "options": {"expected": 9_750, "present": 9_750, "empty": [], "sources": {"truedata": 9_750}},
        "money": {"expected": 2_250, "present": 2_250}}


@pytest.mark.tc("TC-F-10-1")
def test_a_gap_a_duplicate_and_a_zero_price_are_three_issues(store):
    fill(store, THURSDAY, but="clock <> '10:30'", twice=True)
    fill(store, THURSDAY, underlying="INDIAVIX", spot=13)
    fill(store, THURSDAY, segment="futures", price="CASE clock WHEN '11:05' THEN 1 ELSE 23500 END")  # its low is 0
    fill(store, THURSDAY, expiry=EXPIRY)
    assert issues(Checker(store).day("NIFTY", THURSDAY)) == [
        ("NIFTY futures", "not_positive", "fault", 1, "11:05"),
        ("NIFTY index", "missing", "fault", 1, "10:30"),
        ("NIFTY index, truedata", "duplicate", "fault", 1, "09:15")]


WORTH = "greatest(CASE \"right\" WHEN 'CE' THEN {0} - strike ELSE strike - {0} END, 0)"


@pytest.mark.tc("TC-F-10-3")
@pytest.mark.parametrize("contract, below, count", [
    ("23300 CE", 20, 1), ("23300 CE", 9, 1), ("23300 CE", 5, 0), ("23300 CE", 0.5, 0), ("23700 PE", 20, 1)])
def test_an_option_below_what_it_is_worth(store, contract, below, count):
    # each made-up bar runs from 1 below to 1 above its close, so its best price is 2 above the least it is worth
    fill(store, THURSDAY, price="23510")
    strike, right = contract.split()
    fill(store, THURSDAY, expiry=EXPIRY, price=f"{WORTH.format(23510)} + CASE WHEN strike = {strike} AND "
                                               f"\"right\" = '{right}' AND clock = '10:15' THEN -{below} ELSE 5 END")
    found = issues(Checker(store).day("NIFTY", THURSDAY), "below_intrinsic")
    assert found == [(f"NIFTY 2026-01-27 {contract}", "below_intrinsic", "fault", 1, "10:15")][:count]


def test_a_put_may_be_worth_less_than_strike_minus_index_before_expiry(store):
    fill(store, THURSDAY, price="23510")
    fill(store, THURSDAY, expiry=EXPIRY, price=f"{WORTH.format(23540)} + 5")  # all priced on a forward 30 points higher
    assert not issues(Checker(store).day("NIFTY", THURSDAY), "below_intrinsic")


def test_on_its_last_day_an_option_may_leave_the_index_in_the_last_half_hour(store):
    fill(store, EXPIRY, price="23510")
    fill(store, EXPIRY, expiry=EXPIRY, price="CASE WHEN clock >= '14:59' THEN 0.5 ELSE 2000 END")
    found = issues(Checker(store).day("NIFTY", EXPIRY), "below_intrinsic")
    assert found and {(count, at) for *_, count, at in found} == {(1, "14:59")}


@pytest.mark.tc("TC-F-10-6")
def test_an_option_counts_from_its_first_trade(store):
    far = "strike = 23700 AND \"right\" = 'CE'"
    good(store, but=f"NOT ({far} AND clock < '11:00') AND NOT ({far} AND clock = '13:00')")
    report = Checker(store).day("NIFTY", THURSDAY)
    assert issues(report) == [("NIFTY 2026-01-27 23700 CE", "missing", "fault", 1, "13:00")]
    assert report["coverage"]["options"]["expected"] == 9_750 - 105


def test_a_recording_that_began_late_is_missing_for_every_option(store):
    good(store, first="09:30")
    report = Checker(store).day("NIFTY", THURSDAY)
    assert report["coverage"]["options"] == {"expected": 9_750, "present": 9_750 - 15 * 26,
                                             "empty": [["09:15", "09:29"]], "sources": {"truedata": 9_360}}


@pytest.mark.tc("TC-F-11-8")
def test_an_option_that_never_traded_is_missing_all_day(store):
    good(store, but="strike <> 23400")
    report = Checker(store).day("NIFTY", THURSDAY)
    assert issues(report) == [(f"NIFTY 2026-01-27 23400 {r}", "missing", "fault", 375, "09:15") for r in ("CE", "PE")]
    assert report["coverage"]["options"]["present"] == 9_750 - 750


@pytest.mark.tc("TC-F-10-2")
def test_an_index_that_stands_still_is_the_auction_or_a_fault(store):
    still = "CASE WHEN clock >= '15:14' THEN 23500 ELSE 23500 + minute(start) END"
    fill(store, date(2026, 8, 4), price=still.replace("15:14", "15:15"))
    fill(store, date(2026, 7, 30), price=still)
    checker = Checker(store)
    assert issues(checker.day("NIFTY", date(2026, 8, 4)), "flat", "outside_session")[0] == (
        "NIFTY index", "outside_session", "market_event", 15, "15:15")
    assert not issues(checker.day("NIFTY", date(2026, 8, 4)), "flat")
    assert issues(checker.day("NIFTY", date(2026, 7, 30)), "flat", "outside_session") == [
        ("NIFTY index", "flat", "fault", 16, "15:14")]


@pytest.mark.tc("TC-F-10-7")
def test_a_halt_in_the_table_explains_missing_minutes(store, events):
    fill(store, THURSDAY, but="clock < '11:00' OR clock >= '11:30'")
    with_row = Checker(store, events=events).day("NIFTY", THURSDAY)
    without = Checker(store).day("NIFTY", THURSDAY)
    assert issues(with_row, "missing")[-1] == ("NIFTY index", "missing", "market_event", 30, "11:00")
    assert issues(without, "missing")[-1] == ("NIFTY index", "missing", "fault", 30, "11:00")
    assert with_row["coverage"]["spot"] == {"expected": 345, "present": 345, "empty": [], "sources": {"truedata": 345}}
    assert without["coverage"]["spot"]["empty"] == [["11:00", "11:29"]]


CALL = "strike = 23500 AND \"right\" = 'CE'"
INDEX = "23510 + 3 * (minute(start) % 7)"  # moves by up to 18 points
FAIR = f"greatest(CASE \"right\" WHEN 'CE' THEN {INDEX} - strike ELSE strike - ({INDEX}) END, 0) + 80"


@pytest.mark.parametrize("index, options, kind, count", [
    (INDEX, FAIR, None, 0),
    (INDEX, f"CASE WHEN {CALL} AND clock = '11:00' THEN 300 ELSE {FAIR} END", "parity", 1),  # one wild price
    (INDEX, f"CASE WHEN {CALL} AND clock BETWEEN '11:00' AND '11:09' THEN 40 ELSE {FAIR} END", "parity", 10),
    (INDEX, FAIR.replace("strike", "(strike + CASE strike WHEN 23600 THEN 50 ELSE 0 END)"), "parity", 375),
    (INDEX, FAIR.replace("'CE'", "CASE WHEN strike = 23400 THEN 'PE' ELSE 'CE' END"), "parity", 375),  # swapped
    (f"{INDEX} + CASE clock WHEN '12:00' THEN 490 ELSE 0 END", FAIR, "index_apart", 1),
    ("23510 + CASE WHEN clock >= '12:00' THEN 100 ELSE 0 END",  # the options do not follow the index any more
     FAIR.replace(INDEX, "23510"), "index_apart", 15),  # until the new distance is the usual one
    ("23510 + CASE WHEN clock >= '12:00' THEN hour(start) * 60 + minute(start) - 720 ELSE 0 END",  # they froze, and it
     FAIR.replace(INDEX, "23510"), "index_apart", 85),                                            # drifts away slowly
    (INDEX, FAIR.replace("minute(start)", "minute(start - INTERVAL 1 MINUTE)"), "shifted", 375),
])
def test_options_that_do_not_fit_each_other_or_the_index(store, index, options, kind, count):
    fill(store, THURSDAY, price=index)
    fill(store, THURSDAY, expiry=EXPIRY, price=options)
    found = issues(Checker(store).day("NIFTY", THURSDAY), "parity", "index_apart", "shifted")
    assert [(k, n) for _, k, label, n, _ in found] == ([(kind, count)] if kind else [])


@pytest.mark.parametrize("change, count", [("high = 500", 1), ("low = 0.05", 1), ("high = high + 15", 0)])
def test_one_high_or_low_far_beyond_the_prices_around_it(store, change, count):
    fill(store, THURSDAY)
    with store.connect() as con:
        con.execute(f"CREATE TABLE new_bars ({COLUMNS})")
        con.execute("INSERT INTO new_bars SELECT DATE '2026-01-27', strike, \"right\", "
                    "start AT TIME ZONE 'Asia/Kolkata', 90, 91, 89, 90, 65, 130, 'truedata' FROM generate_series("
                    "TIMESTAMP '2026-01-22 09:15', TIMESTAMP '2026-01-22 15:29', INTERVAL 1 MINUTE) t(start), "
                    "range(23200, 23850, 50) s(strike), (VALUES ('CE'), ('PE')) r(\"right\")")
        con.execute(f"UPDATE new_bars SET {change} WHERE strike = 23550 AND \"right\" = 'PE' "
                    "AND strftime(start, '%H:%M') = '13:00'")
        store.put(con, "options", "NIFTY")
    assert issues(Checker(store).day("NIFTY", THURSDAY), "spike") == [
        ("NIFTY 2026-01-27 23550 PE", "spike", "fault", 1, "13:00")][:count]


def test_a_bar_without_a_trade_is_no_price(store):
    fill(store, THURSDAY)
    fill(store, THURSDAY, expiry=EXPIRY, source="zerodha")
    with store.connect() as con:
        path = store.files("options", "NIFTY", THURSDAY, THURSDAY)[0]
        con.execute(f"CREATE TABLE new_bars AS SELECT * REPLACE (0 AS volume) FROM '{path}' WHERE strike = 23500 "
                    "AND strftime(start, '%H:%M') BETWEEN '10:00' AND '10:59'")
        store.put(con, "options", "NIFTY")
    report = Checker(store).day("NIFTY", THURSDAY)
    assert report["coverage"]["options"]["present"] == 9_750 - 120
    assert report["coverage"]["money"] == {"expected": 2_250, "present": 2_130}


def test_the_strikes_at_the_money_are_expected_from_the_first_minute(store):
    good(store, but="NOT (strike = 23500 AND clock < '10:30')")
    report = Checker(store).day("NIFTY", THURSDAY)
    assert report["coverage"]["money"] == {"expected": 2_250, "present": 2_250 - 150}
    assert issues(report)[0] == ("NIFTY 2026-01-27 23500 CE", "missing", "fault", 75, "09:15")


def test_no_future_at_all_is_not_a_fault_but_a_hole_in_it_is(store):
    fill(store, THURSDAY)
    assert not [i for i in Checker(store).day("NIFTY", THURSDAY)["issues"] if "futures" in i["instrument"]]
    fill(store, THURSDAY, segment="futures", but="clock <> '10:00'")
    assert ("NIFTY futures", "missing", "fault", 1, "10:00") in issues(Checker(store).day("NIFTY", THURSDAY))


def test_bars_outside_the_session(store):
    day = date(2026, 12, 29)  # an expiry day under the hours since 7 December
    fill(store, day, first="09:07", last="15:31")  # pre-open, and the auction
    fill(store, day, first="15:50", last="15:51")  # the closing value comes up to ten minutes after the close
    fill(store, day, first="03:35", last="03:44")
    fill(store, day, expiry=day, last="15:31", strikes=range(23_500, 23_550, 50))
    fill(store, day, expiry=date(2027, 1, 5), last="15:46", strikes=range(23_500, 23_550, 50))
    found = issues(Checker(store).day("NIFTY", day), "outside_session")
    assert found == [
        ("NIFTY 2026-12-29 options", "outside_session", "fault", 2, "15:31"),
        ("NIFTY 2026-12-29 options", "outside_session", "market_event", 2, "15:30"),  # stamped with the close
        ("NIFTY 2027-01-05 options", "outside_session", "fault", 2, "15:46"),
        ("NIFTY 2027-01-05 options", "outside_session", "market_event", 2, "15:45"),
        ("NIFTY index", "outside_session", "fault", 12, "03:35"),
        ("NIFTY index", "outside_session", "market_event", 10, "09:07")]


@pytest.mark.tc("TC-F-11-5")
@pytest.mark.parametrize("day, expiry, until, options", [
    (date(2026, 7, 31), date(2026, 8, 4), "15:29", 375),   # F&O to 15:30
    (date(2026, 8, 3), date(2026, 8, 4), "15:39", 385),    # to 15:40
    (date(2026, 12, 1), date(2026, 12, 1), "15:39", 385),  # also on the last day of a contract
    (date(2026, 12, 7), date(2026, 12, 8), "15:44", 390),  # to 15:45
    (date(2026, 12, 8), date(2026, 12, 8), "15:29", 375),  # but not on its last day
])
def test_options_are_expected_until_their_own_close(store, day, expiry, until, options):
    fill(store, day)
    fill(store, day, expiry=expiry, last=until)
    report = Checker(store).day("NIFTY", day)
    assert report["coverage"]["options"]["expected"] == report["coverage"]["options"]["present"] == options * 26
    if options > 375:
        fill(store, day, expiry=expiry, last=until, source="zerodha", but="clock < '10:00'")  # both are counted once
        assert Checker(store).day("NIFTY", day)["coverage"]["options"]["sources"] == {
            "truedata": (options - 45) * 26, "zerodha": 45 * 26}


@pytest.mark.tc("TC-F-11-9")
@pytest.mark.parametrize("spot, atm", [(23_524.95, 23_500), (23_525.0, 23_550)])
def test_the_money_is_the_nearest_strike_and_a_tie_goes_up(store, spot, atm):
    fill(store, THURSDAY, price=str(spot))
    fill(store, THURSDAY, expiry=EXPIRY, strikes=range(atm, atm + 50, 50))
    only_the_money = replace(settings.prices(), dq_strikes=0)
    report = Checker(store, chosen=only_the_money).day("NIFTY", THURSDAY)
    assert report["coverage"]["options"] == {"expected": 750, "present": 750, "empty": [], "sources": {"truedata": 750}}


def test_the_money_uses_the_last_index_price_known_and_waits_for_the_first(store):
    fill(store, THURSDAY, price="23500", first="09:20", last="09:59")
    fill(store, THURSDAY, expiry=EXPIRY, strikes=range(23_500, 23_550, 50))
    report = Checker(store, chosen=replace(settings.prices(), dq_strikes=0)).day("NIFTY", THURSDAY)
    assert report["coverage"]["options"]["expected"] == 2 * 370 == report["coverage"]["options"]["present"]
    assert report["coverage"]["spot"]["empty"] == [["09:15", "09:19"], ["10:00", "15:29"]]


def test_a_day_without_an_index_price_expects_nothing_it_cannot_name(store):
    fill(store, THURSDAY, expiry=EXPIRY)
    report = Checker(store).day("NIFTY", THURSDAY)
    assert report["coverage"]["options"]["expected"] == 0 and report["coverage"]["spot"]["present"] == 0


def test_bars_on_a_closed_day_and_a_day_whose_hours_are_not_known(store):
    fill(store, date(2026, 1, 26))
    fill(store, date(2026, 11, 8), first="14:20")
    checker = Checker(store)
    holiday = checker.day("NIFTY", date(2026, 1, 26))
    assert holiday["trading"] is False and issues(holiday) == [("NIFTY index", "closed_day", "fault", 375, "09:15")]
    muhurat = checker.day("NIFTY", date(2026, 11, 8))
    assert "special_session" in muhurat["unknown"] and "coverage" not in muhurat


@pytest.mark.tc("TC-F-10-5", "TC-F-10-4")
def test_the_saved_report_has_all_fields_and_the_same_bytes_every_time(store):
    good(store, but="strike <> 23400 AND clock <> '12:00'")
    checker = Checker(store)
    path = checker.save("NIFTY", THURSDAY)
    first = path.read_bytes()
    assert path == store.root / "dq" / "NIFTY" / "2026-01-22.json" and Checker(store).save("NIFTY", THURSDAY) == path
    assert path.read_bytes() == first
    report = json.loads(first)
    assert report["issues"] and report["basis"] == basis()
    for issue in report["issues"]:
        assert set(issue) == {"date", "instrument", "kind", "label", "count", "example"} and all(issue.values())


@pytest.mark.parametrize("row, message", [
    ("2026-01-22,NSE,11:30,11:00,halt,x", "later end"), ("2026-01-22,NSE,11:00,11:30,,x", "kind"),
    ("2026-01-22,NSE,11,11:30,halt,x", "11"), ("2026-01-22,NSE,11:00,11:30,halt,", "source")])
def test_a_wrong_event_stops_the_check(tmp_path, row, message):
    path = tmp_path / "market_events.csv"
    path.write_text(f"date,exchange,start,end,kind,source\n{row}\n")
    with pytest.raises(TableError, match=message):
        load_events(path)


@pytest.mark.tc("TC-F-09a-4", "TC-F-09b-5")
def test_only_new_changed_or_outdated_days_are_checked(store, tmp_path):
    for day in (date(2026, 1, 21), date(2026, 1, 27)):
        fill(store, day)
    checker = Checker(store)
    days = [date(2026, 1, d) for d in (21, 22, 23, 27)]  # 24 and 25 are a weekend, 26 a holiday
    assert check(checker, "NIFTY", set(), lambda _: None) == days
    assert check(checker, "NIFTY", set(), lambda _: None) == []
    assert check(checker, "NIFTY", {days[1]}, lambda _: None) == [days[1]]
    (store.root / "dq" / "NIFTY" / "2026-01-23.json").write_text("{")
    assert check(checker, "NIFTY", set(), lambda _: None) == [days[2]]
    checker.basis = "other rules"
    assert check(checker, "NIFTY", set(), lambda _: None) == days
    assert check(Checker(Store(tmp_path / "empty")), "NIFTY", set()) == []
