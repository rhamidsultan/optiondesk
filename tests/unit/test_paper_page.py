"""The pages of the paper sessions (PBI P-03, #90; P-21, #110)."""
import html
import json
import re
from datetime import date, datetime

import pytest

from optiondesk.backtest.runs import Runs
from optiondesk.paper import runner
from optiondesk.paper.sessions import Refused, Seen
from optiondesk.web import paper_page, runs_page
from tests.price_files import any_day
from tests.unit.test_backtest_engine import DAY, prices
from tests.unit.test_paper import BUILD, Hand, at, sessions, start, store  # noqa: F401  (fixtures)
from tests.unit.test_sign_in import A, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("PAP-01", "PAP-06")
tc = pytest.mark.tc
NEXT = date(2026, 1, 23)


class Here:
    """The pages at a time of the market, with a runner that keeps up."""

    def __init__(self, sessions, store, url) -> None:  # noqa: F811
        self.sessions, self.store, self.runs, self.feed = sessions, store, Runs(url), Hand(at("09:10"))
        self.runs.create_schema()

    def go(self, moment: datetime, known: bool = True) -> None:
        self.feed.time, self.feed.known = moment, known
        runner.look(self.sessions, self.store, self.feed)
        self.sessions.look(Seen("live", at("08:00"), self.feed.now(), self.feed.until(), moment))

    def page(self, **query) -> tuple[int, str, str]:
        status, body = paper_page.body(self.store, self.runs, self.sessions, self.feed.now,
                                       {k: str(v) for k, v in query.items()})
        return status, body, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).replace("\u2060", "").split())


@pytest.fixture
def here(sessions, store, url) -> Here:  # noqa: F811
    return Here(sessions, store, url)


@tc("TC-P-03-4")
def test_a_session_through_its_day(here):
    number = start(here.sessions, at("09:05"), "Morning <b>")
    here.go(at("09:10"))
    status, body, text = here.page(id=number)
    assert status == 200 and "PAPER Morning <b>" in text and "<b>" not in body and "No order is placed." in text
    assert "It sells at 09:20. Nothing has happened yet." in text and body.count("data-act") == 1

    here.go(at("09:30"))
    text = here.page(id=number)[2]
    assert "PAPER Thu 22 Jan 2026: −₹" in text
    assert "What is still sold counts as if it were bought back now, charges included." in text
    kept = here.sessions.day(number, DAY).day
    before = f"−₹{abs(kept.net + kept.charges) / 100:.2f} before ₹{kept.charges / 100:.2f} of charges"
    assert before in text  # not the premium that came in
    each = "23,500 now ₹100.00 −₹16.25 sold at ₹99.75 29.70 below its stop at ₹129.70"
    assert f"Sold now CALL {each} PUT {each}" in text
    assert "23,500 straddle, 1 lot of 65, expires Tue 27 Jan 2026." in text
    assert "Prices until 09:30 IST, Thu 22 Jan." in text
    assert "Close the call Close the put Close both" in text and "09:20 Sold the call 99.75" in text

    here.go(at("10:05"))
    text = here.page(id=number)[2]
    assert "Close the put Closed at" in text and "Close both" not in text and "Call 99.75" not in text
    assert "has sold the 23,500 put" in here.page()[2]

    here.go(at("15:30"))
    status, body, text = here.page(id=number)
    assert "Sold now" not in text and body.count("data-act") == 1
    assert "The backtest of this day follows once its prices were checked." in text
    runner.compare(here.sessions, here.store)
    text = here.page(id=number)[2]
    assert "on the checked prices, makes the same trades. That shows that no price changed" in text
    assert "as the backtest" in text
    assert "after charges on 1 finished day." in text and "done for the day" in here.page()[2]
    assert 'href="/results"' in here.page()[1]
    here.go(at("08:00", NEXT))
    assert "Fri 23 Jan 2026 No order is placed. It sells at 09:20. Nothing has happened yet." in here.page(id=number)[2]
    assert "Bought back the put exit time" in here.page(id=number, date=DAY)[2]
    assert here.page(id=number, date="2026-01-21")[2].count("It has nothing for Wed 21 Jan 2026.") == 1


