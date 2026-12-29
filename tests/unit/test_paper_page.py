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
        return status, body, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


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
    assert "Thu 22 Jan 2026: −₹" in text and "Open options count at their last price." in text
    assert "Sold now Option Sold at ₹ Now ₹ Stop ₹ Call 99.75 100.00 129.70 Put 99.75 100.00 129.70" in text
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
    assert "The backtest of this day makes the same trades." in text and "as the backtest" in text
    assert "after charges on 1 traded day." in text and "done for the day" in here.page()[2]
    here.go(at("08:00", NEXT))
    assert "Fri 23 Jan 2026 It sells at 09:20. Nothing has happened yet." in here.page(id=number)[2]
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
    assert f"{total} 2 paper sessions together, after charges." in text and text.count("PAPER") == 3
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
    assert "₹0.00 after charges on 0 traded days; 1 with missing prices left out." in text and "does not count" in text


def test_what_went_wrong_is_on_the_page(here):
    number = start(here.sessions, at("09:05"))
    here.go(at("15:30"))
    here.sessions.compare(number, DAY, "other -12345")
    text = here.page(id=number)[2]
    assert "The backtest of this day makes other trades: −₹123.45 after charges." in text and "backtest differs" in text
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
    assert "Paper trading is not running" in phone.get("/paper").text and phone.get("/api/paper").json() == {"seen": ""}
    assert 'href="/paper"' in phone.get("/").text and phone.get("/paper?id=5").status_code == 404
    answer = phone.post("/api/paper", json={"name": "x", "settings": {"day_stop": 4000}})
    assert answer.status_code == 400 and "not running" in answer.json()["error"]
    assert phone.post("/api/paper", json={}).status_code == 400
    assert phone.post("/api/paper/stop", json={"id": "5"}).json() == {"error": "There is no such session."}
    assert phone.post("/api/paper/resume", json={"id": "5"}).status_code == 404
    assert w.browser(A, origin="https://elsewhere.example").post("/api/paper", json={"name": "x"}).status_code == 403
