"""Paper sessions side by side over the days they share (PBI #217). Every result here is made up."""
import html
import re
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from optiondesk.backtest.engine import LEFT, TRADED, Day
from optiondesk.paper import runner
from optiondesk.paper.sessions import PaperDay
from optiondesk.web import results_page
from tests.price_files import any_day
from tests.unit.test_paper import BUILD, at, sessions  # noqa: F401  (fixture)
from tests.unit.test_sign_in import A, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("PAP-07")
tc = pytest.mark.tc
MONDAY = date(2026, 2, 2)
TODAY = date(2026, 6, 1)
CHEAP = Day(MONDAY, TRADED, strike=23_500, quantity=65)


def weekdays(count: int, first: date = MONDAY) -> list[date]:
    return [d for n in range(count * 2 + 7) if (d := first + timedelta(days=n)).weekday() < 5][:count]


def begin(sessions, name: str, when: datetime | None = None, **spec) -> int:  # noqa: F811
    return sessions.start(name, any_day(day_stop=5_000.0, **spec), at=when or at("09:00", MONDAY), **BUILD)


def keep(sessions, number: int, day: date, rupees: float, compared: str = "", **how) -> None:  # noqa: F811
    parts = {"over": True, "left_out": "", "feed": "live"} | {k: how.pop(k) for k in ("over", "left_out", "feed")
                                                             if k in how}
    sessions.keep(PaperDay(number, at("15:30", day), day=replace(CHEAP, date=day, net=round(rupees * 100), **how),
                           legs=(), build="1", **parts))
    sessions.compare(number, day, compared, "p")


def page(sessions, *asked) -> tuple[int, str, str]:  # noqa: F811
    status, body = results_page.body(sessions, [str(n) for n in asked], TODAY)
    return status, body, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).replace("\u2060", "").split())


def best(body: str) -> list[int]:
    return [int(n) for n in re.findall(r'class="best"><p><a href="/paper\?id=(\d+)"', body)]


