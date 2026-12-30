"""F-19 (#185), independent checks: every day of 2023-2027 against the engine, tables with holes, odd requests."""
import csv
import re
import shutil
from datetime import datetime, timedelta
from html.parser import HTMLParser

import pytest

from optiondesk import calendar as trading_calendar
from optiondesk import rules
from optiondesk.calendar import Calendar
from optiondesk.contracts import atm_strike_step, freeze_qty, lot_size
from optiondesk.expiries import expiries
from optiondesk.reference import DATA, TableError
from optiondesk.rules import RuleMissing, Rules
from tests.unit.test_charges_more import oracle
from tests.unit.test_rules_page import TODAY, D, Page
from tests.unit.test_sign_in import ORIGIN, World, url, w  # noqa: F401  (fixtures)

pytestmark = [pytest.mark.req(r) for r in ("MKT-01", "MKT-03", "MKT-04", "MKT-05", "MKT-11")]
tc = pytest.mark.tc
FIRST, LAST = D("2023-01-01"), D("2027-12-31")
EVERY_DAY = [FIRST + timedelta(days=n) for n in range((LAST - FIRST).days + 1)]
NOT_KNOWN = "Not known"


def ask(what):
    try:
        return what()
    except RuleMissing:
        return None


def money(paise):
    return f"₹{paise // 100}.{paise % 100:02d}"  # below 1,000 rupees


class Tidy(HTMLParser):
    """Every tag is closed in order, no id is there twice."""

    def __init__(self, text):
        super().__init__()
        self.open, self.ids = [], []
        self.feed(text)
        assert not self.open and len(self.ids) == len(set(self.ids))

    def handle_starttag(self, tag, attrs):
        self.ids += [v for k, v in attrs if k == "id"]
        if tag not in ("br", "input"):
            self.open.append(tag)

    def handle_endtag(self, tag):
        assert self.open.pop() == tag


# ---- every day
@tc("TC-F-19-1")
@tc("TC-F-19-7")
@tc("TC-F-19-9")
def test_every_day_open_or_closed_and_its_hours():
    cal = trading_calendar.current()
    trading = [d for d in EVERY_DAY if cal.is_trading("NSE", d)]
    assert len(EVERY_DAY) == 1826
    for day in EVERY_DAY:
        p = Page(str(day))
        Tidy(p.html)
        assert p.code == 200 and f"NIFTY, {day:%a} {day.day} {day:%b %Y}" in p.text, day
        assert not re.search(r"\bNone\b|\bnan\b|RuleMissing|datetime|Decimal|\{|\}", p.text), day
        around = [max((d for d in trading if d < day), default=None),
                  min((d for d in trading if d > day), default=None)]
        assert p.steps() == [f"{d.day} {d:%b %Y}" for d in around if d], day
        links = re.findall(r'href="/rules\?date=([\d-]+)"', p.html)
        assert links == [str(d) for d in around if d], day
        rows = p.rows()
        if day not in trading:
            assert "NSE trades" not in p.text and not {"NIFTY options", "NIFTY index"} & set(rows), day
            after = around[1]
            why = cal.holiday("NSE", day)
            assert (f"NSE is closed: {why.name if why else 'weekend'}. "
                    f"Next trading day: {after:%a} {after.day} {after:%b %Y}.") in p.text, day
            continue
        assert "NSE trades this day." in p.text and "NSE is closed" not in p.text, day
        for segment, label in (("FO", "NIFTY options"), ("CM", "NIFTY index")):
            s = ask(lambda s=segment, d=day: cal.session("NSE", s, d))
            shown = " and ".join(f"{a:%H:%M}–{b:%H:%M}" for a, b in s.windows) if s else NOT_KNOWN
            if s and segment == "FO" and any(e.date == day for e in expiries("NIFTY", on=day, horizon_days=0)):
                shown += f" Contracts expiring this day stop at {s.close_expiring:%H:%M}."
            assert rows[label] == shown, day
        assert ("Closing auction" in rows) is (day >= D("2026-08-03") and day != D("2026-11-08")), day
        square = ask(lambda d=day: cal.square_off("zerodha", "FO", d))
        assert rows["Zerodha closes intraday at"] == (f"{square.value:%H:%M}" if square else NOT_KNOWN), day


