"""Several values of one setting side by side (PBI #215). Prices are made up."""
import json
import re
from dataclasses import replace

import pytest

from optiondesk.backtest.runs import DONE, RUNNING, STOPPED, WAITING, CannotRun
from optiondesk.backtest.worker import work
from optiondesk.web import compare_page, home_page, runs_page
from tests.unit.test_backtest_runs import BUILD, LAST, runs, store, text_of  # noqa: F401  (fixtures)
from tests.unit.test_backtest_runs import ask as ask_one
from tests.unit.test_backtest_runs import done as one_done
from tests.unit.test_sign_in import A, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("BT-14")
tc = pytest.mark.tc
OPEN_DAYS = {"vix_min": 0, "vix_max": 100, "vix_jump_pct": 0, "max_gap_pct": 0, "skip_events": False}


def wish(setting: str = "leg_stop_pct", values: str = "20, 30, 900", **settings) -> dict:
    return {"from": "2026-01-22", "to": "2026-01-22", "setting": setting, "values": values,
            "settings": OPEN_DAYS | settings}


def ask(runs, store, **how) -> int:  # noqa: F811
    return compare_page.ask(store, runs, wish(**how), *BUILD)


def finish(runs, store) -> None:  # noqa: F811
    while run := runs.take():
        work(runs, store, run, BUILD)


def page(store, runs, number) -> tuple[int, str, str]:  # noqa: F811
    status, body = compare_page.body(store, runs, str(number))
    return status, body, text_of(body)


@tc("TC-I215-01-1")
def test_each_value_runs_over_the_same_days_and_prices(runs, store):  # noqa: F811
    number = ask(runs, store)
    tried = runs.series(number)
    assert [r.spec.leg_stop_pct for r in tried] == [20, 30, 900] and {r.state for r in tried} == {WAITING}
    assert len({(r.first, r.last, r.prices, r.version) for r in tried}) == 1
    assert {replace(r.spec, leg_stop_pct=30.0) for r in tried} == {tried[1].spec}  # nothing else differs
    finish(runs, store)
    day = tried[0].first
    alone = runs.get(ask_one(runs, store, day, day, leg_stop_pct=20.0))
    finish(runs, store)
    alone = runs.get(alone.id)
    first = runs.series(number)[0]
    assert (first.state, first.net) == (DONE, alone.net) and runs.days(first.id) == runs.days(alone.id)


@tc("TC-I215-01-2", "TC-I215-01-3")
def test_side_by_side_with_the_smallest_fall_and_both_halves(runs, store):  # noqa: F811
    number = ask(runs, store)
    finish(runs, store)
    status, body, text = page(store, runs, number)
    rows = re.findall(r"<tr.*?</tr>", body)[1:]
    tried = runs.series(number)
    assert status == 200 and len(rows) == 3 and "partly luck" in text
    from optiondesk.backtest.results import figures
    falls = [figures(runs.days(r.id)).drawdown.amount for r in tried]
    assert [("smallest fall" in r) for r in rows] == [n == falls.index(min(falls)) for n in range(3)]
    for run, row in zip(tried, rows, strict=True):
        cells = re.findall(r"<td>(.*?)</td>", row)
        assert cells[1] == compare_page._whole(run.net) and f'href="/runs?id={run.id}"' in row
        assert len(cells) == 6 and cells[5] == str(figures(runs.days(run.id)).traded)
    lines = [compare_page._line(r, runs.days(r.id), LAST) for r in tried]
    assert all(sum(x.halves) == x.net for x in lines)
    assert ("Lost money in at least one half" in text) != ("None of them lost money" in text)


@tc("TC-I215-01-2")
def test_whole_rupees():
    assert [compare_page._whole(v) for v in (40, -1_234_567_50)] == [
        "₹0", '<span class="whole down">−\u2060₹12,34,568</span>']
    assert compare_page._whole(-250_00, False) == "₹250"


@tc("TC-I215-01-3")
def test_what_makes_them_differ_is_said(runs, store, monkeypatch):  # noqa: F811
    number = ask(runs, store)
    finish(runs, store)
    with runs._tx() as cur:
        cur.execute("UPDATE backtest_runs SET prices = 'others', note = '1 of 2; different: 2026-01-22' WHERE id = %s",
                    (number,))
    text = page(store, runs, number)[2]
    assert "not quite alike" in text and "do not trust" in text and "changed since these backtests were made" in text
    assert "smallest fall" not in re.findall(r"<tr.*?</tr>", page(store, runs, number)[1])[1]  # not of a doubtful one