@tc("TC-P-06-1")
def test_what_is_said_about_the_prices(here):
    assert "Paper trading is not running on the server." in here.page()[2]
    here.go(at("11:00"), known=False)
    assert "There are no prices of today." in here.page()[2]
    here.go(at("11:00"))
    assert "Prices until 11:00 IST" in here.page()[2] and "have stopped" not in here.page()[2]
    here.sessions.look(Seen("live", at("08:00"), at("11:04"), at("11:00"), at("11:04")))
    here.feed.time = at("11:04")
    assert "The prices have stopped. Prices until 11:00 IST" in here.page()[2]
    here.feed.time = at("11:05")  # the runner has not looked for a minute
    assert "Paper trading is not running" in here.page()[2]
    here.sessions.look(Seen("live", at("08:00"), at("18:00"), at("15:45"), at("18:00")))
    here.feed.time = at("18:00")
    assert "have stopped" not in here.page()[2]
    here.sessions.look(Seen(f"replay {DAY} 09:10 x1", at("18:00"), at("09:10"), at("09:10"), at("18:00")))
    assert "A stored day is shown again." in here.page()[2] and "Nothing of it happens today." in here.page()[2]


@tc("TC-P-21-2")
def test_the_day_of_all_sessions_together(here):
    one, two = start(here.sessions, at("09:05"), "One"), start(here.sessions, at("09:05"), "Two", lots=2)
    late = start(here.sessions, at("09:05"), "Fri", entry_time=at("15:00").time(), last_entry_time=at("15:10").time())
    here.go(at("10:31"))
    nets = [here.sessions.day(n, DAY).day.net for n in (one, two)]
    text = here.page()[2]
    total = f"{abs(sum(nets)) / 100:,.2f}"
    assert f"{total} 2 paper sessions together, after charges." in text and text.count("PAPER") == 4
    assert "sells at 15:00" in text
    here.sessions.stop(late, at=at("10:32"))
    here.go(at("10:40"))
    assert re.search(r"Stopped PAPER Fri sold nothing: stopped by you before the entry time", here.page()[2])


@tc("TC-P-06-1")
def test_a_day_that_does_not_count(sessions, tmp_path, url):  # noqa: F811
    here = Here(sessions, prices(tmp_path, but="clock NOT BETWEEN '11:00' AND '11:07'"), url)
    number = start(sessions, at("09:05"))
    here.go(at("15:30"))
    text = here.page(id=number)[2]
    assert "This day does not count: for 8 minutes an option it had sold had no price" in text
    assert "₹0.00 after charges on 0 finished days; 1 left out, see there." in text and "does not count" in text


@tc("TC-P-06-3")
def test_the_mark_changes_when_prices_stop_and_when_the_runner_is_gone(here):
    marks = []

    def mark(now: datetime | None = None) -> str:
        here.feed.time = now or here.feed.time
        marks.append(paper_page.state(here.sessions, here.feed.now)["seen"])
        assert f'data-seen="{marks[-1]}"' in here.page()[1]
        return marks[-1]

    number = start(here.sessions, at("09:05"), exit_time=at("15:25").time())
    mark()
    here.go(at("09:30"))
    assert mark() != marks[-2] and mark(at("09:30:20")) == marks[-2]
    here.sessions.look(Seen("live", at("08:00"), at("15:20"), at("15:10"), at("15:20")))
    assert mark(at("15:20")).startswith("stopped ")  # after the usual exit time too, because both are still sold
    assert "The prices have stopped." in here.page(id=number)[2]
    assert mark(at("15:20:31")).startswith("gone ")


@tc("TC-P-03-5")
def test_an_order_that_waits_is_shown(here):
    number = start(here.sessions, at("09:05"))
    here.go(at("09:40:10"))
    here.sessions.close(number, ["CE"], at=at("09:40:30"))
    status, body, text = here.page(id=number)
    assert "You asked at 09:40 to close the call. It is done at the next minute's price." in text
    assert 'data-rights="CE"' not in body and 'data-rights="CE PE"' not in body and 'data-rights="PE"' in body
    here.sessions.stop(number, at=at("09:40:40"))
    assert "You asked at 09:40 to close the put." in here.page(id=number)[2]
    here.go(at("09:42"))
    assert "You asked" not in here.page(id=number)[2] and "Paper: 09:41 bought back" in here.page(id=number)[1]


def test_what_the_backtest_leaves_out_and_a_day_without_trades(here):
    number = start(here.sessions, at("09:05"))
    here.go(at("15:30"))
    here.sessions.compare(number, DAY, "left the index does not look right at <b>", "p")
    status, body, text = here.page(id=number)
    assert "The backtest leaves this day out: the index does not look right at <b>." in text and "<b>" not in body
    assert "does not count" in text and "₹0.00 after charges on 0 finished days; 1 left out" in text


