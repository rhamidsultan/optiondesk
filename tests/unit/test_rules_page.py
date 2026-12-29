"""F-19 (#185): the market rules of a day. Expected values are worked out from the tables by hand (test-designer)."""
import html
import re
import shutil
from datetime import UTC, date, datetime

import pytest

from optiondesk import calendar as trading_calendar
from optiondesk import rules
from optiondesk.calendar import Calendar
from optiondesk.reference import DATA, TableError
from optiondesk.rules import Rules
from optiondesk.web import rules_page
from tests.unit.test_sign_in import A, World, url, w  # noqa: F401  (fixtures)

pytestmark = [pytest.mark.req(r) for r in ("MKT-01", "MKT-03", "MKT-04", "MKT-05", "MKT-11")]
tc = pytest.mark.tc
D = date.fromisoformat
TODAY = D("2026-12-29")


class Page:
    def __init__(self, day: str | None = None, today: date = TODAY) -> None:
        self.code, self.html = rules_page.body(day, today)
        self.text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", self.html)).split())

    def rows(self) -> dict[str, str]:
        found = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", self.html.split("<details>")[0])
        return {k: " ".join(html.unescape(re.sub(r"<[^>]+>", " ", v)).split()) for k, v in found}

    def expiries(self) -> list[str]:
        """'25 Jan monthly 65' and, when moved, ' from 26 Jan'."""
        out = []
        row = r'<tr><th scope="row">(.*?)</th><td>(\w+)</td><td>(.*?)</td></tr>'
        for head, kind, lot in re.findall(row, self.html):
            day = re.match(r"\w{3} (\d+ \w{3})", head)
            moved = re.search(r"moved from \w{3} (\d+ \w{3})", head)
            out.append(f"{day[1]} {kind.lower()} {re.sub('<[^>]+>', '', lot)}" + (f" from {moved[1]}" if moved else ""))
        return out

    def sources(self) -> dict[str, str]:
        return {k: html.unescape(v) for k, v in
                re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", self.html.split("<details>")[1])}

    def steps(self) -> list[str]:
        """Where 'previous' and 'next' lead."""
        return [d for label, d in re.findall(r'aria-label="(Previous|Next) trading day, \w{3} (\d+ \w{3} \d{4})"',
                                             self.html)]


@tc("TC-F-19-1")
def test_today_in_full():
    p = Page()
    assert p.code == 200 and "NIFTY, Tue 29 Dec 2026" in p.text and "NSE trades this day." in p.text
    assert p.expiries() == ["29 Dec monthly 65", "5 Jan weekly 65", "12 Jan weekly 65", "19 Jan weekly 65",
                            "25 Jan monthly 65 from 26 Jan", "2 Feb weekly 65"]
    assert "expires this day" in p.html.split("Next expiries")[1].split("</tr>")[1]
    assert "moved from Tue 26 Jan, Republic Day" in p.text
    assert p.rows() == {
        "NIFTY options": "09:15–15:45 Contracts expiring this day stop at 15:30.", "NIFTY index": "09:15–15:30",
        "Closing auction": "15:30–15:40 The index stands still from 15:30.",
        "Zerodha closes intraday at": "15:26",
        "Strike step": "50 points Weekly and monthly, near the price", "Price step": "₹0.05",
        "Most in one order": "1,800 units 27 lots of 65, which is 1,755 units",
        # each part rounds to a paisa per order, as F-05 says: 20 + 9.75 + 2.31 + 0.01 + 4.02
        "Sell": "₹36.09", "Buy": "₹26.54", "Sell and buy back": "₹62.63",
        "A straddle, sold and bought back": "₹125.26",
        "Brokerage": "₹20 an order", "Held to expiry": "₹20 brokerage", "STT when you sell": "0.15% of the premium",
        "STT when exercised": "0.15% of its value at expiry The holder pays it, not the seller.",
        "NSE charge": "0.03553% of the premium With its investor fund.",
        "SEBI fee": "₹10 a crore", "Stamp duty when you buy": "0.003% of the premium",
        "GST": "18% of brokerage, NSE and SEBI charges"}


@tc("TC-F-19-3")
def test_both_sides_of_a_lot_change():
    a, b = Page("2025-12-30"), Page("2025-12-31")
    assert a.expiries() == ["30 Dec monthly 75", "6 Jan weekly 65", "13 Jan weekly 65", "20 Jan weekly 65",
                            "27 Jan monthly 65", "3 Feb weekly 65"]
    assert a.rows()["Most in one order"] == "1,800 units 24 lots of 75, which is 1,800 units"
    assert [a.rows()[k] for k in ("Sell", "Buy", "Sell and buy back")] == ["₹34.26", "₹26.99", "₹61.25"]
    assert [b.rows()[k] for k in ("Sell", "Buy", "Sell and buy back")] == ["₹32.84", "₹26.54", "₹59.38"]
    assert {e.split()[-1] for e in Page("2024-04-25").expiries()} == {"50"}
    assert Page("2024-04-26").expiries()[0] == "2 May weekly 25"
    assert Page("2024-12-26").expiries() == ["26 Dec monthly 25", "2 Jan weekly 75", "9 Jan weekly 75",
                                             "16 Jan weekly 75", "23 Jan weekly 75", "30 Jan monthly 25"]


@tc("TC-F-19-4")
@pytest.mark.parametrize("day, most", [("2026-10-01", "1,800 units 27 lots"), ("2026-10-05", "3,510 units 54 lots"),
                                       ("2026-10-30", "3,510 units 54 lots"), ("2026-11-02", "1,800 units 27 lots")])
def test_the_order_limit(day, most):
    assert Page(day).rows()["Most in one order"].startswith(most)


@tc("TC-F-19-5")
def test_hours_around_3_august_and_an_unknown_square_off():
    before, after = Page("2026-07-31").rows(), Page("2026-08-03").rows()
    assert (before["NIFTY options"], before["NIFTY index"]) == ("09:15–15:30", "09:15–15:30")
    assert "Closing auction" not in before
    assert (after["NIFTY options"], after["NIFTY index"]) == ("09:15–15:40", "09:15–15:15")
    square = "Zerodha closes intraday at"
    assert [Page(d).rows()[square] for d in ("2026-07-31", "2026-08-03", "2026-10-22")] == [
        "Not known", "15:26", "15:26"]


def test_hours_around_7_december_and_on_an_expiry_day():
    def hours(day):
        r = Page(day).rows()
        return r["NIFTY options"], r["NIFTY index"], r["Closing auction"].split()[0]

    assert hours("2026-12-04") == ("09:15–15:40", "09:15–15:15", "15:15–15:35")
    assert hours("2026-12-07") == ("09:15–15:45", "09:15–15:30", "15:30–15:40")
    assert hours("2026-12-01")[0] == "09:15–15:40 Contracts expiring this day stop at 15:40."
    assert hours("2027-01-25")[0] == "09:15–15:45 Contracts expiring this day stop at 15:30."
    assert hours("2027-01-27")[0] == "09:15–15:45"


@tc("TC-F-19-6")
def test_moved_expiries():
    assert Page("2026-10-19").expiries() == [
        "19 Oct weekly 65 from 20 Oct", "27 Oct monthly 65", "3 Nov weekly 65", "9 Nov weekly 65 from 10 Nov",
        "17 Nov weekly 65", "23 Nov monthly 65 from 24 Nov"]
    assert Page("2025-08-28").expiries()[:2] == ["28 Aug monthly 75", "2 Sep weekly 75"]
    assert Page("2027-01-26").expiries()[0] == "2 Feb weekly 65"


@tc("TC-F-19-7")
@pytest.mark.parametrize("day, why, then", [
    ("2026-12-25", "Christmas", "Mon 28 Dec 2026"), ("2026-12-27", "weekend", "Mon 28 Dec 2026"),
    ("2027-01-26", "Republic Day", "Wed 27 Jan 2027"), ("2024-01-21", "weekend", "Tue 23 Jan 2024"),
    ("2026-11-07", "weekend", "Sun 8 Nov 2026"), ("2027-10-29", "Diwali Laxmi Pujan", "Mon 1 Nov 2027")])
def test_a_closed_day_says_why(day, why, then):
    p = Page(day)
    assert re.search(rf"NSE is closed: {why}.*?\. Next trading day: {then}", p.text)
    assert "Hours" not in p.text.split("Sources")[0] and "NSE trades" not in p.text
    assert len(p.expiries()) == 6


@tc("TC-F-19-8")
def test_special_sessions():
    diwali = Page("2025-10-21")
    assert "Muhurat session only. Holiday: Diwali Laxmi Pujan." in diwali.text
    assert diwali.rows()["NIFTY options"] == diwali.rows()["NIFTY index"] == "13:45–14:45"
    assert diwali.expiries()[0] == "28 Oct monthly 75"
    sunday = Page("2026-11-08").rows()
    assert (sunday["NIFTY options"], sunday["NIFTY index"]) == ("14:20–15:40", "Not known")
    assert sunday["Zerodha closes intraday at"] == "Not known" and "Closing auction" not in sunday
    split = Page("2024-03-02")
    assert split.rows()["NIFTY options"] == "09:15–10:00 and 11:30–12:30" and "Special session." in split.text
    assert "Budget day, usual hours." in Page("2026-02-01").text


@tc("TC-F-19-9")
@pytest.mark.parametrize("day, steps", [
    ("2026-12-29", ["28 Dec 2026", "30 Dec 2026"]), ("2026-12-24", ["23 Dec 2026", "28 Dec 2026"]),
    ("2026-12-25", ["24 Dec 2026", "28 Dec 2026"]), ("2026-11-06", ["5 Nov 2026", "8 Nov 2026"]),
    ("2026-11-09", ["8 Nov 2026", "11 Nov 2026"]), ("2023-01-02", ["3 Jan 2023"]), ("2027-12-31", ["30 Dec 2027"])])
def test_previous_and_next(day, steps):
    assert Page(day).steps() == steps


@tc("TC-F-19-10")
def test_the_ends_of_the_tables():
    for day in ("2022-12-31", "2028-01-01", "0001-01-01", "9999-12-31"):
        p = Page(day)
        assert p.code == 200 and "The rules here cover Sun 1 Jan 2023 to Fri 31 Dec 2027." in p.text
        assert not p.steps() and "₹" not in p.text and "weekend" not in p.text and "<table" not in p.html
    first = Page("2023-01-01")
    assert first.rows()["Most in one order"] == "Not known" and first.expiries()[0] == "5 Jan weekly 50"
    tuesday = Page("2027-12-28")
    assert tuesday.expiries() == ["28 Dec monthly 65"] and "2028" not in tuesday.text
    assert "Later expiries are not known: the holiday lists here end on Fri 31 Dec 2027." in tuesday.text
    last = Page("2027-12-31")
    assert last.expiries() == [] and "Next expiries Not known : the holiday lists here end" in last.text
    assert last.rows()["Most in one order"] == "1,800 units"
    assert {last.rows()[k] for k in ("Sell", "Buy", "Sell and buy back")} == {"Not known"}


@tc("TC-F-19-11")
def test_one_missing_row_leaves_a_gap_and_no_guess(tmp_path, monkeypatch):
    def without(file: str, start: str) -> Page:
        folder = tmp_path / start.replace(",", "_")
        shutil.copytree(DATA / "rules", folder)
        lines = (folder / file).read_text().splitlines(keepends=True)
        kept = [ln for ln in lines if not ln.startswith(start)]
        assert len(kept) == len(lines) - 1
        (folder / file).write_text("".join(kept))
        table = Rules(folder)
        monkeypatch.setattr(rules, "current", lambda: table)
        monkeypatch.setattr(trading_calendar, "current", lambda: Calendar(DATA / "calendar", lambda: table))
        return Page()

    full = Page().rows()

    def changed(p: Page) -> dict[str, str]:
        return {k: v for k, v in p.rows().items() if v != full[k]}

    p = without("charges.csv", "stt_sell_pct,NFO,0.15")
    assert changed(p) == dict.fromkeys(
        ("STT when you sell", "Sell", "Sell and buy back", "A straddle, sold and bought back"), "Not known")
    assert changed(without("contracts.csv", "freeze_qty,NIFTY,1800,int,trade_date,2026-11-02")) == {
        "Most in one order": "Not known"}
    assert changed(without("contracts.csv", "atm_strike_step")) == {
        "Strike step": "Not known"}
    # no lot for the expiries from 31 Dec on; the monthly of the 29th still has one
    assert without("contracts.csv", "lot_size,NIFTY,65,int,expiry,2026-03-30").expiries()[1] == "5 Jan weekly Not known"


@tc("TC-F-19-12")
def test_every_shown_value_has_its_source():
    s = Page().sources()
    assert "NSE/FAOP/77356" in s["Hours, NIFTY options"] and "NSE/CMTR/77355" in s["Hours, NIFTY index"]
    assert "NSE/FAOP/70616" in s["Lot of 65"] and "NSE/FAOP/77189" in s["Most in one order"]
    assert "NSE/FAOP/68747" in s["Expiry day, weekly"] and "NSE/FA/73061" in s["NSE charge"]
    assert "NSE/FAOP/71777" in s["Holidays"] and "NSE/FAOP/78112" in Page("2027-01-04").sources()["Holidays"]
    assert {k for k, v in s.items() if "start date assumed" in v} == {
        "Brokerage", "Held to expiry", "SEBI fee", "Stamp duty when you buy", "GST", "Strike step", "Price step",
        "Opening, NIFTY options", "Opening, NIFTY index"}
    first = Page("2023-01-05").sources()
    assert {k for k, v in first.items() if "start date assumed" not in v} == {
        "Holidays", "Most in one order", "Holiday on Thu 26 Jan 2023"}
    assert len(s) == 24 and all(s.values())


@tc("TC-F-19-13")
def test_age_of_the_rules_and_a_day_to_come():
    dates = rules_page.checked()
    assert len(set(dates.values())) == 1, "give this test one date of its own when the groups differ"
    checked = min(dates.values())
    for days, warns in ((0, False), (14, False), (15, True), (16, True)):
        p = Page(today=date.fromordinal(checked.toordinal() + days))
        on = rules_page.day_text(checked)
        assert (f"may be out of date: last checked {days} days ago, on {on}. Ask Claude" in p.text) is warns
        assert (f"last checked on {on}" in p.text) is not warns
    for day, note in (("2026-12-28", False), ("2026-12-29", False), ("2026-12-30", True), ("2027-03-15", True)):
        assert ("NSE can still change" in Page(day).text) is note


@tc("TC-F-19-15")
@pytest.mark.parametrize("typed", ["abc", "2027-02-29", "2026-13-01", "29/12/2026", "", "<script>alert(1)</script>",
                                   "2026-12-29 ", "٢٠٢٦-١٢-٢٩"])
def test_what_is_not_a_date_is_asked_again(typed):
    p = Page(typed)
    assert p.code == 400 and "That is not a day. Choose one above." in p.text
    assert "₹" not in p.text and "<table" not in p.html and "alert(" not in p.html
    assert not typed.strip() or typed == "2026-12-29 " or typed not in p.html


def test_numbers_the_indian_way():
    assert [rules_page.number(n) for n in (0, 65, 999, 1800, 123456, 12345678)] == [
        "0", "65", "999", "1,800", "1,23,456", "1,23,45,678"]
    assert rules_page.rupees(12345605) == "₹1,23,456.05"


def test_each_group_of_rules_has_its_own_date(tmp_path, monkeypatch):
    dates = dict.fromkeys(rules_page.GROUPS, TODAY) | {"hours": D("2026-12-14")}
    monkeypatch.setattr(rules_page, "checked", lambda: dates)
    p = Page()
    assert "Last checked: " in p.text and "hours Mon 14 Dec 2026" in p.text and "charges Tue 29 Dec 2026" in p.text
    assert "May be out of date: hours, checked 15 days ago. Ask Claude for a rules check" in p.text


@pytest.mark.parametrize("rows", ["", "NIFTY,hours,2026-12-29,s\n", "SENSEX"])
def test_a_group_without_a_date_stops_the_page(tmp_path, rows):
    if rows == "SENSEX":
        rows = "".join(f"SENSEX,{g},2026-12-29,s\n" for g in rules_page.GROUPS)
    (tmp_path / "c.csv").write_text("index,rules,checked_on,source\n" + rows)
    with pytest.raises(TableError, match="NIFTY needs one row each"):
        rules_page.checked(tmp_path / "c.csv")


# ---- through the app
@tc("TC-F-19-14")
def test_only_a_signed_in_device_sees_it(w):  # noqa: F811
    phone = w.browser()
    for path in ("/rules", "/rules?date=2026-12-29", "/rules?date=abc"):
        r = phone.get(path)
        assert (r.status_code, r.headers["location"], r.text) == (303, "/signin", "")
    w.enrol(phone)
    r = phone.get("/rules")
    assert r.status_code == 200 and "STAGING: not live, no real orders" in r.text
    assert 'data-page="rules" data-expires="' in r.text and "no-store" in r.headers["cache-control"]
    assert '<a href="/rules">Market rules</a>' in phone.get("/").text
    assert phone.get("/rules?date=abc").status_code == 400
    w.clock.go(hours=13)
    assert phone.get("/rules").status_code == 303


@tc("TC-F-19-2")
def test_today_is_the_day_in_india(w):  # noqa: F811
    w.clock.t = datetime(2026, 12, 29, 18, 0, tzinfo=UTC)
    phone = w.browser(A)
    w.enrol(phone)
    w.clock.t = datetime(2026, 12, 29, 18, 29, 59, tzinfo=UTC)
    assert "NIFTY, Tue 29 Dec 2026" in phone.get("/rules").text
    w.clock.t = datetime(2026, 12, 29, 18, 30, tzinfo=UTC)
    page = phone.get("/rules").text
    assert "NIFTY, Wed 30 Dec 2026" in page and "NSE can still change" not in page
