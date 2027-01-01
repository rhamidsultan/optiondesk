"""The start page, the tabs and the pieces the pages share (PBI #213). Prices are made up."""
import re
from decimal import Decimal as D
from pathlib import Path

import pytest

from optiondesk.backtest.engine import TRADED
from optiondesk.backtest.runs import Runs
from optiondesk.paper.sessions import Sessions
from optiondesk.prices.store import Store
from optiondesk.web import home_page, pages, parts, runs_page
from optiondesk.web.straddle_page import signed
from tests.unit.test_backtest_engine import DAY
from tests.unit.test_backtest_runs import done, runs, text_of  # noqa: F401  (fixtures)
from tests.unit.test_paper import at, sessions, start, store  # noqa: F401  (fixtures)
from tests.unit.test_paper_page import Here
from tests.unit.test_sign_in import A, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("PAP-06", "BT-14")
tc = pytest.mark.tc
CSS = (Path(__file__).parents[2] / "src/optiondesk/web/static/app.css").read_text()


def start_page(here: Here) -> tuple[str, str]:
    body = home_page.body(here.store, here.store, here.runs, here.sessions, here.feed.now)
    return body, text_of(body)


@tc("TC-I213-01-1")
def test_every_page_has_the_tabs_and_says_where_it_is(w):  # noqa: F811
    phone = w.browser(A)
    Sessions(w.url).create_schema()
    Runs(w.url).create_schema()
    assert 'class="tabs"' not in phone.get("/signin").text
    w.enrol(phone)
    for path, tab in {"/": "/", "/paper": "/paper", "/straddle": "/straddle", "/runs": "/runs", "/backtest": "/runs",
                      "/data": "/more", "/rules": "/more", "/more": "/more",
                      "/results": "/paper"}.items():
        page = phone.get(path).text
        tabs = re.search(r'<nav class="tabs".*?</nav>', page, re.S)[0]
        assert re.findall(r'href="(.*?)"', tabs) == ["/", "/paper", "/straddle", "/runs", "/more"]
        assert re.findall(r'href="([^"]*)" aria-current="page"', tabs) == [tab], path
        assert page.count("<h1") == 1 and "data-env-bar" in page and "style=" not in page
    font = w.browser().get("/static/plex.woff2")  # before the sign-in too, and kept by the browser
    assert "max-age" in font.headers["cache-control"] and phone.get("/").headers["cache-control"] == "no-store"
    assert font.status_code == 200 and "font-src 'self'" in phone.get("/").headers["content-security-policy"]
    assert "Signed in on" in phone.get("/more").text and 'id="sign-out"' in phone.get("/more").text


@tc("TC-I213-01-2")
def test_the_start_page_without_anything_and_before_the_tables_are_made(w):  # noqa: F811
    phone = w.browser(A)
    w.enrol(phone)
    answer = phone.get("/")
    assert answer.status_code == 200 and "still starting" in answer.text
    Sessions(w.url).create_schema()
    Runs(w.url).create_schema()
    page = phone.get("/").text
    assert "Nothing runs on paper" in page and "None yet. Ask for one" in page and "NIFTY 50" not in page


@tc("TC-I213-01-2", "TC-I213-01-3")
def test_the_start_page_through_a_day(sessions, store, url):  # noqa: F811
    here = Here(sessions, store, url)
    number = start(sessions, at("09:05"), "Morning <b>")
    here.go(at("09:10"))
    body, text = start_page(here)
    assert "sells at 09:20" in text and "PAPER Thu 22 Jan 2026" not in text and "<b>" not in body
    here.go(at("09:30"))
    body, text = start_page(here)
    net = sessions.day(number, DAY).day.net
    assert f"PAPER Thu 22 Jan 2026: {text_of(signed(net))} 1 paper session together" in text
    assert 'id="now" data-seen="fine 2026-01-22 09:30' in body and "Paper: 09:20 sold the" in body  # it refreshes
    assert body.count('class="rail"') == 2 and 'aria-label="Call at 100.00, sold at 99.75, stop at 129.70"' in body
    assert f'href="/paper?id={number}"' in body and "Prices until 09:30 IST" in text
    assert "NIFTY 50 23,499.00" in text and "Thu 22 Jan 2026, until 09:30 IST" in text  # not what comes later that day
    run = done(here.runs, store)
    text = start_page(here)[1]
    assert f"1 day traded, {100 if run.net > 0 else 0}% won" in text and text_of(signed(run.net)) in text


