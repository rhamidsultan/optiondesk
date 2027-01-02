"""Stored runs and the worker (PBI B-18, #41, with B-02, #25) and their page (B-14, #37), on a real Postgres."""
import html
import os
import re
import sys
import threading
import time
from datetime import date

import psycopg
import pytest

from optiondesk.backtest import runs as module
from optiondesk.backtest import worker
from optiondesk.backtest.engine import Backtest, Day, as_text
from optiondesk.backtest.runs import CannotRun, Runs
from optiondesk.backtest.worker import work
from optiondesk.prices.store import Store
from optiondesk.prices.version import price_version
from optiondesk.together import BACKTEST, Helper
from optiondesk.web import backtest_page, runs_page, spec_view
from tests.price_files import any_day, fill
from tests.unit.test_backtest_engine import DAY, prices
from tests.unit.test_sign_in import A, Clock, World, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("BT-09", "BT-14", "NFR-05")
tc = pytest.mark.tc
FIRST, LAST = date(2026, 1, 20), date(2026, 1, 27)  # five trading days; only DAY has prices
BUILD = ("1.0", "c" * 40)


@pytest.fixture
def runs(url) -> Runs:  # noqa: F811
    out = Runs(url, Clock())
    out.create_schema()
    out.create_schema()  # at every start of the app and of the worker
    return out


@pytest.fixture
def store(tmp_path) -> Store:
    return prices(tmp_path)


def ask(runs: Runs, store: Store, first: date = FIRST, last: date = LAST, build=BUILD, **spec) -> int:
    return runs.ask(any_day(**spec), first, last, prices=price_version(store), version=build[0], commit=build[1])


def done(runs: Runs, store: Store, **spec):
    number = ask(runs, store, **spec)
    work(runs, store, runs.take(), BUILD)
    return runs.get(number)


def text_of(body: str) -> str:
    return " ".join(html.unescape(re.sub(r"<svg.*?</svg>|<[^>]+>", " ", body, flags=re.S))
            .replace("\u2060", "").split())


def page(store: Store | None, runs: Runs, asked: object = None) -> tuple[int, str, str]:
    status, body = runs_page.body(store, runs, None if asked is None else str(asked))
    return status, body, text_of(body)


@tc("TC-B-02-2", "TC-B-02-3")
def test_a_run_keeps_its_settings_prices_and_version_and_repeats_to_the_paisa(runs, store):
    run = done(runs, store, reentries=3)
    assert (run.state, run.spec, run.prices, run.version, run.commit) == (
        "done", any_day(reentries=3), price_version(store), *BUILD)
    days = list(Backtest(store, any_day(reentries=3)).run(FIRST, LAST))
    assert runs.days(run.id) == days and as_text(runs.days(run.id)) == as_text(days)  # nothing is lost on the way
    assert [d.state for d in days].count("traded") == 1 and run.net == sum(d.net for d in days) != 0
    assert (run.days_all, run.days_done, run.note) == (5, 5, "1 of 1")
    again = done(runs, store, reentries=3)
    assert again.id != run.id and as_text(runs.days(again.id)) == as_text(days)


def test_every_kind_of_day_comes_back_as_it_was(tmp_path):
    for n, spec in enumerate((any_day(), any_day(vix_min=10.0), any_day(trail_to_cost=False, reentry_drop_pct=5.0))):
        for day in Backtest(prices(tmp_path / str(n)), spec).run(FIRST, LAST):
            assert Day.from_json(day.as_json()) == day


@tc("TC-B-18-1")
def test_the_queue(runs, store):
    first, second, third = (ask(runs, store) for _ in range(3))
    assert [r.id for r in runs.all()] == [third, second, first] and runs.ahead(third) == 2 and not runs.ahead(first)
    assert runs.stop(second) and not runs.stop(second) and runs.get(second).state == "stopped"
    assert runs.take().id == first and runs.get(first).state == "running" and runs.ahead(third) == 1
    assert runs.take().id == first  # the worker was started again: the same run goes on
    assert runs.stop(first) and not runs.add(first, Day(DAY, "left")) and runs.days(first) == []
    assert runs.take().id == third and runs.delete(first) and not runs.delete(first) and runs.get(first) is None
    runs.end(third, "done", "")
    assert runs.take() is None and runs.get(third).ended_at == runs.now()


def test_not_too_many_wait_and_the_days_are_in_order(runs, store):
    for _ in range(module.MOST_WAITING):
        ask(runs, store)
    with pytest.raises(CannotRun, match="waiting already"):
        ask(runs, store)
    with pytest.raises(CannotRun, match="first day"):
        ask(runs, store, first=LAST, last=FIRST)