@tc("TC-F-19-1")
@tc("TC-F-19-3")
@tc("TC-F-19-6")
def test_every_day_expiries_lots_limit_and_costs():
    for day in EVERY_DAY:
        p, end = Page(str(day)), min(day + timedelta(days=60), LAST)
        found = expiries("NIFTY", on=day, horizon_days=(end - day).days)[:6]
        assert len(found) == 6 or end == LAST and "Later expiries are not known" in p.text or not found, day
        lots = [lot_size("NIFTY", expiry=e.date, on=day) for e in found]
        assert p.expiries() == [
            f"{e.date.day} {e.date:%b} {e.kind} {lot}" + (f" from {e.due.day} {e.due:%b}" if e.due != e.date else "")
            for e, lot in zip(found, lots, strict=True)], day
        assert ("expires this day" in p.text) is bool(found and found[0].date == day), day
        rows, most = p.rows(), ask(lambda d=day: freeze_qty("NIFTY", on=d))
        assert rows["Strike step"].startswith(f"{atm_strike_step('NIFTY', on=day)} points"), day
        if most is None:
            assert rows["Most in one order"] == NOT_KNOWN, day
        elif lots:
            whole = most // lots[0]
            assert rows["Most in one order"] == (
                f"{most:,} units {whole} lots of {lots[0]}, which is {whole * lots[0]:,} units"), day
        if lots:  # the second calculation of F-05, with its own copy of the rates
            sell, buy = (sum(oracle(side, day, [(10_000, lots[0])]).values()) for side in ("sell", "buy"))
            assert f"Charges on one lot ({lots[0]}) at ₹100" in p.text, day
            assert (rows["Sell"], rows["Buy"], rows["Sell and buy back"]) == (
                money(sell), money(buy), money(sell + buy)), day
        else:
            assert {rows[k] for k in ("Sell", "Buy", "Sell and buy back")} == {NOT_KNOWN}, day


@tc("TC-F-19-1")
@pytest.mark.parametrize("day, sell, exercise, exchange", [  # last and first day of every rate
    ("2023-03-31", "0.05", "0.125", "0.053"), ("2023-04-01", "0.0625", "0.125", "0.0505"),
    ("2024-03-31", "0.0625", "0.125", "0.0505"), ("2024-04-01", "0.0625", "0.125", "0.05"),
    ("2024-09-30", "0.0625", "0.125", "0.05"), ("2024-10-01", "0.1", "0.125", "0.03553"),
    ("2026-02-28", "0.1", "0.125", "0.03553"), ("2026-03-01", "0.1", "0.125", "0.03553"),
    ("2026-03-31", "0.1", "0.125", "0.03553"), ("2026-04-01", "0.15", "0.15", "0.03553")])
def test_the_rates_on_both_sides_of_each_change(day, sell, exercise, exchange):
    rows = Page(day).rows()
    assert rows["STT when you sell"] == f"{sell}% of the premium"
    assert rows["STT when exercised"] == f"{exercise}% of its value at expiry The holder pays it, not the seller."
    assert rows["NSE charge"] == f"{exchange}% of the premium With its investor fund."


# ---- AC6
@tc("TC-F-19-12")
@pytest.mark.parametrize("day", ["2026-07-31", "2026-08-03", "2026-12-29"])
@pytest.mark.parametrize("segment", ["FO", "CM"])
def test_the_opening_time_has_its_source_and_its_assumed_start(day, segment):
    row = rules.current().row("session_open", f"NSE|{segment}", on=D(day))
    assert "start date assumed" in row.source and "09:15–" in Page(day).text
    assert row.source in " ".join(Page(day).sources().values())


