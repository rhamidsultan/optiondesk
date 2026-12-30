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


@tc("TC-213-1")
def test_every_page_has_the_tabs_and_says_where_it_is(w):  # noqa: F811
    phone = w.browser(A)
    Sessions(w.url).create_schema()
    Runs(w.url).create_schema()
    assert 'class="tabs"' not in phone.get("/signin").text
    w.enrol(phone)
    for path, tab in {"/": "/", "/paper": "/paper", "/straddle": "/straddle", "/runs": "/runs", "/backtest": "/runs",
                      "/data": "/more", "/rules": "/more", "/more": "/more"}.items():
        page = phone.get(path).text
        tabs = re.search(r'<nav class="tabs".*?</nav>', page, re.S)[0]
        assert re.findall(r'href="(.*?)"', tabs) == ["/", "/paper", "/straddle", "/runs", "/more"]
        assert re.findall(r'href="([^"]*)" aria-current="page"', tabs) == [tab], path
        assert page.count("<h1") == 1 and "data-env-bar" in page and "style=" not in page
    font = phone.get("/static/plex.woff2")
    assert font.status_code == 200 and "font-src 'self'" in phone.get("/").headers["content-security-policy"]
    assert "Signed in on" in phone.get("/more").text and 'id="sign-out"' in phone.get("/more").text


@tc("TC-213-2")
def test_the_start_page_without_anything_and_before_the_tables_are_made(w):  # noqa: F811
    phone = w.browser(A)
    w.enrol(phone)
    answer = phone.get("/")
    assert answer.status_code == 200 and "still starting" in answer.text
    Sessions(w.url).create_schema()
    Runs(w.url).create_schema()
    page = phone.get("/").text
    assert "Nothing runs on paper" in page and "None yet. Ask for one" in page and "NIFTY 50" not in page


@tc("TC-213-2", "TC-213-3")
def test_the_start_page_through_a_day(sessions, store, url):  # noqa: F811
    here = Here(sessions, store, url)
    number = start(sessions, at("09:05"), "Morning <b>")
    here.go(at("09:10"))
    body, text = start_page(here)
    assert "sells at 09:20" in text and "Paper result" not in text and "<b>" not in body
    here.go(at("09:30"))
    body, text = start_page(here)
    net = sessions.day(number, DAY).day.net
    assert f"Paper result, Thu 22 Jan: {text_of(signed(net))}" in text
    assert body.count('class="rail"') == 2 and 'aria-label="Call at 100.00, sold at 99.75, stop at 129.70"' in body
    assert f'href="/paper?id={number}"' in body and "Prices until 09:30 IST" in text
    run = done(here.runs, store)
    text = start_page(here)[1]
    assert f"1 days traded, {100 if run.net > 0 else 0}% won {text_of(signed(run.net))}" in text


@tc("TC-213-2")
def test_the_market_line_moves_only_against_the_trading_day_before(tmp_path):
    from tests.price_files import fill
    from tests.unit.test_backtest_days import D as day
    here = Store(tmp_path)
    fill(here, day("2026-01-21"), price="24000")
    fill(here, day("2026-01-22"), price="24240")
    assert "+1.00%" in home_page._market(here, None) and "Thu 22 Jan 2026" in home_page._market(here, None)
    fill(here, day("2026-01-28"), price="24000")  # the 27th is not here
    text = text_of(home_page._market(here, None))
    assert "24,000.00" in text and "%" not in text


@tc("TC-213-3")
@pytest.mark.parametrize("sold, last, stop, now, kind", [
    ("100", "50", "130", 38.5, "up"), ("100", "115", "130", 88.5, "down"), ("100", "100", "100", 97.5, "up"),
    ("100", "200", "130", 97.5, "down"), ("100", "0.05", "130", 2.5, "up"), ("0.05", "0.05", "0.05", 97.5, "up")])
def test_where_an_option_stands_between_nothing_and_its_stop(sold, last, stop, now, kind):
    out = parts.rail("Call", D(sold), D(last), D(stop))
    assert f'class="at {kind}" cx="{now}%"' in out and f"at {D(last):.2f}, sold at {D(sold):.2f}" in out
    assert all(0 <= float(v) <= 100 for v in re.findall(r'="(-?[\d.]+)%"', out)) and "style" not in out


@tc("TC-213-4")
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


@tc("TC-213-7")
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


@tc("TC-213-5")
def test_the_months_and_the_figures_of_a_backtest(runs, store):  # noqa: F811
    run = done(runs, store)
    body = runs_page.body(store, runs, str(run.id))[1]
    months = re.search(r'<ul class="months">(.*?)</ul>', body)[1]
    assert months.count("<li") == 1 and "Jan" in months and 'class="tiles"' in body
    assert [d.state for d in runs.days(run.id)].count(TRADED) == 1 and "By month" in body  # with the exact amounts
    assert [runs_page._thousands(v) for v in (0, 5_00, -999_00, 1_560_000, -12_34_567_00)] == [
        "0", "+\u20605", "−\u2060999", "+\u206015.6k", "−\u206012.3L"]


@tc("TC-213-6")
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


@tc("TC-213-7")
def test_what_a_tab_is_called_is_not_lost_with_its_picture():
    assert set(pages.PARENT.values()) <= {t[0] for t in pages.TABS} <= set(pages.ICONS)
