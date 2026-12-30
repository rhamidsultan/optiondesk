"""The page of a day's backtest over the web: every kind of day, odd addresses, figures that add up (B-15)."""
from __future__ import annotations

import csv
import html
import io
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, time
from decimal import Decimal as D

import pytest

from optiondesk import env
from optiondesk.prices.store import Store
from optiondesk.web import backtest_page
from optiondesk.web.app import create_app
from tests.price_files import any_day, fill, report
from tests.unit.test_backtest_engine import DAY, EXPIRY, STRIKES, prices
from tests.unit.test_backtest_page import page
from tests.unit.test_sign_in import A, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("BT-12", "DATA-09")
tc = pytest.mark.tc
on = date.fromisoformat


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Store:
    """From a Muhurat hour in October to Budget Sunday: one day of each kind, for the usual settings."""
    s = prices(tmp_path_factory.mktemp("prices"))
    for day, vix in (("2026-01-21", 14), ("2026-01-22", 14.5), ("2026-01-23", 30), ("2026-02-01", 14)):
        fill(s, on(day), underlying="INDIAVIX", price=str(vix))
        if day != "2026-01-22":
            fill(s, on(day), price="23490")
            report(s, on(day), expiry=EXPIRY)
    fill(s, on("2026-01-27"), price="23490")  # never checked
    fill(s, on("2025-10-21"), first="13:45", last="14:44")
    report(s, on("2025-10-21"))
    return s


@pytest.fixture
def phone(w, store):  # noqa: F811
    w.app = create_app(env.Environment("staging"), "a" * 40, "0.0.0", w.settings, w.store, store.root)
    browser = w.browser(A)
    w.enrol(browser)
    return browser


def words(body: str) -> str:
    return " ".join(html.unescape(re.sub(r"<svg.*?</svg>|<[^>]+>", " ", body, flags=re.S)).split())


@tc("TC-B-15-1")
def test_every_kind_of_day_has_a_page(phone):
    for day, says in {
            "2025-10-21": "left this day alone: these options were not traded at the entry time.",
            "2026-01-21": "left this day alone: India VIX of the day before is not known.",
            "2026-01-23": "left this day alone: India VIX 30.00 is above 25.",
            "2026-01-24": "The market was closed that day.",  # a Saturday
            "2026-01-26": "The market was closed that day.",  # a holiday
            "2026-01-27": "left this day alone: its prices are not here, or not checked.",
            "2026-01-28": "left this day alone: its prices are not here, or not checked.",
            "2026-02-01": "left this day alone: Union Budget.",
            "2025-10-20": "Its prices are not here. Stored are Tue 21 Oct 2025 to Sun 1 Feb 2026.",
            "0001-01-01": "Its prices are not here.", "9999-12-31": "Its prices are not here."}.items():
        answer = phone.get("/backtest", params={"date": day})
        text = words(answer.text)
        assert answer.status_code == 200 and says in text, (day, text[:600])
        assert "nothing sold" in text or ": none" in text, day
        assert "<table" not in answer.text and "The settings" in text
        file = phone.get("/backtest.csv", params={"date": day})
        assert (file.status_code, file.text.count("\n")) in ((404, 0), (200, 1)), day  # no trades: at most the header
    sold = words(phone.get("/backtest", params={"date": str(DAY)}).text)
    assert "India VIX 14.50; NIFTY opened 0.04% above the close before" in sold and "09:20 Sold the call" in sold
    assert "Union Budget" in words(phone.get("/backtest").text)  # without a day: the last stored one


@pytest.mark.parametrize("asked", [
    "", " ", "2026-02-30", "2026-1-22", "20260122", "2026-W04-4", "２０２６-０１-２２", "-1", "None",
    "2026-01-22T09:20", "2026-01-22\n", "2026-01-22'--", "\"><script>alert(1)</script>", "' onfocus='alert(1)",
    "../../etc/passwd", "%00", "\x00", "a" * 5_000])
def test_a_hostile_address_is_refused_and_never_repeated(phone, asked):
    answer = phone.get("/backtest", params={"date": asked})
    assert answer.status_code == 400 and "That is not a day." in answer.text
    shown = answer.text.replace("a" * 40, "")  # the commit
    assert not any(text in shown for text in ("alert(1)", "passwd", "aaaa"))
    assert phone.get("/backtest.csv", params={"date": asked}).status_code == 404


def test_other_names_and_two_days_in_the_address(phone):
    assert phone.get(f"/backtest?date={DAY}&date=<script>").status_code == 400  # the last one counts
    one = phone.get(f"/backtest?date=<script>&date={DAY}&strike=0&lots=1000000&spec=../secrets")
    assert one.status_code == 200 and "1 lot of 65" in words(one.text) and "secrets" not in one.text
    assert phone.post(f"/backtest?date={DAY}").status_code == 405