@tc("TC-P-06-4")
def test_before_the_entry_it_says_what_is_missing(here):
    start(here.sessions, at("08:00"), max_gap_pct=0.6, vix_jump_pct=10.0)
    here.go(at("08:30"))
    says = "The closing prices of the trading day before are not here or not checked: NIFTY and India VIX. Without"
    assert says in here.page()[2] and says in here.page(id=1)[2]
    here.go(at("09:30"))
    assert says not in here.page()[2]
    plain = start(here.sessions, at("08:00"), "Other")
    here.sessions.look(Seen("live", at("08:00"), at("08:30"), None, at("08:30")))
    assert says not in here.page(id=plain)[2]


def test_it_warns_before_the_calendar_of_events_ends():
    assert paper_page._calendar_ends(date(2027, 2, 28)) == ""
    assert "ends on Wed 31 Mar 2027" in paper_page._calendar_ends(date(2027, 3, 1))


def test_what_does_not_count_is_not_in_the_sum(here):
    for name in ("One", "Two", "Three"):
        start(here.sessions, at("09:05"), name)
    here.go(at("10:00"))
    net = here.sessions.day(1, DAY).day.net
    here.sessions.fault(1, "broken")
    with here.sessions._tx() as cur:
        cur.execute("UPDATE paper_days SET left_out = 'a reason' WHERE session_id = 2")
    text = here.page()[2]
    assert f"₹{abs(net) / 100:.2f} 1 paper session together, after charges; 2 left out, see there." in text
    assert "; does not count" in text


def test_what_went_wrong_is_on_the_page(here):
    number = start(here.sessions, at("09:05"))
    here.go(at("15:30"))
    here.sessions.compare(number, DAY, "other -12345", "p")
    text = here.page(id=number)[2]
    assert "makes other trades: −₹123.45 after charges." in text and "backtest differs" in text
    here.sessions.fault(number, "RuntimeError: <broken>")
    status, body, text = here.page(id=number)
    assert "This session cannot be worked out now." in text and "RuntimeError: <broken>" in text
    assert "<broken>" not in body
    assert "could not be worked out" in here.page()[2]


@pytest.mark.parametrize("query, status, says", [
    ({"id": "99"}, 404, "There is no such session."), ({"id": "x"}, 404, "There is no such session."),
    ({"id": "1", "date": "soon"}, 400, "That is not a day."), ({"run": "77"}, 200, "New paper session")])
def test_pages_that_are_not_there(here, query, status, says):
    start(here.sessions, at("09:05"))
    found = here.page(**query)
    assert found[0] == status and says in found[2]


@tc("TC-B-03-1", "TC-P-03-4")
def test_starting_one(here):
    good = json.loads(any_day(day_stop=4_000.0).text())
    del good["strategy"], good["underlying"]

    def ask(name="Straddle", **changes) -> int:
        return paper_page.start(here.store, here.sessions, here.feed.now, {"name": name, "settings": good | changes},
                                *BUILD.values())

    with pytest.raises(Refused, match="not running"):
        ask()
    here.go(at("09:07:30"))
    number = ask(" Straddle ")
    session = here.sessions.get(number)
    assert (session.name, session.spec, session.started_at) == ("Straddle", any_day(day_stop=4_000.0), at("09:07:30"))
    for changes, says in (({"day_stop": 0}, "A leg stop and a day loss limit are required for paper and live."),
                          ({"lots": 6}, r"“Lots per leg” \(6\) must not be more than 5"), ({"name": ""}, "a name"),
                          ({"name": "x" * 41}, "a name"), ({"name": "a\nb"}, "a name"),
                          ({"nothing": 1}, "no such setting"),
                          ({"underlying": "SENSEX"}, "not settings"), ({"strategy": "x"}, "not settings")):
        with pytest.raises(Refused, match=says):
            ask(**changes)
    assert len(here.sessions.all()) == 1


@tc("TC-P-03-5")
def test_closing_and_stopping(here):
    number = start(here.sessions, at("09:05"))
    here.go(at("09:40:20"))

    def act(what, **data) -> None:
        paper_page.act(here.store, here.sessions, here.feed.now, what, {"id": str(number)} | data)

    act("close", rights="CE")
    here.go(at("09:42"))
    text = here.page(id=number)[2]
    assert "09:41 Bought back the call you closed it 100.25" in text and "Close the put" in text
    for data in ({"rights": "XX"}, {"rights": ""}, {}, {"rights": 5}):
        with pytest.raises(Refused, match="Choose"):
            act("close", **data)
    act("stop")
    here.go(at("09:44"))
    text = here.page(id=number)[2]
    assert "You stopped it on Thu 22 Jan 2026, 09:42 IST." in text and "Stop this session" not in text
    with pytest.raises(Refused, match="stopped already"):
        act("stop")
    with pytest.raises(Refused, match="no such session"):
        act("stop", id="99")