@tc("TC-I215-01-4")
def test_it_starts_from_a_backtest(runs, store):  # noqa: F811
    run = one_done(runs, store, reentries=4)
    assert f'href="/compare?like={run.id}#new"' in runs_page.body(store, runs, str(run.id))[1]
    body = compare_page.body(store, runs, None, str(run.id))[1]
    assert re.search(r'id="reentries"[^>]*value="4"', body) and f'value="{run.first}"' in body
    options = re.findall(r'<option value="(.*?)"', body.split("</select>")[0])
    assert set(options) == set(compare_page.CAN) and "trail_to_cost" not in options and "entry_time" in options


@tc("TC-I215-01-5")
def test_they_wait_stop_and_go_together(runs, store):  # noqa: F811
    for _ in range(4):
        ask_one(runs, store)
    number = ask(runs, store)  # the fifth in the queue, not the fifth to seventh
    with pytest.raises(CannotRun, match="waiting already"):
        ask(runs, store)
    listed = runs_page.body(store, runs, None)[1]
    assert listed.count(f'href="/compare?id={number}"') == 1 and "0 of 3 done" in listed and "20%, 30%, 900%" in listed
    assert not compare_page.delete(runs, str(number))  # not while one waits
    status, body, text = page(store, runs, number)
    assert 'data-state="0 ended"' in body and "0 of 3 values done" in text and 'id="delete"' not in body
    assert compare_page.state(runs, str(number)) == {"state": "0 ended"}
    assert compare_page.stop(runs, str(number)) and not compare_page.stop(runs, str(number))
    assert {r.state for r in runs.series(number)} == {STOPPED} and "20% was stopped" in page(store, runs, number)[2]
    assert "compared" in runs_page.body(store, runs, None)[1]
    assert compare_page.delete(runs, str(number)) and runs.series(number) == [] and len(runs.all()) == 4
    assert page(store, runs, number)[0] == 404 and compare_page.state(runs, "x") is None
    assert compare_page.body(store, runs, "²")[0] == 404


@tc("TC-I215-01-5")
def test_one_that_runs_is_stopped_too_and_the_start_page_leaves_them_out(runs, store):  # noqa: F811
    number = ask(runs, store)
    assert runs.take().state == RUNNING and compare_page.stop(runs, str(number)) and runs.take() is None
    other = ask(runs, store)
    finish(runs, store)
    assert runs.get(other).state == DONE and "None yet" in home_page._backtest(runs, store)


@tc("TC-I215-01-6")
@pytest.mark.parametrize("setting, values, says", [
    ("leg_stop_pct", "30", "2 to 6 different"), ("leg_stop_pct", "30, 30", "2 to 6 different"),
    ("leg_stop_pct", "1 2 3 4 5 6 7", "2 to 6 different"), ("leg_stop_pct", "30, lots", "“lots” is no value"),
    ("leg_stop_pct", "30, 5000", "Stop of a leg"), ("leg_stop_pct", "30, nan", "Stop of a leg"),
    ("reentries", "1, 2.5", "“2.5” is no value"), ("entry_time", "09:20, 25:00", "“25:00” is no value"),
    ("day_stop", "1,500, 2,000", "without a comma"), ("trail_to_cost", "1, 2", "Choose a setting"),
    ("underlying", "1, 2", "Choose a setting"), ("entry_time", "09:20, 14:30", "before")])
def test_what_cannot_be_is_refused_before_anything_starts(runs, store, setting, values, says):  # noqa: F811
    with pytest.raises(CannotRun, match=says):
        ask(runs, store, setting=setting, values=values)
    assert runs.all() == []


@tc("TC-I215-01-6")
@pytest.mark.parametrize("setting, values, given", [
    ("leg_stop_pct", "30%, 35 and 40;45", [30, 35, 40, 45]), ("day_stop", "₹500 1000, 1500", [500, 1000, 1500]),
    ("day_target", "1000,500", [1000, 500]), ("entry_time", "09:20 09:50", ["09:20", "09:50"]),
    ("reentries", "0, 1", [0, 1])])
def test_values_as_people_write_them(setting, values, given):
    assert compare_page._values(setting, values) == given


@tc("TC-I215-01-1", "TC-I215-01-5")
def test_over_the_web(w, runs, store):  # noqa: F811
    phone = w.browser(A)
    w.enrol(phone)
    page = phone.get("/compare")
    assert page.status_code == 200 and "New comparison" not in page.text  # it has no prices
    assert phone.get("/compare?id=7").status_code == 404 and phone.get("/api/compare?id=7").status_code == 404
    head = {"content-type": "application/json", "origin": "https://example.invalid"}
    assert phone.post("/api/compare", content=json.dumps(wish()), headers=head).status_code == 403
    assert w.browser().get("/compare").status_code in (303, 401)
