"""Coverage, the month view and what a stranger may type (PBI F-11, #12): the tester's cases."""
import csv
import html
import random
import re
from calendar import monthrange
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

import optiondesk
from optiondesk import settings
from optiondesk.prices.coverage import coverage, one_day
from optiondesk.prices.quality import Checker
from optiondesk.prices.store import Store
from optiondesk.web import prices_page
from tests.price_files import fill, report

pytestmark = pytest.mark.req("DATA-09")
tc = pytest.mark.tc
D = date.fromisoformat
DAY, TODAY = D("2026-01-28"), D("2027-01-07")
TABLES = Path(optiondesk.__file__).parent / "reference_data" / "calendar"


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "prices")


def words(body: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


@tc("TC-F-11-1", "TC-F-11-3")
def test_random_shares_are_classified_like_whole_numbers(store):
    draw = random.Random(11)
    for _ in range(300):
        parts = {}
        for name in ("spot", "options"):
            expected = draw.choice([100, 375, 385, 9_750, draw.randrange(1, 10_000)])
            limit = expected * draw.choice([80, 99, 100]) / 100
            parts[name] = min(max(int(limit) + draw.choice([-1, 0, 1]), 0), expected), expected
        (spot, spots), (options, all_options) = parts["spot"], parts["options"]
        report(store, DAY, spot=spot, options=options, expected=(spots, all_options))
        found = one_day(store, "NIFTY", DAY)

        def least(pct, parts=parts):
            return all(100 * p >= pct * e for p, e in parts.values())

        assert found.state == ("complete" if least(99) else "thin" if least(80) else "missing"), parts
        assert found.reasons == [f"{n}_pct={1000 * p // e // 10}.{1000 * p // e % 10}"
                                 for n, (p, e) in (parts | {"money": parts["options"]}).items() if 100 * p < 99 * e]


@tc("TC-F-11-3")
@pytest.mark.parametrize("limit, present, state", [
    (99.5, 995, "complete"), (99.9, 998, "thin"), (99.3, 993, "complete"),
    (99.9, 999, "complete")])
def test_a_limit_with_a_decimal_is_reached_exactly(store, limit, present, state):
    report(store, DAY, options=present, expected=(375, 1000))
    assert one_day(store, "NIFTY", DAY, replace(settings.prices(), coverage_complete_pct=limit)).state == state


def open_days(first: date, last: date) -> set[date]:
    """Read from the two calendar tables with nothing but the csv module."""
    def rows(name):
        with (TABLES / name).open(newline="") as f:
            return list(csv.DictReader(f))
    closed = {D(r["date"]) for r in rows("holidays.csv")}
    special = {D(r["date"]) for r in rows("special_sessions.csv") if r["kind"] != "mock"}
    every = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return {d for d in every if d in special or d.weekday() < 5 and d not in closed}


@tc("TC-F-11-10", "TC-F-11-12")
def test_every_month_shows_each_day_once_under_its_weekday(store):
    first, last = D("2024-10-15"), D("2027-01-06")
    fill(store, first, last="09:15")
    fill(store, last, last="09:15")
    traded = open_days(first, last)
    assert [d.date for d in coverage(store, "NIFTY", first, last)] == sorted(traded)
    assert {D(d) for d in ("2024-11-01", "2025-02-01", "2025-10-21", "2026-02-01", "2026-11-08")} <= traded
    months = sorted({d.replace(day=1) for d in traded})
    assert len(months) == 28
    for n, month in enumerate(months):
        in_month = {d for d in traded if d.replace(day=1) == month}
        chosen = max(in_month)
        status, body = prices_page.body(store, str(chosen), TODAY)
        assert status == 200 and f"<h2>{month:%B %Y}</h2>" in body
        wide = 7 if any(d.weekday() > 4 for d in in_month) else 5
        table = re.search(r'<table class="month">.*?</table>', body)[0]
        assert table.count("<th ") == wide
        shown = Counter()
        for week in re.findall(r"<tr>(<td>.*?)</tr>", table):
            cells = re.findall(r"<td>(.*?)</td>", week)
            assert len(cells) == wide and any(cells)
            for column, cell in enumerate(cells):
                if cell:
                    day = month.replace(day=int(re.search(r">(\d+)<", cell)[1]))
                    shown[day] += 1
                    assert day.weekday() == column
                    link = re.search(r'href="/data\?date=(\S+?)#day"', cell)
                    assert (link and D(link[1])) == (day if day in traded else None)
        days = [month.replace(day=d) for d in range(1, monthrange(month.year, month.month)[1] + 1)]
        assert shown == Counter(d for d in days if d.weekday() < wide)
        steps = re.search(r'<nav class="steps".*?</nav>', body)[0]
        around = [m for m in months[max(n - 1, 0):n + 2] if m != month]
        assert re.findall(r"date=(\S+?)\"", steps) == [str(max(d for d in traded if d.replace(day=1) == m))
                                                       for m in around]


@tc("TC-F-11-13")
@pytest.mark.parametrize("typed", ["", " ", "2026-1-22", "2026-02-30", "2026-01-22T00:00", "2026-01-22\n", "2026-W04-4",
                                   "٢٠٢٦-٠١-٢٢", "２０２６-０１-２２", "-2026-01-22", "../../etc/passwd",
                                   "2026-01-22' OR 1=1--", "<script>alert(1)</script>", "\x00", "9" * 10_000])
def test_whatever_is_typed_as_a_day_is_refused_and_not_repeated(store, typed):
    fill(store, D("2026-01-22"), last="09:15")
    status, body = prices_page.body(store, typed, TODAY)
    assert status == 400 and "That is not a day." in body and "script" not in body and "passwd" not in body
    for name in ("from", "to"):
        query = {"from": "2026-01-22", "to": "2026-01-22", "underlying": "NIFTY"} | {name: typed}
        assert prices_page.as_json(store, query) == (
            400, {"error": f"{name} must be a day like 2026-01-31", "parameter": name})


@tc("TC-F-11-13")
def test_days_and_names_that_do_not_exist(store):
    fill(store, D("2026-01-22"), last="09:15")
    for far in ("0001-01-01", "9999-12-31", "2026-01-21", "2026-01-23"):
        status, body = prices_page.body(store, far, TODAY)
        assert status == 200 and "No prices of" in body
    for name in ("../../etc", "nifty", "INDIAVIX", "NIFTY/../NIFTY", "NIFTY\x00"):
        asked = {"from": "2026-01-22", "to": "2026-01-22", "underlying": name}
        assert prices_page.as_json(store, asked)[0] == 422


@tc("TC-F-11-4")
def test_a_store_with_only_a_closed_day_still_shows_a_page(store):
    fill(store, D("2026-01-26"))
    assert prices_page.body(store, None, TODAY)[0] == 200


@tc("TC-F-11-4")
def test_a_day_with_prices_that_is_not_checked_yet_is_not_called_empty(store):
    fill(store, D("2026-01-22"))  # what the page shows while the first import still runs, or after it was stopped
    text = words(prices_page.body(store, "2026-01-22", TODAY)[1])
    assert "Thu 22 Jan 2026: missing" in text and "not here, or not checked yet" in text


@tc("TC-F-11-1")
def test_options_nobody_could_count_are_not_called_all_there(store):
    fill(store, D("2026-01-22"), expiry=D("2026-01-27"))  # options, but no index to say where the money was
    Checker(store).save("NIFTY", D("2026-01-22"))
    text = words(prices_page.body(store, "2026-01-22", TODAY)[1])
    assert "Thu 22 Jan 2026: missing" in text and "All 0 prices" not in text
