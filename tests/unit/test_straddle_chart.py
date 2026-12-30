"""The price of a straddle through a day (PBI F-20, #193). Prices are made up so that every figure can be worked out by
hand; days, hours, expiries, lots and charges come from the real tables."""
import html
import json
import re
from datetime import date, datetime, time

import pytest

from optiondesk.contracts import at_the_money
from optiondesk.prices.store import INDIA, Store
from optiondesk.prices.straddle import CannotDraw, pair
from optiondesk.web import straddle_page
from tests.price_files import fill, report
from tests.unit.test_sign_in import A, World, url, w  # noqa: F401  (fixtures)

pytestmark = [pytest.mark.req("UX-07"), pytest.mark.req("BT-01")]
DAY, EXPIRY, NEXT = date(2026, 1, 22), date(2026, 1, 27), date(2026, 2, 3)
STRIKES = range(23_400, 23_650, 50)
# the call loses 0.10 a minute from 150, the put gains 0.05 a minute from 100, counted from 09:15
MINUTE = "(hour(start) * 60 + minute(start) - 555)"
LEG = f"CASE \"right\" WHEN 'CE' THEN 150 - 0.1 * {MINUTE} ELSE 100 + 0.05 * {MINUTE} END + (strike - 23500) / 10"


@pytest.fixture
def store(tmp_path) -> Store:
    s = Store(tmp_path / "prices")
    fill(s, DAY, price=f"23490 + {MINUTE}")  # 23,494 at the end of the minute before 09:20, 23,524 before 09:50
    fill(s, DAY, expiry=EXPIRY, strikes=STRIKES, price=LEG)
    fill(s, DAY, expiry=NEXT, strikes=STRIKES, price=f"{LEG} + 200")
    return s


def drawn(store: Store, at: str = "09:20", **more):
    return pair(store, "NIFTY", DAY, time.fromisoformat(at), time(15, 15), **more)


def clock(text: str) -> datetime:
    return datetime.fromisoformat(f"2026-01-22T{text}").replace(tzinfo=INDIA)


@pytest.mark.tc("TC-F-20-1")
def test_the_pair_at_the_default_time(store):
    p = drawn(store)
    assert (p.strike, p.money, p.expiry, p.lot, p.index) == (23_500, 23_500, EXPIRY, 65, 23_494)
    assert p.expiries == [EXPIRY, NEXT] and p.sources == {"truedata": 750}
    assert (p.sold.call, p.sold.put, p.sold.both) == (149.5, 100.25, 249.75)  # 5 minutes after 09:15
    assert (p.bought.at, p.bought.call, p.bought.put) == (clock("15:15"), 114.0, 118.0)  # 360 minutes after
    assert p.gross == (24_975 - 23_200) * 65
    assert len(p.minutes) == 375 and (p.minutes[0].at, p.minutes[-1].at) == (clock("09:16"), clock("15:30"))
    first = p.minutes[0]
    assert (first.call, first.put, first.both, first.index) == (150.0, 100.0, 250.0, 23_490)
    lowest, highest = p.extremes()
    assert (lowest.at, lowest.both) == (clock("15:15"), 232.05)
    assert (highest.at, highest.both) == (clock("09:21"), 249.75)


@pytest.mark.tc("TC-F-20-2")
@pytest.mark.parametrize("at, index, strike", [
    ("09:16", 23_490, 23_500), ("09:20", 23_494, 23_500), ("09:50", 23_524, 23_500), ("09:51", 23_525, 23_550)])
def test_the_strike_uses_only_what_was_known(store, at, index, strike):
    p = drawn(store, at)
    assert (p.index, p.strike) == (index, strike)


def test_nothing_after_the_chosen_time_changes_the_strike_or_the_sale(store, tmp_path):
    other = Store(tmp_path / "other")
    fill(other, DAY, price=f"CASE WHEN clock < '09:50' THEN 23490 + {MINUTE} ELSE 30000 END")
    fill(other, DAY, expiry=EXPIRY, strikes=STRIKES, price=f"CASE WHEN clock <= '09:50' THEN {LEG} ELSE 1 END")
    a, b = drawn(store, "09:50"), drawn(other, "09:50")
    assert (a.strike, a.index, a.sold) == (b.strike, b.index, b.sold) and a.bought != b.bought


