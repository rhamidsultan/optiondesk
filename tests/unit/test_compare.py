"""Several values of one setting side by side (PBI #215). Prices are made up."""
import json
import re
from dataclasses import asdict, replace
from datetime import time

import pytest

from optiondesk.backtest.runs import DONE, RUNNING, STOPPED, WAITING, CannotRun
from optiondesk.backtest.worker import work
from optiondesk.web import compare_page, home_page, runs_page
from tests.unit.test_backtest_engine import prices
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
def test_side_by_side_with_the_smallest_fall_and_both_halves(runs, tmp_path):  # noqa: F811
    store = prices(tmp_path, story="100 + 2 * hour(start)")  # noqa: F811 - both options rise all day
    number = ask(runs, store, setting="exit_time", values="14:01, 15:01, 15:15")
    finish(runs, store)
    status, body, text = page(store, runs, number)
    rows = re.findall(r"<li.*?</li>", body.split("How sure")[0])
    tried = runs.series(number)
    assert status == 200 and len(rows) == 3 and "partly luck" in text
    from optiondesk.backtest.results import figures
    falls = [figures(runs.days(r.id)).drawdown.amount for r in tried]
    assert len(set(falls)) > 1 and [("smallest fall" in r) for r in rows] == [f == min(falls) for f in falls]
    for run, row in zip(tried, rows, strict=True):
        cells = re.findall(r"<dd>(.*?)</dd>", row)
        assert cells[1] == compare_page._whole(run.net) and f'href="/runs?id={run.id}"' in row
        assert len(cells) == 6 and cells[5] == str(figures(runs.days(run.id)).traded)
    lines = [compare_page._line(r, runs.days(r.id), LAST) for r in tried]
    assert all(sum(x.halves) == x.net for x in lines)
    assert ("Lost money in at least one half" in text) != ("None of them lost money" in text)


@tc("TC-I215-01-2")
def test_which_one_is_marked(runs, store):  # noqa: F811
    number = ask(runs, store)
    finish(runs, store)
    a, b, c = runs.series(number)

    def line(run, fall, traded=100):
        return compare_page.Line(run, str(run.id), 0, fall, 0, traded, (0, 0))

    def marked(*lines, ended=True):
        return compare_page._calmest(list(lines), ended)

    assert marked(line(a, 5), line(b, 5), line(c, 9)) == ({a.id, b.id}, "")
    assert marked(line(a, 5), line(b, 5), line(c, 5)) == (set(), "All of them fell equally far.")
    found, why = marked(line(a, 5, 1), line(b, 9), line(c, 9))
    assert found == {a.id} and f"{a.id} traded on 1 day, {b.id} on 100" in why
    assert marked(line(a, 5, 90), line(b, 9))[1] == "" and marked(line(a, 0, 0), line(b, 9), line(c, 10))[0] == {b.id}
    assert marked(line(a, 5), line(b, 9), ended=False) == (set(), "")
    doubtful = replace(a, note="1 of 2; different: 2026-01-22")
    assert marked(line(doubtful, 5), line(b, 7), line(c, 9))[0] == {b.id}
    assert "None of them traded" in compare_page._doubts([a, b], [line(a, 0, 0), line(b, 0, 0)], None)


@tc("TC-I215-01-5")
def test_comparisons_do_not_push_a_backtest_out_of_the_list(runs, store):  # noqa: F811
    run = one_done(runs, store)
    for _ in range(3):
        compare_page.stop(runs, str(ask(runs, store)))
    assert run.id in {r.id for r in runs.all(most=4)} and len(runs.all(most=4)) == 10 and len(runs.all(most=3)) == 9
    assert runs.last_done().id == run.id and f'href="/runs?id={run.id}"' in home_page._backtest(runs, store)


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
    assert "Not quite alike" in text and "smallest fall" not in text and "do not trust" in text
    assert "changed since these backtests were made" in text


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
    assert "compared" not in runs_page.body(store, runs, None)[1]
    assert "<strong>stopped</strong>" in runs_page.body(store, runs, None)[1]
    assert compare_page.delete(runs, str(number)) and runs.series(number) == [] and len(runs.all()) == 4
    assert page(store, runs, number)[0] == 404 and compare_page.state(runs, "x") is None
    assert compare_page.body(store, runs, "²")[0] == 404