def figures(body: str) -> list[dict[str, str]]:
    return [{k: re.sub(r"<.*?>|\u2060", "", v) for k, v in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", li)}
            for li in re.findall(r"<li.*?</li>", body.split('class="tried')[1].split("</section>")[0])]


@tc("TC-I217-01-1")
def test_only_the_days_that_both_have_are_counted(sessions):  # noqa: F811
    one, two = begin(sessions, "Usual"), begin(sessions, "Improved", at("08:00", date(2026, 2, 3)), leg_stop_pct=70.0)
    for day, a, b in zip(weekdays(5), (9000, 1000, -3000, -500, 2000), (None, 500, -1000, 800, 100), strict=True):
        keep(sessions, one, day, a, runner.SAME)
        if b is not None:
            keep(sessions, two, day, b, runner.SAME)
    status, body, text = page(sessions)
    assert status == 200 and "4 finished days that all of them had, Tue 3 Feb 2026 to Fri 6 Feb 2026" in text
    assert figures(body) == [
        {"Deepest fall": "₹3,500", "Result": "−₹500", "Worst day": "−₹3,000", "Days traded": "4 of 4",
         "Against backtest": "₹0", "Other trades": "0 of 4"},
        {"Deepest fall": "₹1,000", "Result": "+₹400", "Worst day": "−₹1,000", "Days traded": "4 of 4",
         "Against backtest": "₹0", "Other trades": "0 of 4"}]
    assert best(body) == []  # after four days that says nothing
    assert "Earlier days are not counted: Improved started on Tue 3 Feb 2026. Tap a name" in text
    status, body, text = page(sessions, one)  # one alone has its own five days
    assert "5 finished days that count" in text and figures(body)[0]["Result"] == "+₹8,500" and "smallest" not in text
    assert f'href="/results?s={one}&amp;s={two}"' in body  # and the other one can be added again


@tc("TC-I217-01-1", "TC-I217-01-5")
def test_the_smallest_fall_is_marked_when_it_says_something(sessions):  # noqa: F811
    one, two, three = begin(sessions, "Usual"), begin(sessions, "Improved"), begin(sessions, "Idle")
    big = begin(sessions, "Two lots", lots=2)
    for n, day in enumerate(weekdays(results_page.FEW)):
        for number, rupees in ((one, -900 if n % 2 else 1000), (two, -300 if n % 2 else 300), (big, 10)):
            keep(sessions, number, day, rupees)
        keep(sessions, three, day, 0, state=LEFT, reason="India VIX is high", filtered=True)
    _, body, text = page(sessions, one, two)
    assert best(body) == [two] and "the smallest fall can change with a single bad day" in text
    _, body, text = page(sessions, one, two, three)  # the one that never traded does not win
    assert best(body) == [two] and "The best of several is partly luck." in text and "a day more than" not in text
    _, body, text = page(sessions, one, big)
    assert best(body) == [] and "different numbers of lots" in text


@tc("TC-I217-01-2")
def test_a_day_that_one_of_them_lacks_is_named(sessions):  # noqa: F811
    one, two = begin(sessions, "Usual"), begin(sessions, "Improved")
    days = weekdays(5)
    for day in days:
        keep(sessions, one, day, 100)
    keep(sessions, two, days[0], 50)
    keep(sessions, two, days[1], -20_000, over=False)
    keep(sessions, two, days[3], 50)
    text = page(sessions)[2]
    assert "2 finished days" in text and "3 days left out" in text
    assert text.count("Improved: it has no finished day.") == 3 and "Too few days to choose by." in text
    sessions.stop(two, at=at("16:00", days[3]))
    text = page(sessions, one, two)[2]
    assert "Later days are not counted: Improved stopped on Thu 5 Feb 2026." in text and "2 days left out" in text
    three = begin(sessions, "Third", at("09:00", days[4]))
    keep(sessions, three, days[4], 10)
    text = page(sessions, two, three)[2]
    assert "Improved stopped before Third started." in text and "not counted" not in text
    body = results_page.body(sessions, [str(one), str(two)], days[2])[1]  # today may still come
    assert body.count("it has no finished day") == 1


@tc("TC-I217-01-2")
def test_a_day_in_doubt_counts_for_none_of_them(sessions):  # noqa: F811
    one, two = begin(sessions, "Usual", at("10:00", MONDAY)), begin(sessions, "Improved")
    days = weekdays(8)
    doubts = [{}, {"left_out": "for 9 minutes <no price>"}, {"feed": "replay 2026-01-02 09:00 x1"},
              {"compared": f"{runner.LEFT_ALONE} a thin day"}, {"state": LEFT, "reason": "no price of the call"},
              {"state": LEFT, "reason": "India VIX is high", "filtered": True}, {"over": False}, {}]
    for day, how in zip(days, doubts, strict=True):
        keep(sessions, one, day, 0 if "state" in how else 100, **how)
        keep(sessions, two, day, 1000)
    status, body, text = page(sessions)
    assert "2 finished days that all of them had" in text  # the filter's day and the last one
    assert [f["Result"] for f in figures(body)] == ["+₹100", "+₹2,000"]
    assert [f["Days traded"] for f in figures(body)] == ["1 of 2", "2 of 2"]
    left = text.split("Days left out")[1]
    for day, why in zip((6, 5, 4, 3, 2), ("no price of the call", "a thin day", "a stored day was shown again",
                                          "for 9 minutes <no price>", "it was started during the day"), strict=True):
        assert f"{day} Feb 2026" in left and why in left
    assert "<no price>" not in body and "it has no finished day" in left  # the day that is not over


@tc("TC-I217-01-3")
def test_beside_its_backtest(sessions):  # noqa: F811
    one, days = begin(sessions, "Usual"), weekdays(6)
    for day, a, said in zip(days, (100, 200, 300, 400, 500, 600), (
            runner.SAME, f"{runner.NEAR} 21000", f"{runner.OTHER} -50000", runner.BY_HAND, "", "near"), strict=True):
        keep(sessions, one, day, a, said)
    status, body, text = page(sessions)
    assert figures(body)[0]["Against backtest"] == "+₹790" and figures(body)[0]["Other trades"] == "1 of 3"
    assert ("On the 3 days compared: paper +₹600 , backtest −₹190 . Other trades than the backtest: "
            "Wed 4 Feb") in text  # 600 - (-190)
    assert "Not compared, you closed something by hand: Thu 5 Feb" in text
    assert f'<a href="/paper?id={one}&amp;date=2026-02-04#result">' in body


@tc("TC-I217-01-2")
def test_the_first_day_too_when_it_was_not_finished(sessions):  # noqa: F811
    one, two = begin(sessions, "Usual"), begin(sessions, "Improved", at("09:20", MONDAY))
    evening = begin(sessions, "Evening", at("18:00", MONDAY))
    keep(sessions, two, MONDAY, -20_000, over=False)
    for day in weekdays(3):
        for number in (one, two, evening):
            if day > MONDAY or number == one:
                keep(sessions, number, day, 10) if (number, day) != (two, MONDAY) else None
    text = page(sessions, one, two)[2]
    assert "Mon 2 Feb 2026 : Improved: it has no finished day." in text and "1 day left out" in text
    assert "1 day left out" in page(sessions, two)[2]  # alone as well
    text = page(sessions, one, evening)[2]  # it could not have that day
    assert "left out" not in text and "Evening started on Mon 2 Feb 2026 after the entry time." in text


@tc("TC-I217-01-6")
def test_a_short_try_is_not_said_to_have_ended_before_it_began(sessions):  # noqa: F811
    one, trial = begin(sessions, "Usual"), begin(sessions, "Trial", at("10:00", MONDAY))
    for number in (one, trial):
        keep(sessions, number, MONDAY, 10)
    sessions.stop(trial, at=at("11:00", MONDAY))
    assert "started." not in page(sessions, trial)[2] and "Tap a name" not in page(sessions, trial)[2]
    sessions.stop(one, at=at("16:00", MONDAY))
    text = page(sessions, one, trial)[2]
    assert "stopped before" not in text and "Trial: it was started during the day" in text


@tc("TC-I217-01-2")
def test_many_days_left_out_fold_and_say_a_shared_reason_once(sessions):  # noqa: F811
    one, two = begin(sessions, "Usual"), begin(sessions, "Improved")
    for day in weekdays(8):
        for number in (one, two):
            keep(sessions, number, day, 0, state=LEFT, reason="no index price")
    text = page(sessions)[2]
    assert "Wed 11 Feb 2026 : no index price. Tue 10 Feb" in text and "3 more Wed 4 Feb" in text
    assert "Tap a name above to take it away." in text


@tc("TC-I217-01-3")
def test_all_compared_or_none(sessions):  # noqa: F811
    one, day = begin(sessions, "Usual"), weekdays(2)
    keep(sessions, one, day[0], 100)
    assert "Not compared yet: Mon 2 Feb" in page(sessions)[2] and "its backtest" not in page(sessions)[2]
    sessions.compare(one, day[0], f"{runner.OTHER} 15000", "q")
    keep(sessions, one, day[1], 10, runner.SAME)
    _, body, text = page(sessions)
    assert figures(body)[0]["Against backtest"] == "−₹50"
    assert "Other trades than the backtest: Mon 2 Feb" in text
    sessions.compare(one, day[0], runner.SAME, "r")
    assert figures(page(sessions)[1])[0]["Against backtest"] == "₹0"


@tc("TC-I217-01-3")
def test_many_days_with_other_trades_are_not_all_listed(sessions):  # noqa: F811
    one = begin(sessions, "Usual")
    for day in weekdays(8):
        keep(sessions, one, day, 100, f"{runner.OTHER} 0")
    _, body, text = page(sessions)
    assert "Other trades than the backtest: Wed 11 Feb Tue 10 Feb" in text
    assert "3 more Wed 4 Feb Tue 3 Feb Mon 2 Feb" in text
    assert body.count("#result") == 8 and figures(body)[0]["Other trades"] == "8 of 8"


@tc("TC-I217-01-4")
def test_week_by_week(sessions):  # noqa: F811
    one, days = begin(sessions, "Usual"), weekdays(36)
    for n, day in enumerate(days):
        keep(sessions, one, day, n)
    _, body, text = page(sessions)
    weeks = text.split("Week by week")[1]
    assert weeks.split()[:8] == ["Week", "of", "23", "Mar", "1", "day", "Usual", "+₹35"]
    assert "Week of 2 Feb 5 days Usual +₹10" in weeks.split("Earlier weeks")[1]
    assert weeks.split("Earlier weeks")[0].count("Week of") == results_page.WEEKS and weeks.count("Week of") == 8


@tc("TC-I217-01-5")
@pytest.mark.parametrize("count, a, b, says", [
    (19, (500, 500), (0, 0), "19 days: too few to choose by."),
    (20, (1000, -900), (0, 0), "₹50 a day more than Improved, and that difference swings by about ₹975 from day to "
                               "day: it can still be luck."),
    (20, (1000, 900), (0, 0), "That is more than luck usually makes, but it is no promise"),
    (20, (10, -10), (0, 0), "They made the same in total."),
    (20, (5, 5), (5, 5), "They made the same in total.")])
def test_what_can_still_be_luck(sessions, count, a, b, says):  # noqa: F811
    one, two = begin(sessions, "Usual"), begin(sessions, "Improved")
    for n, day in enumerate(weekdays(count)):
        keep(sessions, one, day, a[n % 2])
        keep(sessions, two, day, b[n % 2])
    text = page(sessions)[2]
    assert says in text and "No order was placed." in text and "Real orders can be filled worse" in text
    assert ("too few" in text) == (count < results_page.FEW)


@tc("TC-I217-01-6")
def test_when_there_is_little_to_show(sessions):  # noqa: F811
    assert "There is no finished day yet." in page(sessions)[2]
    one = begin(sessions, "Same")
    assert "There is no finished day yet." in page(sessions)[2]
    keep(sessions, one, MONDAY, 100, left_out="in doubt")
    status, body, text = page(sessions)
    assert status == 200 and "It has no finished day that counts." in text and "in doubt" in text
    two, later = begin(sessions, "Same"), begin(sessions, "Same", at("09:00", date(2026, 2, 3)))
    keep(sessions, later, date(2026, 2, 3), 50)
    text = page(sessions, one, later)[2]
    assert "There is no day on which all of these ran and that counts." in text
    assert "Same (2 Feb)" in text and "Same (3 Feb)" in text
    keep(sessions, two, MONDAY, 70)
    text = page(sessions, one, two)[2]
    assert f"(2 Feb, no. {one})" in text and f"(2 Feb, no. {two})" in text
    sessions.stop(two, at=at("10:00", date(2026, 2, 3)))
    assert "stopped" in page(sessions, two)[2]
    assert page(sessions, 99)[0] == 404 and page(sessions, "x")[0] == 404
    for asked in ("²", "9" * 30, "-1", ""):
        assert results_page.body(sessions, [asked], TODAY)[0] == 404


@tc("TC-I217-01-6")
def test_a_session_that_just_started_does_not_hide_the_others(sessions):  # noqa: F811
    one = begin(sessions, "Usual")
    keep(sessions, one, MONDAY, 100)
    begin(sessions, "New")
    assert "1 finished day that counts," in page(sessions)[2] and "New" not in page(sessions)[2]


@tc("TC-I217-01-1", "TC-I217-01-6")
def test_over_the_web(w, sessions):  # noqa: F811
    phone = w.browser(A)
    assert phone.get("/results", follow_redirects=False).status_code == 303
    w.enrol(phone)
    one, two = begin(sessions, "Usual"), begin(sessions, "Improved")
    for number in (one, two):
        keep(sessions, number, MONDAY, number)
    page = phone.get(f"/results?s={one}&s={two}")
    assert page.status_code == 200 and page.text.count("<h1") == 1 and "style=" not in page.text
    assert page.text.count("shown</span>") == 2 and phone.get("/results?s=99").status_code == 404


@tc("TC-I219-01-1")
def test_a_day_it_was_started_in_counts_on_neither_page(sessions, url):  # noqa: F811
    from optiondesk.backtest.runs import Runs
    from optiondesk.web import paper_page
    runs, one = Runs(url), begin(sessions, "Late", at("10:00", MONDAY))
    runs.create_schema()
    keep(sessions, one, MONDAY, -4000, runner.STARTED_LATE)
    keep(sessions, one, date(2026, 2, 3), 100)
    body = paper_page.body(None, runs, sessions, lambda: at("18:00", date(2026, 2, 3)), {"id": str(one)})[1]
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).replace("\u2060", "").split())
    assert "+₹100.00 after charges on 1 finished day; 1 left out, see there." in text
    assert "Mon 2 Feb started during the day, does not count −₹4,000.00" in text
    assert figures(page(sessions)[1])[0]["Result"] == "+₹100"