@pytest.mark.parametrize("price, strike", [(23_524.95, 23_500), (23_525.0, 23_550), (23_475.0, 23_500), (50.0, 50)])
def test_the_nearest_strike_and_a_tie_goes_up(price, strike):
    assert at_the_money(price, 50) == strike


@pytest.mark.tc("TC-F-20-3")
def test_charges_are_those_of_four_orders(store):
    p = drawn(store)
    # sell 149.50 and 100.25, buy 114.00 and 118.00, 65 units each, worked out from the rates of 22 Jan 2026 by hand:
    # brokerage 4 x 20; STT 0.1% of sales; NSE 0.03553% and SEBI Rs 10 a crore of all; stamp 0.003% of purchases;
    # GST 18% of brokerage and fees
    sales, buys = 65 * (149.5 + 100.25), 65 * (114 + 118)
    fees = (sales + buys) * (0.0003553 + 0.000001)
    by_hand = 80 + sales * 0.001 + fees + buys * 0.00003 + 0.18 * (80 + fees)
    assert p.charges() == pytest.approx(by_hand * 100, abs=8)  # each part of each order is rounded to a paisa


@pytest.mark.tc("TC-F-20-4")
def test_another_strike_time_or_expiry(store):
    p = drawn(store, "11:00", strike=23_600, expiry=NEXT)
    assert (p.strike, p.money, p.expiry) == (23_600, 23_600, NEXT)
    assert (p.sold.call, p.sold.put) == (349.5, 315.25)
    assert drawn(store, strike=23_400).money == 23_500
    assert drawn(store, "15:20", strike=23_500).bought.at == clock("15:29")  # after the usual exit: the last one


@pytest.mark.tc("TC-F-20-5")
def test_a_missing_or_untraded_minute_stays_a_gap(store):
    with store.connect() as con:
        path = store.files("options", "NIFTY", DAY, DAY, expiry=EXPIRY)[0]
        con.execute(f"CREATE TABLE new_bars AS SELECT * REPLACE (CASE WHEN strike = 23500 AND \"right\" = 'PE' AND "
                    f"strftime(start, '%H:%M') = '10:00' THEN 0 ELSE volume END AS volume) FROM '{path}' "
                    "WHERE NOT (strike = 23500 AND \"right\" = 'CE' "
                    "AND strftime(start, '%H:%M') IN ('09:20', '12:00'))")
        store.put(con, "options", "NIFTY", whole=True)
    p = drawn(store)
    at = {f"{m.at:%H:%M}": m for m in p.minutes}
    assert at["12:01"].call is None and at["12:01"].both is None and at["12:01"].put == 108.25
    assert at["10:01"].put is None and at["10:01"].call == 145.5
    assert p.sold is None and p.gross is None and p.charges() is None  # no call at 09:20, so nothing was sold
    status, body = straddle_page.body(store, {"date": str(DAY)})
    assert status == 200 and "no price at that time" in body and "One lot" not in body
    assert ">sold</text>" not in body and "in between" not in body and "bought back" not in body
    call = re.search(r'<path class="line call" d="(.*?)"', body)[1]
    assert call.count("M") == 3  # three pieces: two minutes are missing


@pytest.mark.tc("TC-F-20-6")
@pytest.mark.parametrize("day, at, more, says", [
    (date(2026, 1, 26), "09:20", {}, "closed"),
    (DAY, "15:30", {}, "09:15 to 15:30"), (DAY, "09:14", {}, "09:15 to 15:30"),
    (DAY, "09:15", {}, "no index price before that time"),
    (DAY, "09:20", {"expiry": date(2026, 2, 10)}, "Tue 27 Jan and Tue 3 Feb"),
    (date(2025, 10, 21), "09:20", {}, "13:45 to 14:45"),
])
def test_what_cannot_be_drawn_is_said(store, day, at, more, says):
    with pytest.raises(CannotDraw, match=says):
        pair(store, "NIFTY", day, time.fromisoformat(at), time(15, 15), **more)