@tc("TC-I213-01-2")
def test_the_market_line_moves_only_against_the_trading_day_before(tmp_path):
    from tests.price_files import fill
    from tests.unit.test_backtest_days import D as day
    here = Store(tmp_path)
    fill(here, day("2026-01-21"), price="24000")
    fill(here, day("2026-01-22"), price="24240")
    for today in (None, day("2026-01-22"), day("2026-01-23"), day("2026-01-24"), day("2026-01-26")):
        shown = home_page._market(here, today)  # also before the open, at a weekend, on a holiday, without a live feed
        assert "+1.00%" in shown and "Thu 22 Jan 2026, at the close" in shown, today
    fill(here, day("2026-01-23"), expiry=day("2026-01-27"), strikes=range(24_000, 24_050, 50), price="100")
    assert "Thu 22 Jan 2026" in home_page._market(here, None)  # a day with options but no index
    fill(here, day("2026-01-28"), price="24000")  # the 27th is not here
    text = text_of(home_page._market(here, None))
    assert "24,000.00" in text and "%" not in text


@tc("TC-I213-01-2", "TC-I213-01-3")
def test_a_fault_is_not_counted_and_a_stopped_day_still_is(sessions, store, url):  # noqa: F811
    here = Here(sessions, store, url)
    one, two = start(sessions, at("09:05")), start(sessions, at("09:06"))
    here.go(at("09:30"))
    net = text_of(signed(sessions.day(one, DAY).day.net))
    sessions.fault(two, "a bug")
    body, text = start_page(here)
    assert f"PAPER Thu 22 Jan 2026: {net} 1 paper session together, after charges; 1 left out" in text
    assert body.count('class="rail"') == 2 and here.page()[1].count('class="rail"') == 2  # not those of the fault
    sessions.fault(two, "")
    for number in (one, two):
        sessions.stop(number, at=at("09:31"))
    body, text = start_page(here)  # until the next minute it still holds them
    assert text.count("stopping: closes the 23,500 call and put at the next minute's price") == 2
    assert body.count('class="rail"') == 4 and "Nothing runs on" not in text and "Prices until 09:30 IST" in text
    here.go(at("09:40"))
    text = start_page(here)[1]
    assert "2 paper sessions together" in text and "PAPER Thu 22 Jan 2026: −₹" in text and "Nothing runs on" in text


@tc("TC-I213-01-2", "TC-I213-01-5")
def test_a_result_not_to_be_trusted_or_not_finished_says_so(runs, sessions, store, monkeypatch):  # noqa: F811
    from optiondesk.backtest import runs as stored

    def shown() -> str:
        return text_of(home_page.body(store, store, runs, sessions, at_noon))

    def at_noon():
        return at("12:00")

    run = done(runs, store)
    monkeypatch.setattr(home_page, "outdated", lambda *_: False)
    assert "do not trust" not in shown() and "changed since" not in shown()
    monkeypatch.setattr(home_page, "outdated", lambda *_: True)
    monkeypatch.setattr(stored.Run, "second", property(lambda _: (1, [DAY])))
    assert "do not trust" in shown() and "the prices or the app changed since" in shown()
    days = runs.days(run.id)
    from optiondesk.backtest.results import figures
    f = figures(days)
    assert f"<dt>Result</dt><dd>{signed(f.net)}" in runs_page._numbers(f, False)  # of a stopped or failed one
    assert "<dt>Result</dt>" not in runs_page._numbers(f, True)


@tc("TC-I213-01-3")
def test_what_is_said_about_the_room_to_the_stop(sessions, store, url):  # noqa: F811
    from dataclasses import replace

    from optiondesk.web import paper_page
    here = Here(sessions, store, url)
    number = start(sessions, at("09:05"))
    here.go(at("09:30"))
    kept = sessions.day(number, DAY)
    for last, says in (("131.70", "2.00 above its stop at ₹129.70"), ("129.70", "at its stop, ₹129.70"),
                       ("100", "29.70 below its stop at ₹129.70")):
        legs = (replace(kept.legs[0], last=D(last)),)
        assert says in text_of(paper_page.rails(replace(kept, legs=legs)))


@tc("TC-I213-01-3")
@pytest.mark.parametrize("sold, last, stop, now, kind", [
    ("100", "50", "130", 38.5, "up"), ("100", "115", "130", 88.5, "down"), ("100", "100", "100", 97.5, "up"),
    ("100", "200", "130", 97.5, "down"), ("100", "0.05", "130", 2.5, "up"), ("0.05", "0.05", "0.05", 97.5, "up")])