@tc("TC-F-19-12")
@pytest.mark.parametrize("day, moved, circular", [
    ("2026-11-20", "24 Nov", "NSE/FAOP/71777"),  # the holiday is on the list of the same year
    ("2026-12-29", "26 Jan", "NSE/FAOP/78112")])  # and here on next year's
def test_the_holiday_that_moved_an_expiry_has_its_source(day, moved, circular):
    p = Page(day)
    assert f"moved from Tue {moved}" in p.text
    assert circular in " ".join(p.sources().values())


@tc("TC-F-19-12")
def test_every_lot_and_expiry_day_shown_has_its_source():
    table = rules.current()
    for day in EVERY_DAY[::3]:
        named = Page(str(day)).sources().values()
        for e in expiries("NIFTY", on=day, horizon_days=min(40, (LAST - day).days))[:6]:
            assert table.row("lot_size", "NIFTY", on=day, expiry=e.date).source in named, (day, e)
            assert table.row(f"expiry_day_{e.kind}", "NIFTY", on=e.due).source in named, (day, e)


# ---- AC5: tables with holes
def swap(monkeypatch, folder):
    table = Rules(folder / "rules")
    cal = Calendar(folder / "calendar", lambda: table)
    monkeypatch.setattr(rules, "current", lambda: table)
    monkeypatch.setattr(trading_calendar, "current", lambda: cal)


def rewrite(path, change):
    """`change` gets each row as a dict and gives it back, or None to leave it out."""
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        names, rows = reader.fieldnames, [change(r) for r in reader]
    with path.open("w", newline="") as f:
        out = csv.DictWriter(f, names)
        out.writeheader()
        out.writerows(r for r in rows if r)


def first_shown(r):
    """The first trading day on which the page needs this row; None when it never shows it."""
    start = max(r["valid_from"], r["traded_from"])
    if r["traded_to"] and r["traded_to"] < start:  # a lot for contracts that expire after its last trade date
        start = r["traded_to"] if D(start) - D(r["traded_to"]) < timedelta(days=40) else ""
    if not start or r["name"] == "session_pre_open" or r["key"] == "zerodha|CM":
        return None
    day = D(start)
    if r["name"] == "session_close_expiring":  # only shown on an expiry day
        return str(expiries("NIFTY", on=day, horizon_days=20)[0].date)
    while not trading_calendar.current().is_trading("NSE", day):
        day += timedelta(days=1)
    return str(day)


RULE_ROWS = [pytest.param(p.name, n, first_shown(r), id=f"{r['name']}-{r['value']}-{r['valid_from']}-{r['traded_to']}")
             for p in sorted((DATA / "rules").glob("*.csv")) for n, r in enumerate(csv.DictReader(p.open(newline="")))]


@tc("TC-F-19-11")
@pytest.mark.parametrize("file, n, first", RULE_ROWS)
def test_any_one_rule_row_missing_shows_not_known_and_never_another_value(tmp_path, monkeypatch, file, n, first):
    days = [first, str(max(FIRST, D(first) - timedelta(days=7)))] if first else []
    full = {d: Page(d) for d in [*days, str(TODAY)]}
    shutil.copytree(DATA, tmp_path, dirs_exist_ok=True)
    left = iter(range(1000))
    rewrite(tmp_path / "rules" / file, lambda r: None if next(left) == n else r)
    swap(monkeypatch, tmp_path)
    if first:
        assert Page(first).text.count(NOT_KNOWN) > full[first].text.count(NOT_KNOWN)
    for d, whole in full.items():
        p = Page(d)
        assert p.code == 200
        for label, before in whole.rows().items():
            now = p.rows().get(label, NOT_KNOWN)
            shorter = label == "Most in one order" and before.startswith(now + " ")  # the units, without the lots
            # the note on expiring contracts may lose its time; without the expiries it is shown on every day
            note = rf" Contracts expiring this day stop at (15:30|15:40|{NOT_KNOWN} )\."
            stop = label == "NIFTY options" and re.sub(note, "", now) == re.sub(note, "", before)
            assert now in (before, NOT_KNOWN) or shorter or stop, (d, label)
        for now in p.expiries():
            assert now in whole.expiries() or any(
                re.sub(r"ly \d+", f"ly {NOT_KNOWN}", e) == now for e in whole.expiries()), (d, now)