def test_a_contract_on_its_last_day_stops_at_its_own_close(tmp_path):
    store, day = Store(tmp_path), date(2026, 12, 29)
    fill(store, day, price="25250")
    fill(store, day, expiry=day, strikes=range(25_250, 25_300, 50), price=LEG)
    fill(store, day, expiry=date(2027, 1, 5), last="15:44", strikes=range(25_250, 25_300, 50), price=LEG)
    assert pair(store, "NIFTY", day, time(9, 20), time(15, 15)).minutes[-1].at.time() == time(15, 30)
    later = pair(store, "NIFTY", day, time(9, 20), time(15, 15), expiry=date(2027, 1, 5))
    assert later.minutes[-1].at.time() == time(15, 45) and later.minutes[-1].index is None
    assert later.frozen == time(15, 30)
    auction = date(2026, 11, 3)
    fill(store, auction, price="25250")
    fill(store, auction, expiry=auction, strikes=range(25_250, 25_300, 50), price=LEG)
    assert "NIFTY stands still from 15:15, in the closing auction" in page(store, date=str(auction))[2]


# --- the page

def page(store: Store | None, **query: str) -> tuple[int, str, str]:
    status, body = straddle_page.body(store, query)
    return status, body, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body))
            .replace("\u2060", "").split())


@pytest.mark.tc("TC-F-20-7")
def test_the_page_in_words(store):
    report(store, DAY, expiry=EXPIRY)
    status, body, text = page(store)  # the last stored day, at the default time
    assert status == 200 and "23,500 straddle, Thu 22 Jan 2026 Expires Tue 27 Jan 2026." in text
    assert "If sold at 09:20 ₹249.75 call 149.50, put 100.25, NIFTY 23,494.00" in text
    assert "If bought back at 15:15 ₹232.00 call 114.00, put 118.00" in text
    gross, costs = 115_375, pair(store, "NIFTY", DAY, time(9, 20), time(15, 15)).charges()
    assert "One lot of 65 would have made" in text and "No order was placed." in text
    assert f"+₹{(gross - costs) / 100:,.2f} +₹1,153.75 before ₹{costs / 100:.2f} of charges" in text
    assert "Lowest in between ₹232.05 at 15:15" in text and "Highest in between ₹249.75 at 09:21" in text
    assert "The prices of this day" not in text  # the day is complete
    assert 'href="/straddle?date=2026-01-22&amp;time=09%3A20&amp;strike=23450#result"' in body
    assert 'time=09%3A20&amp;expiry=2026-02-03#result"' in body and "at the money" in text  # no strike is fixed by it
    assert "TrueData (750 minutes)" in text


def test_a_day_without_a_report_says_that_it_was_not_checked(store):
    assert "are missing : they are not checked yet. See the day" in page(store)[2]


def test_the_age_of_the_index_price_is_told(store, tmp_path):
    old = Store(tmp_path / "old")
    fill(old, DAY, price=f"23490 + {MINUTE}", but="clock < '10:00'")
    fill(old, DAY, expiry=EXPIRY, strikes=STRIKES, price=LEG)
    fill(old, DAY, expiry=NEXT, strikes=STRIKES, price=LEG)
    p = drawn(old, "12:00")
    assert (p.index, p.index_at) == (23_534, clock("10:00")) and drawn(store, "12:00").index_at == clock("12:00")
    assert "NIFTY 23,534.00 at 10:00" in page(old, time="12:00")[2]
    assert "NIFTY 23,654.00 Bought" not in page(store, time="12:00")[2] and " at 12:00 If bought" not in page(store)[2]


def test_a_sale_in_the_last_minute_is_never_bought_back(store):
    p = drawn(store, "15:29", strike=23_500)
    assert p.sold and p.bought is None and p.gross is None and p.extremes() is None
    text = page(store, time="15:29", strike="23500")[2]
    assert "no minute was left that day" in text and "One lot" not in text
    assert "From 15:15 on it is bought back in the last minute" in page(store, time="15:20", strike="23500")[2]
    assert "From 15:15 on" not in page(store)[2]


def test_minutes_without_a_price_are_counted(tmp_path):
    store = Store(tmp_path)
    fill(store, DAY, price=f"23490 + {MINUTE}")
    fill(store, DAY, expiry=EXPIRY, strikes=STRIKES, price=LEG, but="NOT (clock BETWEEN '10:00' AND '10:29')")
    fill(store, DAY, expiry=NEXT, strikes=STRIKES, price=LEG)
    assert drawn(store).unseen == 30 and "30 minutes have no price" in page(store)[2]


def test_every_minute_is_in_the_data_and_every_quarter_in_the_table(store):
    body = page(store)[1]
    points = json.loads(html.unescape(re.search(r'data-points="(.*?)"', body)[1]))
    assert len(points) == 375 and points[4][:5] == ["09:20", 249.8, 149.6, 100.2, 23_494]
    assert points[0][5] < points[1][5] and points[-1][5] == straddle_page.PLOT
    table = body.split("<table")[1]
    assert table.count('<th scope="row">') == 25 and '<th scope="row">09:30</th><td>249.30</td>' in table