def test_where_an_option_stands_between_nothing_and_its_stop(sold, last, stop, now, kind):
    out = parts.rail("Call", D(sold), D(last), D(stop))
    assert f'class="at {kind}" cx="{now}%"' in out and f"at {D(last):.2f}, sold at {D(sold):.2f}" in out
    assert all(0 <= float(v) <= 100 for v in re.findall(r'="(-?[\d.]+)%"', out)) and "style" not in out


@tc("TC-I213-01-4")
def test_gains_and_losses_have_a_sign_and_a_colour():
    assert signed(100) == '<span class="whole up">+\u2060₹1.00</span>'
    assert signed(-100) == '<span class="whole down">−\u2060₹1.00</span>'
    assert signed(0) == '<span class="whole">₹0.00</span>'


def shade(text: str) -> float:
    value = text.lstrip("#")
    value = "".join(c * 2 for c in value) if len(value) == 3 else value
    parts_ = [int(value[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in parts_)
    return .2126 * r + .7152 * g + .0722 * b


@tc("TC-I213-01-7")
@pytest.mark.parametrize("dark", [False, True])
def test_every_text_can_be_read(dark):
    blocks = re.findall(r":root \{(.*?)\}", CSS, re.S)
    sets = [dict(re.findall(r"--([a-z-]+): (#[0-9a-f]+)", block)) for block in blocks]
    colour = sets[0] | (sets[1] if dark else {}) | {"white": "#fff"}
    pairs = [(t, g) for t in ("ink", "soft", "link") for g in ("bg", "card", "well")] + [
        ("ink", "tint"), ("up", "card"), ("up", "bg"), ("bad", "card"), ("bad", "bg"), ("up", "up-tint"),
        ("bad", "bad-tint"),
        ("ink", "bad-tint"), ("ink", "up-tint"), ("call", "call-tint"), ("put", "put-tint"), ("white", "accent"),
        ("link", "tint")]
    for text, ground in pairs:
        a, b = sorted((shade(colour[text]), shade(colour[ground])), reverse=True)
        assert (a + .05) / (b + .05) >= 4.5, (text, ground, round((a + .05) / (b + .05), 2))


@tc("TC-I213-01-5")
def test_the_months_and_the_figures_of_a_backtest(runs, store):  # noqa: F811
    run = done(runs, store)
    body = runs_page.body(store, runs, str(run.id))[1]
    months = re.search(r'<ul class="months">(.*?)</ul>', body)[1]
    assert months.count("<li") == 1 and "Jan" in months and 'class="tiles"' in body
    assert [d.state for d in runs.days(run.id)].count(TRADED) == 1 and "By month" in body  # with the exact amounts
    assert [runs_page._thousands(v) for v in (0, 5_00, -999_00, 1_560_000, -12_34_567_00)] == [
        "0", "+\u20605", "−\u2060999", "+\u206015.6k", "−\u206012.3L"]


@tc("TC-I213-01-6")
def test_a_span_is_one_tap_and_every_setting_has_its_place():
    from datetime import date

    from optiondesk.spec import FIELDS, Spec
    from optiondesk.web import spec_view
    assert runs_page._starts(date(2026, 3, 31), date(2024, 10, 15)) == [
        ("1 month", date(2026, 3, 1)), ("3 months", date(2026, 1, 1)), ("6 months", date(2025, 10, 1)),
        ("1 year", date(2025, 4, 1)), ("All", date(2024, 10, 15))]
    assert runs_page._starts(date(2026, 1, 10), date(2026, 1, 5)) == [("All", date(2026, 1, 5))]
    assert runs_page._starts(date(2026, 12, 30), date(2024, 1, 1))[0][1] == date(2026, 12, 1)
    form = spec_view.form(Spec())
    assert set(re.findall(r'data-setting="(.*?)"', form)) == set(FIELDS) - set(spec_view.FIXED)
    assert "data-setting" in form and "day_stop" not in spec_view.form(Spec(), without=("day_stop",))


@tc("TC-I213-01-7")
def test_what_a_tab_is_called_is_not_lost_with_its_picture():
    assert set(pages.PARENT.values()) <= {t[0] for t in pages.TABS} <= set(pages.ICONS)