def test_the_same_day_asked_four_times_at_once(phone):
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda _: phone.get("/backtest", params={"date": str(DAY)}), range(4)))
    # "expires at" of the session is the same too: nothing of an answer belongs to the request before it
    assert {a.status_code for a in answers} == {200} and len({a.text for a in answers}) == 1


@tc("TC-B-15-3")
@pytest.mark.parametrize("spec", [{}, {"lots": 28, "reentries": 0}, {"day_stop": 1_500.0}])
def test_the_file_gives_the_result_of_the_page_to_the_paisa(store, spec):
    text = page(store, str(DAY), **spec)[2]
    rows = [r for r in csv.DictReader(io.StringIO(backtest_page.as_csv(store, str(DAY), any_day(**spec)))) if r["side"]]
    gross = sum((1 if r["side"] == "sell" else -1) * D(r["price"]) * int(r["units"]) for r in rows)
    slipped = sum(abs(D(r["price"]) - D(r["market_price"])) * int(r["units"]) for r in rows)
    charges = sum(D(r["charges"]) for r in rows)

    def shown(name: str) -> D:
        sign, amount = re.search(name + r"\D*?([+−]?)₹([\d,]+\.\d\d)", text).groups()
        return D(amount.replace(",", "")) * (-1 if sign == "−" else 1)

    assert shown("Result") == gross - charges and shown("Slippage in it") == slipped
    assert shown(r"Thu 22 Jan 2026:") == gross - charges and f"{charges:,.2f} of charges" in text and len(rows) >= 4


@tc("TC-B-15-1")
@pytest.mark.parametrize("story, but, spec, says", [
    ("CASE WHEN clock < '10:00' OR \"right\" = 'PE' THEN 100 ELSE 115 END", "TRUE", {"day_stop": 500.0},
     "10:01 Bought back the call the day's loss limit, seen when the minute was over 115.25"),
    ("CASE WHEN clock < '10:00' THEN 100 ELSE 80 END", "TRUE", {"day_target": 1_000.0},
     "10:01 Bought back the put the day's profit target 80.25"),
    ("100", "clock < '15:15'", {}, "15:29 Bought back the put no later price was there 100.25"),
    ("CASE WHEN clock = '10:00' AND \"right\" = 'CE' THEN 129 ELSE 100 END", "TRUE", {"reentry_drop_pct": 20.0},
     "10:01 Sold the call again 20% below its high, ₹104.00 99.75"),  # its high was 130
])
def test_every_reason_has_words(tmp_path, story, but, spec, says):
    text = page(prices(tmp_path, story=story, but=but), **spec)[2]
    assert says in text and "makes the same trades" in text


def test_a_pair_that_ends_the_same_day(tmp_path):
    s = Store(tmp_path)
    fill(s, EXPIRY, price="23490")
    fill(s, EXPIRY, expiry=EXPIRY, strikes=STRIKES, price="100")
    report(s, EXPIRY)
    assert "23,500 straddle, 1 lot of 65, expires this day." in page(s)[2]


# --- what the page or the file does not say

@tc("TC-B-15-2")
def test_prices_after_the_last_trade_do_not_hide_the_warning(tmp_path):
    """Every price from entry to exit is TrueData's; from 15:20 on Zerodha's are there too. "Days priced from TrueData
    alone are marked" (B-15): a stop may have been missed as on any other such day."""
    s = prices(tmp_path)
    fill(s, DAY, expiry=EXPIRY, strikes=STRIKES, first="15:20", price="90", source="zerodha")
    assert "so a stop may have been missed" in page(s)[2]


@tc("TC-B-15-2")
def test_every_fill_says_which_prices_it_used(tmp_path):
    """B-15 AC2: "Given each fill, When it is listed, Then it says which data it used"."""
    s = prices(tmp_path, story="100", but="clock < '12:00'")
    fill(s, DAY, expiry=EXPIRY, strikes=STRIKES, first="12:00", price="100", source="zerodha")
    trades = backtest_page.as_csv(s, str(DAY), any_day()).splitlines()[1:]
    assert ["truedata" in t for t in trades] == [True, True, False, False]
    assert ["zerodha" in t for t in trades] == [False, False, True, True]


def test_the_number_of_orders_is_that_of_the_charges(store):
    """1,820 units go out as 1,800 and 20: eight orders, not four. The page has one lot today."""
    assert "of charges at Zerodha for 8 orders" in page(store, str(DAY), lots=28, reentries=0, leg_stop_pct=500.0)[2]


def test_an_expiry_further_away_has_a_page_too(tmp_path):
    """The page has the usual settings today (min_dte 0); with min_dte above 7 or so it would be an error 500."""
    s = Store(tmp_path)
    fill(s, DAY, price="23490")
    fill(s, DAY, expiry=on("2026-02-10"), strikes=STRIKES, price="100")
    report(s, DAY, expiry=EXPIRY)
    assert page(s, min_dte=14, exit_time=time(15, 0))[0] == 200