@tc("TC-B-18-2")
def test_an_interrupted_run_goes_on_after_its_last_day(runs, store, monkeypatch):
    whole = as_text(runs.days(done(runs, store).id))
    number, seen, real = ask(runs, store), [], Backtest.day

    def breaks(self, day: date) -> Day:
        seen.append(day.day)
        if len(seen) == 3:
            raise psycopg.OperationalError("the server restarts")
        return real(self, day)

    monkeypatch.setattr(Backtest, "day", breaks)
    with pytest.raises(psycopg.OperationalError):
        work(runs, store, runs.take(), BUILD)
    assert (runs.get(number).state, runs.get(number).days_done) == ("running", 2)
    work(runs, store, runs.take(), BUILD)
    assert seen == [20, 21, 22, 22, 23, 27] and as_text(runs.days(number)) == whole
    assert (runs.get(number).state, runs.get(number).days_done) == ("done", 5)


@pytest.mark.parametrize("what", ["prices", "version"])
def test_one_run_never_mixes_two_prices_or_two_versions(runs, store, what):
    number, test = ask(runs, store), Backtest(store, any_day())
    run = runs.take()
    runs.add(number, test.day(FIRST))
    runs.add(number, Day(date(2026, 1, 21), "traded", net=-999))
    build = BUILD
    if what == "prices":
        fill(store, date(2026, 1, 21), price="23500")
        (store.root / "imports.json").write_text('{"units": {"another": {"sha256": "x"}}}')
    else:
        build = ("1.1", "d" * 40)
    work(runs, store, run, build)
    now = runs.get(number)
    assert (now.state, now.days_done, now.version, now.prices) == ("done", 5, build[0], price_version(store))
    assert runs.days(number)[1].net == 0 and now.net == sum(d.net for d in runs.days(number))


def test_prices_that_come_in_during_a_run_start_it_again(runs, store, monkeypatch):
    number, real = ask(runs, store), Backtest.day

    def meanwhile(self, day: date) -> Day:
        if day == LAST:
            (store.root / "imports.json").write_text('{"units": {"another": {"sha256": "x"}}}')
        return real(self, day)

    monkeypatch.setattr(Backtest, "day", meanwhile)
    before = price_version(store)
    work(runs, store, runs.take(), BUILD)
    assert (runs.get(number).state, runs.get(number).prices) == ("running", before)
    work(runs, store, runs.take(), BUILD)
    after = price_version(store)
    assert (runs.get(number).state, runs.get(number).prices) == ("done", after) and before != after


@tc("TC-B-18-1")
def test_a_run_that_fails_says_why(runs, store, monkeypatch):
    late = ask(runs, store, first=date(2029, 1, 1), last=date(2029, 1, 31))
    work(runs, store, runs.take(), BUILD)
    assert runs.get(late).state == "failed" and "2029" in runs.get(late).note
    broken = ask(runs, store)
    monkeypatch.setattr(Backtest, "day", lambda *_: 1 / 0)
    work(runs, store, runs.take(), BUILD)
    assert (runs.get(broken).state, runs.get(broken).note) == ("failed", "ZeroDivisionError: division by zero")
    assert "This backtest could not be finished. Start it again." in page(store, runs, broken)[2]


def test_a_run_that_ends_the_worker_again_and_again_does_not_hold_the_others_up(runs, store):
    bad, good = ask(runs, store), ask(runs, store)
    for _ in range(module.MOST_TRIES):
        assert runs.take().id == bad
    assert runs.take().id == good and "3 times in the same place" in runs.get(bad).note
    runs.take()
    runs.take()
    runs.add(good, Day(FIRST, "left"))  # a day further: it counts from there
    assert runs.take().id == good


def test_a_stopped_run_ends_at_the_next_day(runs, store, monkeypatch):
    number, real = ask(runs, store), Backtest.day

    def stops(self, day: date) -> Day:
        if day == DAY:
            runs.stop(number)
        return real(self, day)

    monkeypatch.setattr(Backtest, "day", stops)
    work(runs, store, runs.take(), BUILD)
    assert (runs.get(number).state, len(runs.days(number))) == ("stopped", 2)
    text = page(store, runs, number)[2]
    assert "A second calculation was not made" in text
    assert "You stopped it after 2 days." in text and "Only the days that were done:" in text


def test_a_day_the_second_calculation_disputes_is_named(runs, store, monkeypatch):
    real = worker.differences

    def disputes(store, spec, fills, days):
        looked, _ = real(store, spec, fills, days)
        return looked, [real.__globals__["Difference"](str(DAY), "net", 1, 2)]

    monkeypatch.setattr(worker, "differences", disputes)
    run = done(runs, store)
    assert run.note == "0 of 1; different: 2026-01-22"
    text = page(store, runs, run.id)[2]
    assert "Do not trust this result. A second calculation comes to something else on 1 of 1 day: 22 Jan 2026." in text
    assert "agrees on 0 of 1 days looked at" in text and "do not trust" in page(store, runs)[2]