@pytest.mark.tc("TC-F-20-8")
def test_a_thin_day_says_so(store):
    report(store, DAY, expiry=EXPIRY, options=9_000, empty=[["12:00", "12:29"]])
    text = page(store)[2]
    assert ("The prices of this day are thin : only 92.3% of the option prices; only 92.3% of the prices at the "
            "money; no option price 12:00–12:29 . See the day") in text
    report(store, DAY, expiry=EXPIRY, options=9_000)  # holes all over: no part of the day is empty
    assert "are thin : only 92.3% of the option prices; only 92.3% of the prices at the money. See" in page(store)[2]
    report(store, DAY, expiry=EXPIRY, issues=[{"date": str(DAY), "instrument": "NIFTY index", "kind": "flat",
                                               "label": "fault", "count": 30, "example": f"{DAY} 11:00"}])
    assert "are thin : prices that look wrong: 30. See the day" in page(store)[2]


@pytest.mark.tc("TC-F-20-9")
@pytest.mark.parametrize("query, status, says", [
    ({"date": "22/01/2026"}, 400, "That is not a day."), ({"expiry": "soon"}, 400, "That is not a day."),
    ({"time": "9:20"}, 400, "That is not a time."), ({"time": "25:00"}, 400, "That is not a time."),
    ({"strike": "<b>"}, 400, "That is not a strike."), ({"strike": "0"}, 400, "That is not a strike."),
    ({"date": "2026-01-26"}, 200, "No chart of Mon 26 Jan 2026. The market was closed that day."),
    ({"date": "2028-01-03"}, 200, "No chart of Mon 3 Jan 2028. The market rules of that day are not known."),
    ({"strike": "24000"}, 200, "No prices of this strike and expiry are stored."),
    ({"date": "2026-01-23"}, 200, "Its prices are not here. Stored are Thu 22 Jan 2026 to Thu 22 Jan 2026."),
    ({"date": "2026-01-23", "strike": "23500"}, 200, "Its prices are not here."),
    ({"time": "16:00"}, 200, "These options traded from 09:15 to 15:30 that day."),
])
def test_a_question_without_an_answer(store, query, status, says):
    code, body, text = page(store, **query)
    assert code == status and says in text and 'id="pick"' in body and "<b>" not in body


def test_without_prices_and_without_a_sign_in(tmp_path, w):  # noqa: F811
    for nothing in (None, Store(tmp_path / "empty")):
        assert "No prices here yet" in page(nothing)[2]
    phone = w.browser(A)
    assert phone.get("/straddle").status_code == 303
    w.enrol(phone)
    assert "No prices here yet" in phone.get("/straddle").text and 'href="/straddle"' in phone.get("/").text


@pytest.mark.parametrize("low, high, want", [
    (0, 380, [0, 100, 200, 300]), (0, 92, [0, 25, 50, 75]), (23_466.3, 23_540, [23_475, 23_500, 23_525]),
    (0, 7.3, [0, 2, 4, 6]), (0, 0.3, [0, 0.1, 0.2, 0.3]), (25_000, 25_900, [25_000, 25_250, 25_500, 25_750])])
def test_the_scale_has_round_numbers(low, high, want):
    found = straddle_page.ticks(low, high)
    assert found == want or (3 <= len(found) <= 5 and low <= found[0] and found[-1] <= high and set(want) & set(found))



def test_strikes_offered_beside_one_that_does_not_exist(store):
    body = page(store, strike="23510")[1]
    assert 'aria-label="Strike 23,500"' in body and 'aria-label="Strike 23,550"' in body


def test_back_to_the_money_follows_it_again(store):
    body, text = page(store, strike="23600", expiry="2026-02-03")[1:]
    assert "at the money: 23,500" in text
    assert re.search(r'time=09%3A20&amp;expiry=2026-02-03#result">at the money', body)
    assert 'strike=23600&amp;expiry=2026-01-27#result"' in body  # the strike he chose stays at another expiry


def test_the_form_keeps_the_strike_and_expiry_he_chose(store):
    assert 'data-strike="23550" data-expiry="2026-02-03"' in page(store, strike="23550", expiry="2026-02-03")[1]
    assert "data-strike" not in page(store)[1]