@tc("TC-I215-01-5")
def test_one_that_runs_is_stopped_too_and_the_start_page_leaves_them_out(runs, store):  # noqa: F811
    number = ask(runs, store)
    assert runs.take().state == RUNNING and compare_page.stop(runs, str(number)) and runs.take() is None
    other = ask(runs, store)
    finish(runs, store)
    assert runs.get(other).state == DONE and "Only comparisons so far" in home_page._backtest(runs, store)
    assert "compared" in runs_page.body(store, runs, None)[1]
    member = runs_page.body(store, runs, str(other + 1))[1]
    assert f'href="/compare?id={other}"' in member  # a value's own page leads back


@tc("TC-I215-01-6")
@pytest.mark.parametrize("setting, values, says", [
    ("leg_stop_pct", "30", "2 to 6 different"), ("leg_stop_pct", "30, 30", "2 to 6 different"),
    ("leg_stop_pct", "1 2 3 4 5 6 7", "2 to 6 different"), ("leg_stop_pct", "30, lots", "“lots” does not fit"),
    ("leg_stop_pct", "30, 5000", "Stop of a leg"), ("leg_stop_pct", "30, nan", "Stop of a leg"),
    ("reentries", "1, 2.5", "“2.5” does not fit"), ("entry_time", "09:20, 25:00", "“25:00” does not fit"),
    ("entry_time", "09:20:30, 09:50", "“09:20:30” does not fit"),
    ("entry_time", "0920, 0950", "does not fit"),
    ("day_stop", "1,500, 2,000", "without a comma"), ("trail_to_cost", "1, 2", "Choose a setting"),
    ("underlying", "1, 2", "Choose a setting"), ("entry_time", "09:20, 14:30", "before")])
def test_what_cannot_be_is_refused_before_anything_starts(runs, store, setting, values, says):  # noqa: F811
    with pytest.raises(CannotRun, match=says):
        ask(runs, store, setting=setting, values=values)
    assert runs.all() == []


@tc("TC-I215-01-6")
@pytest.mark.parametrize("setting, values, given", [
    ("leg_stop_pct", "30%, 35 and 40;45", [30, 35, 40, 45]), ("day_stop", "₹500 1000, 1500", [500, 1000, 1500]),
    ("day_target", "1000,500", [1000, 500]), ("entry_time", "09:20 9.35, 10.15", ["09:20", "09:35", "10:15"]),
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


@tc("TC-I215-01-6")
def test_the_example_fits_the_setting():
    from optiondesk.spec import Spec
    for name in compare_page.CAN:
        hint = compare_page._hint(name)
        example = hint.split("for example ")[1].split(";")[0]
        values = compare_page._values(name, example)  # can be written like that
        usual = {k: f"{v:%H:%M}" if isinstance(v, time) else v for k, v in asdict(Spec()).items()
                 if k not in compare_page.spec_view.FIXED}
        for value in values:
            assert compare_page.spec_of(usual | {name: value})  # and fits the usual settings
    assert "times in India, for example 09:20, 09:35" in compare_page._hint("entry_time")
    assert compare_page._hint("day_target").endswith("0 = off")


@tc("TC-I215-01-6")
@pytest.mark.parametrize("change, said, of_values", [
    ({"values": "30"}, "2 to 6 different", True), ({"values": "30, 5000"}, "Stop of a", True),
    ({"from": "2026-01-22", "to": "2026-01-21"}, "must not be after", False),
    ({"settings": {"lots": 500}}, "", False)])
def test_only_what_is_wrong_with_the_values_is_said_of_them(runs, store, change, said, of_values):  # noqa: F811
    with pytest.raises(CannotRun, match=said) as wrong:
        compare_page.ask(store, runs, wish() | change, *BUILD)
    assert isinstance(wrong.value, compare_page.ValuesWrong) is of_values


@tc("TC-I215-01-4")
def test_the_last_one_left_is_done_not_stopped(runs, store):  # noqa: F811
    number = ask(runs, store)
    finish(runs, store)
    for run in runs.series(number)[1:]:
        runs.delete(run.id)
    assert "stopped" not in text_of(runs_page._series_line(runs.series(number)))