# --- the process

@tc("TC-B-18-3")
def test_the_worker_is_a_process_of_its_own_with_low_priority_and_a_memory_limit(runs, store, url):  # noqa: F811
    number = ask(runs, store)
    helper = Helper(BACKTEST, wait=0.1, OD_DATABASE_URL=url, OD_PRICES=str(store.root))
    helper.start()
    try:
        until = time.monotonic() + 60
        while runs.get(number).state != "done" and time.monotonic() < until:
            time.sleep(0.1)
        assert runs.get(number).state == "done"
        pid = helper._process.pid
        assert pid != os.getpid() and os.getpriority(os.PRIO_PROCESS, pid) >= worker.NICE
        if sys.platform == "linux":
            limits = open(f"/proc/{pid}/limits").read()
            assert re.search(rf"Max address space\s+{worker.MEMORY}\s", limits)
        with runs.only_worker() as mine:
            assert not mine  # its place is taken
    finally:
        helper.end()
    assert helper._process.poll() is not None and not helper._thread.is_alive()
    with runs.only_worker() as mine:
        assert mine


def test_the_worker_is_started_again_when_it_ends(tmp_path):
    marks = tmp_path / "marks"
    helper = Helper(["-c", f"open({str(marks)!r}, 'a').write('x')"], wait=0.01)
    helper.start()
    until = time.monotonic() + 30
    while (not marks.exists() or marks.stat().st_size < 3) and time.monotonic() < until:
        time.sleep(0.02)
    helper.end()
    assert marks.stat().st_size >= 3 and threading.active_count() < 20


# --- the page

@tc("TC-B-14-1", "TC-B-14-3")
def test_the_page_of_a_run(runs, store):
    run = done(runs, store, reentries=3)
    status, body, text = page(store, runs, run.id)
    net = f"{abs(run.net) / 100:,.2f}"
    assert status == 200 and f"20 Jan 2026 to 27 Jan 2026: +₹{net}" in text
    assert "Times a stopped leg is sold again: 3 (usually 1)" in text
    assert "1 traded 0 left alone by a day filter, 4 for want of prices or rules" in text
    assert "A second calculation agrees on 1 of 1 days looked at." in text and "No order was placed." in text
    assert "Do not decide with it alone." in text
    assert "1 day is priced from TrueData alone" in text and "All 5 days" in text
    assert "Prices: 1 day is complete, 0 thin, 4 not there." in text
    assert f'href="/backtest?date={DAY}&amp;run={run.id}#result"' in body and "3 sales" in text
    assert "The prices or the app changed" in text  # this process is not version 1.0
    assert 'id="delete"' in body and 'id="stop"' not in body


def test_the_list_and_the_waiting_and_running_page(runs, store):
    assert "Asked for" not in page(store, runs)[2]
    one, two = ask(runs, store), ask(runs, store, lots=2)
    text = page(store, runs)[2]
    assert text.count("20 Jan 2026 to 27 Jan 2026") == 2 and "waits" in text
    assert ("Lots per leg: 2; Trade only if India VIX is at least: 0; Trade only if India VIX is at most: 100; "
            "and 3 more") in text
    status, body, text = page(store, runs, two)
    assert "Waiting. 1 other comes first." in text
    assert 'id="stop"' in body and 'id="delete"' not in body
    runs.take()
    runs.expect(one, 1_005)
    runs.add(one, Day(FIRST, "left"))
    assert "Day 1 of 1,005" in page(store, runs, one)[2] and "day 1 of 1,005" in page(store, runs)[2]
    assert runs_page.state(runs, str(one)) == {"state": "running", "done": 1, "all": 1_005}
    assert not runs_page.delete(runs, str(one)) and runs_page.stop(runs, str(one)) and runs_page.delete(runs, str(one))


@pytest.mark.parametrize("asked", ["99", "0", "-1", "x", "", "1e3", "²", "9" * 30, "<b>"])
def test_a_run_that_is_not_there(runs, store, asked):
    status, body, text = page(store, runs, asked)
    assert status == 404 and "There is no such backtest." in text and "<b>" not in body
    assert runs_page.state(runs, asked) is None and not runs_page.stop(runs, asked)


@pytest.mark.parametrize("change, says", [
    ({"from": "soon"}, "Choose both days first."), ({"from": "2026-01-01"}, "The stored prices go from Thu 22 Jan"),
    ({"to": "2027-01-01"}, "The stored prices go from"), ({"settings": {"underlying": "SENSEX"}}, "not settings"),
    ({"settings": [1]}, "not settings"), ({"settings": {"strategy": "other"}}, "not settings"),
    ({"settings": {"nothing": 1}}, "there is no such setting"),
    ({"settings": {"reentries": 1.5}}, "“Times a stopped leg is sold again” must be a whole number"),
    ({"settings": {"entry_time": "15:20"}}, "“Sell at”"),
    ({"settings": {"vix_min": 30.0}}, "must be below “Trade only if India VIX is at most”"),
    ({"settings": {"day_stop": 1e9}}, "must be from 0 to 1,00,00,000 (net rupees)")])