@tc("TC-F-19-10")
@tc("TC-F-19-11")
def test_before_next_years_holiday_list_is_out(tmp_path, monkeypatch):
    shutil.copytree(DATA, tmp_path, dirs_exist_ok=True)
    for file, column in (("holidays.csv", "date"), ("years.csv", "first_day"), ("special_sessions.csv", "date")):
        rewrite(tmp_path / "calendar" / file, lambda r, c=column: None if r[c].startswith("2027") else r)
    swap(monkeypatch, tmp_path)
    p = Page()
    assert p.expiries() == ["29 Dec monthly 65"] and "2027" not in p.text
    assert "Later expiries are not known: the holiday lists here end on Thu 31 Dec 2026." in p.text
    assert Page("2026-12-31").steps() == ["30 Dec 2026"] and Page("2026-12-31").expiries() == []
    late = Page(None, today=D("2027-01-04"))  # nobody added the list in time
    assert late.code == 200 and "The rules here cover Sun 1 Jan 2023 to Thu 31 Dec 2026." in late.text
    assert "₹" not in late.text and not late.expiries() and "NSE trades" not in late.text


@tc("TC-F-19-7")
@tc("TC-F-19-10")
def test_a_holiday_on_the_last_day_covered(tmp_path, monkeypatch):
    shutil.copytree(DATA, tmp_path, dirs_exist_ok=True)
    with (tmp_path / "calendar" / "holidays.csv").open("a") as f:
        f.write("NSE,2027-12-31,Year end,made up\n")
    swap(monkeypatch, tmp_path)
    p = Page("2027-12-31")
    assert "NSE is closed: Year end. The next trading day is not known yet." in p.text and p.steps() == ["30 Dec 2027"]


@tc("TC-F-19-12")
def test_names_and_sources_from_the_tables_cannot_become_markup(tmp_path, monkeypatch):
    bad = "<img src=x onerror=alert(1)>\"'&amp;"
    shutil.copytree(DATA, tmp_path, dirs_exist_ok=True)

    def spoil(r):
        return r | {c: r[c] + bad for c in ("source",) + (("name",) if "date" in r and "name" in r else ())}

    for path in [*(tmp_path / "rules").glob("*.csv"), *(tmp_path / "calendar").glob("*.csv")]:
        rewrite(path, spoil)
    swap(monkeypatch, tmp_path)
    for day, name in (("2026-12-25", "Christmas"), ("2026-12-29", "Republic Day"), ("2025-10-21", "Diwali")):
        p = Page(day)
        Tidy(p.html)
        assert name in p.text and "<img" not in p.html and "&amp;amp;" in p.html
        assert "&lt;img src=x onerror=alert(1)&gt;" in p.html.split("<details>")[0]
        assert all(v.endswith(bad) for v in p.sources().values())  # shown as written, escaped once


# ---- the new functions of the calendar
@tc("TC-F-19-9")
def test_next_and_previous_trading_day_mirror_each_other():
    cal = trading_calendar.current()
    trading = [d for d in EVERY_DAY if cal.is_trading("NSE", d)]
    for a, b in zip(trading, trading[1:], strict=False):
        assert (cal.next_trading_day("NSE", a), cal.previous_trading_day("NSE", b)) == (b, a)
    with pytest.raises(RuleMissing):
        cal.next_trading_day("NSE", trading[-1])
    with pytest.raises(TypeError):
        cal.next_trading_day("NSE", datetime(2026, 12, 29, 9, 15))
    with pytest.raises(RuleMissing):
        cal.next_trading_day("BSE", TODAY)