def test_from_a_backtest_to_paper(here):
    for loss, says in ((4_000.0, "Trade these settings on paper"), (0.0, "for research only: they have no day loss")):
        number = here.runs.ask(any_day(day_stop=loss, reentries=3), DAY, DAY, prices="p", version="1", commit="c")
        here.runs.take()
        here.runs.end(number, "done", "0 of 0")
        assert says in runs_page.body(here.store, here.runs, str(number))[1]
        body = here.page(run=number)[1]
        assert re.search(r'id="reentries"[^>]* value="3"', body) and f'href="/runs?id={number}"' in body
        assert body.count('id="day_stop"') == 1 and ('value="4000"' in body) == (loss > 0)


def test_paper_over_the_web(w):  # noqa: F811
    from optiondesk.paper.sessions import Sessions

    phone = w.browser(A)
    Sessions(w.url).create_schema()
    Runs(w.url).create_schema()
    assert phone.get("/paper").status_code == 303 and phone.get("/api/paper").status_code == 401
    assert phone.post("/api/paper", json={"name": "x"}).status_code == 401
    w.enrol(phone)
    assert "Paper trading is not running" in phone.get("/paper").text
    assert phone.get("/api/paper").json()["seen"].startswith("gone ")
    assert 'href="/paper"' in phone.get("/").text and phone.get("/paper?id=5").status_code == 404
    answer = phone.post("/api/paper", json={"name": "x", "settings": {"day_stop": 4000}})
    assert answer.status_code == 400 and "not running" in answer.json()["error"]
    assert phone.post("/api/paper", json={}).status_code == 400
    assert phone.post("/api/paper/stop", json={"id": "5"}).json() == {"error": "There is no such session."}
    assert phone.post("/api/paper/resume", json={"id": "5"}).status_code == 404
    assert w.browser(A, origin="https://elsewhere.example").post("/api/paper", json={"name": "x"}).status_code == 403


@tc("TC-P-05-4", "TC-P-06-2")
def test_a_day_that_was_not_paper_minute_by_minute_says_so(sessions, tmp_path, url):  # noqa: F811
    here = Here(sessions, prices(tmp_path), url)
    number = start(sessions, at("08:00"))
    here.go(at("08:00", NEXT))  # nothing ran on the 22nd
    text = here.page(id=number, date=DAY)[2]
    assert "Worked out afterwards, on " in text and "nothing ran." in text
    runner.compare(sessions, here.store)
    assert "as the backtest, worked out afterwards" in here.page(id=number)[2]


def test_a_price_that_came_late_is_told(sessions, tmp_path, url):  # noqa: F811
    from tests.price_files import fill
    here = Here(sessions, prices(tmp_path), url)
    number = start(sessions, at("08:00"), vix_min=10.0)
    here.go(at("09:22"))
    assert "India VIX is not known. It tries again for a few minutes." in here.page(id=number)[2]
    fill(here.store, DAY, underlying="INDIAVIX", price="13")
    here.go(at("09:24"))
    here.go(at("09:25"))
    text = here.page(id=number)[2]
    assert "only at 09:24 could it be worked out that it sold at 09:20, which no real order could have done." in text
    assert "This day does not count: a price it needed came late" in text


def test_a_day_shown_again_does_not_count(here):
    number = start(here.sessions, at("08:00"))
    here.feed.name = f"replay {DAY} 09:10 x1"
    here.go(at("15:30"))
    text = here.page(id=number)[2]
    assert "a stored day, shown again: it does not count" in text and "shown again −₹" in text.replace("+", "−")
    assert "₹0.00 after charges on 0 finished days; 1 left out" in text


def test_what_a_screen_reader_is_told(here):
    number = start(here.sessions, at("08:00"))
    here.go(at("09:30"))
    assert 'data-news="Paper: 09:20 sold the put at 99.75"' in here.page(id=number)[1]
    here.sessions.look(Seen("live", at("08:00"), at("09:40"), at("09:30"), at("09:40")))
    here.feed.time = at("09:40")
    assert 'data-news="The prices have stopped. Paper: 09:20 sold' in here.page(id=number)[1]
    assert 'data-news="The prices have stopped. Paper: 09:20 sold' in here.page()[1]