def test_what_cannot_be_asked(runs, store, change, says):
    data = {"from": str(DAY), "to": str(DAY)} | change
    with pytest.raises(CannotRun) as e:
        runs_page.ask(store, runs, data, *BUILD)
    assert says in str(e.value) and str(e.value).endswith(".") and runs.all() == []


def test_a_day_of_a_run_has_the_settings_of_the_run(runs, store):
    run = done(runs, store, reentries=0)
    status, body = backtest_page.body(store, str(DAY), run)
    text = text_of(body)
    assert "with the settings of that backtest" in text and "Sold the call again" not in text
    assert f'href="/runs?id={run.id}"' in body and f'/backtest.csv?date={DAY}&amp;run={run.id}"' in body
    assert "so this day may differ from its line there" in text


def test_runs_over_the_web(w):  # noqa: F811
    phone = w.browser(A)
    Runs(w.url).create_schema()
    for path in ("/runs", "/api/runs?id=1"):
        assert phone.get(path).status_code in (303, 401)
    assert phone.post("/api/runs", json={}).status_code == 401
    w.enrol(phone)
    assert "No prices here yet" in phone.get("/runs").text and phone.get("/runs?id=7").status_code == 404
    assert phone.get("/api/runs?id=7").status_code == 404
    answer = phone.post("/api/runs", json={"from": str(DAY), "to": str(DAY)})
    assert (answer.status_code, answer.json()) == (400, {"error": "There are no prices here yet."})
    assert phone.post("/api/runs", json={"from": str(DAY)}).status_code == 400
    assert phone.post("/api/runs/stop", json={"id": "7"}).status_code == 409
    assert phone.post("/api/runs/other", json={"id": "7"}).status_code == 404
    assert w.browser(A, origin="https://elsewhere.example").post("/api/runs", json={}).status_code == 403


def test_days_on_which_the_market_was_closed_are_not_run(runs, store):
    fill(store, date(2026, 1, 28), price="23500")  # so that the 26th, a holiday, lies between the stored days
    with pytest.raises(CannotRun, match="closed on all of these days"):
        runs_page.ask(store, runs, {"from": "2026-01-24", "to": "2026-01-26"}, *BUILD)


def test_the_settings_in_words():
    spec = any_day(day_stop=25_000.0, reentry_drop_pct=20.0, max_gap_pct=0.0)
    said = " | ".join(spec_view.changed(spec))
    assert "Close for the day at this loss: ₹25,000 (usually off)" in said
    assert "Sell it again this much below its high since the stop: 20% (usually at its first sold price)" in said
    assert "Skip the day if NIFTY opened further than this from yesterday's close: off (usually 0.6%)" in said
    assert spec_view.shown("day_stop", 4_000.5) == "₹4000.50"


@pytest.mark.parametrize("value, says", [(-50_000, "−₹50,000"), (0, "₹0"), (-750_000, "−₹7.5 lakh"), (2e7, "₹2 crore"),
                                         (2.5, "₹2.5")])
def test_the_numbers_beside_the_total(value, says):
    assert runs_page._short_rupees(value) == says


def test_an_amount_is_never_torn_apart(runs, store):
    body = page(store, runs, done(runs, store).id)[1]
    assert body.count("₹") > 5 and not re.search(r"[+−]₹", re.sub(r"<svg.*?</svg>", "", body, flags=re.S))


def test_another_backtest_from_the_settings_of_one(runs, store):
    number = ask(runs, store, first=DAY, reentries=7, lots=3)
    runs.stop(number)
    assert f'href="/runs?like={number}#new"' in page(store, runs, number)[1]
    body = runs_page.body(store, runs, None, str(number))[1]
    assert re.search(r'id="reentries"[^>]* value="7"', body) and re.search(r'id="lots"[^>]* value="3"', body)
    assert f'required value="{DAY}"' in body and "As in" in body
    assert "As in" not in runs_page.body(store, runs, None, "99")[1]


@tc("TC-B-02-2")
def test_prices_that_wait_for_their_check_are_another_version(store):
    before = price_version(store)
    (store.root / "imports.json").write_text('{"units": {}, "to_check": ["2026-01-22"]}')
    waiting = price_version(store)
    (store.root / "imports.json").write_text('{"units": {}, "to_check": []}')
    assert waiting != before == price_version(store)