@tc("TC-F-19-10")
def test_a_year_missing_in_the_middle_is_an_error_not_a_cover(tmp_path):
    shutil.copytree(DATA, tmp_path, dirs_exist_ok=True)
    for file, column in (("holidays.csv", "date"), ("years.csv", "first_day"), ("special_sessions.csv", "date")):
        rewrite(tmp_path / "calendar" / file, lambda r, c=column: None if r[c].startswith("2025") else r)
    cal = Calendar(tmp_path / "calendar", rules.current)
    with pytest.raises(TableError, match="gap"):
        cal.covered("NSE")
    with pytest.raises(TableError, match="BSE"):
        cal.covered("BSE")


# ---- requests
@pytest.fixture
def phone(w):  # noqa: F811
    b = w.browser()
    w.enrol(b)
    return b


@tc("TC-F-19-15")
@pytest.mark.parametrize("query", [
    "date", "date=", "date=%00", "date=2026-12-28%00", "date=2026-12-28%0A", "date=%0D%0ASet-Cookie:x=1",
    "date=+2026-12-28", "date=-2026-12-28", "date=%FF%FE", "date=%ED%A0%80", "date=20261228", "date=2026-W53-1",
    "date=2026-12-28T00:00", "date=%EF%BC%92026-12-28", "date=0000-01-01", "date=2026-02-30", "date=10000-01-01",
    "date=2026-12-28;x=1", "date=%22%3E%3Csvg/onload=alert(1)%3E", "date=" + "2026-12-28" * 5000,
    "date=" + "9" * 60000, "date=2026-12-28&date=zzz"])
def test_odd_dates_are_asked_again(phone, query):
    r = phone.get("/rules?" + query)
    assert r.status_code == 400 and "That is not a day." in r.text and "₹" not in r.text and len(r.text) < 2000
    assert not re.search(r"svg/onload|zzz|Set-Cookie|9999|T00:00", r.text) and "set-cookie" not in r.headers


@tc("TC-F-19-15")
def test_a_repeated_or_misspelt_date_never_mixes_days(phone):
    r = phone.get("/rules?date=2026-12-28&date=2024-04-25")
    assert "NIFTY, Thu 25 Apr 2024" in r.text and 'value="2024-04-25"' in r.text and "Dec 2026</h2>" not in r.text
    for query in ("", "Date=2024-04-25", "date[]=2024-04-25", "&&=&"):  # no date: today's
        assert "NIFTY, Sun 27 Dec 2026" in phone.get("/rules?" + query).text


@tc("TC-F-19-14")
@pytest.mark.parametrize("method", ["HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE"])
def test_other_methods_show_no_rule(w, phone, method):  # noqa: F811
    r = phone.request(method, "/rules")
    # newer FastAPI versions answer HEAD, with the headers only
    assert r.status_code == 405 and "₹" not in r.text or method == "HEAD" and (r.status_code, r.text) == (200, "")
    for origin, code in ((ORIGIN, 303), (None, 303 if method == "HEAD" else 403)):
        r = w.browser(origin=origin).request(method, "/rules")
        assert r.status_code == code and "Market rules" not in r.text and "₹" not in r.text


@tc("TC-F-19-14")
def test_no_way_round_the_sign_in(w, phone):  # noqa: F811
    cookie = f"__Host-od_session={phone.cookies['__Host-od_session']}"
    for path in ("/rules/", "/RULES", "/%72ules", "/rules;a", "/rules/x", "/static/%2e%2e/rules", "/rules%00"):
        r = w.browser().get(path)
        assert (r.status_code, r.headers["location"], r.text) == (303, "/signin", ""), path
    forged = w.browser().get("/rules", headers={"cookie": cookie[:-1] + ("A" if cookie[-1] != "A" else "B")})
    assert forged.status_code == 303
    assert phone.post("/api/auth/sign-out", json={}).status_code == 200
    assert w.browser().get("/rules", headers={"cookie": cookie}).status_code == 303


@tc("TC-F-19-14")
def test_without_the_database_no_rule_is_shown(w, phone, monkeypatch):  # noqa: F811
    monkeypatch.setattr(w.store, "_url", "postgresql://od@127.0.0.1:1/none")
    r = phone.get("/rules")
    assert r.status_code == 503 and "₹" not in r.text and "NIFTY" not in r.text
