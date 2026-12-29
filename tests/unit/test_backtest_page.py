"""The page of one day's backtest (PBI B-15, #38). The day is the one worked out by hand in test_backtest_engine."""
import csv
import html
import io
import re

import pytest

from optiondesk.prices.store import Store
from optiondesk.web import backtest_page
from tests.price_files import any_day, fill, report
from tests.unit.test_backtest_engine import DAY, EXPIRY, prices
from tests.unit.test_sign_in import A, World, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("BT-12", "DATA-09")
tc = pytest.mark.tc


def page(store: Store | None, day: str | None = None, **spec) -> tuple[int, str, str]:
    status, body = backtest_page.body(store, day, spec=any_day(**spec))
    return status, body, " ".join(html.unescape(re.sub(r"<svg.*?</svg>|<[^>]+>", " ", body, flags=re.S))
            .replace("\u2060", "").split())


@pytest.fixture
def store(tmp_path) -> Store:
    return prices(tmp_path)


@tc("TC-B-15-1")
def test_every_line_of_the_day_with_its_reason(store):
    status, body, text = page(store)
    rows = [" ".join(html.unescape(re.sub(r"<[^>]+>", " ", r)).split())
            for r in re.findall(r"<tr[^>]*><td>.*?</tr>", body)]
    assert status == 200 and rows == [
        "09:20 Sold the call 99.75", "09:20 Sold the put 99.75",
        "10:00 Bought back the call stop at ₹129.70; the minute began at ₹135.00 135.50",
        "10:00 Stop of the put moved to its sold price, because the other one stopped 99.75",
        "10:30 Sold the call again back at its first price, ₹99.75 89.75",
        "15:15 Bought back the call exit time 90.25", "15:15 Bought back the put exit time 60.25"]
    assert "Backtest, Thu 22 Jan 2026: +₹" in text  # 211.25 before charges
    assert "+₹211.25 before ₹" in text and "of charges at Zerodha for 6 orders" in text
    assert "23,500 straddle, 1 lot of 65, expires Tue 27 Jan 2026. NIFTY stood at 23,499.00 at 09:20." in text
    assert "No order was placed." in text and "A second calculation makes the same trades." in text
    assert body.count('<circle class="dot call sold"') == 2 and body.count('<circle class="dot put bought"') == 1


@tc("TC-B-15-2")
def test_what_the_prices_were_and_what_is_a_guess(store):
    text = page(store)[2]
    assert "Prices from TrueData." in text and "so a stop may have been missed" in text and "are thin" not in text
    report(store, DAY, expiry=EXPIRY, options=9_000)
    assert "are thin, but not those of the two options" in page(store)[2]


def test_doubts_are_counted(tmp_path):
    both = "CASE WHEN clock = '10:00' THEN 129 WHEN clock = '10:01' THEN 130 ELSE 100 END"
    # at 10:00 both stop, at 10:02 both are sold again; nobody trades at 12:00 and at the exit time
    store = prices(tmp_path, story=both, but="clock NOT IN ('12:00', '15:15')")
    text = page(store, trail_to_cost=False)[2]
    assert "In 2 minutes both options reached a level; which came first is a guess." in text
    assert "Orders waited 2 minutes for a price." in text and (
        "In 1 minute an option it had sold had no price, so its stop could not be seen." in text)
    assert "stop at ₹129.70; the minute's high was ₹130.00" in text and "however far the price ran" in text


@tc("TC-B-15-3")
def test_the_file_has_the_lines_of_the_page(store):
    rows = list(csv.DictReader(io.StringIO(backtest_page.as_csv(store, str(DAY), any_day()))))
    assert len(rows) == 7 and [r["reason"] for r in rows].count("square-off") == 2
    assert rows[2] | {"charges": ""} == {
        "date": "2026-01-22", "time": "10:00", "strike": "23500", "right": "CE", "expiry": "2026-01-27", "side": "buy",
        "units": "65", "price": "135.50", "market_price": "135.00", "level": "129.70", "reason": "stopped",
        "charges": "", "prices_from": "truedata"}
    charged = round(sum(float(r["charges"] or 0) for r in rows), 2)
    assert f"before ₹{charged:.2f} of charges" in page(store)[2]
    for wrong in (None, "", "soon", "2026-01-26", "2028-01-03"):
        assert backtest_page.as_csv(store, wrong) is None


@pytest.mark.parametrize("day, status, says", [
    ("2026-01-26", 200, "Mon 26 Jan 2026: none Its prices are not here. Stored are"),
    ("soon", 400, "That is not a day."), ("<b>", 400, "That is not a day."),
    ("2028-01-03", 200, "Its prices are not here.")])
def test_a_day_without_a_backtest(store, day, status, says):
    code, body, text = page(store, day)
    assert code == status and says in text and "<b>" not in body and 'id="pick"' in body


def test_a_closed_day_and_one_left_alone(store):
    fill(store, DAY.replace(day=27), price="23500")
    assert "The market was closed that day." in page(store, "2026-01-26")[2]
    left = page(store, "2026-01-27")[2]
    assert "The strategy left this day alone: its prices are not here, or not checked." in left
    status, body = backtest_page.body(store, str(DAY))  # the usual settings
    assert status == 200 and "left this day alone:</strong> India VIX is not known." in body
    assert f'href="/straddle?date={DAY}#result"' in body and "<svg" not in body


def test_the_settings_are_all_there(store):
    text = page(store, reentries=4)[2]
    assert "Times a stopped leg is sold again 4 per leg a day" in text and "Close everything at 15:15" in text


def test_without_prices_and_without_a_sign_in(w):  # noqa: F811
    assert "No prices here yet" in page(None)[2] and backtest_page.as_csv(None, str(DAY)) is None
    phone = w.browser(A)
    assert phone.get("/backtest").status_code == 303 and phone.get("/backtest.csv").status_code == 303
    w.enrol(phone)
    assert "No prices here yet" in phone.get("/backtest").text and 'href="/backtest"' in phone.get("/").text
    assert phone.get(f"/backtest.csv?date={DAY}").status_code == 404
