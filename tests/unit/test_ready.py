"""What paper trading still lacks for the next trading day (PBI #224). The week of 19 to 23 Jan 2026; the 26th is a
holiday."""
import html
import importlib.util
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from optiondesk import events
from optiondesk.paper.sessions import Seen
from optiondesk.web import ready
from tests.price_files import any_day
from tests.unit.test_backtest_engine import DAY
from tests.unit.test_paper import BUILD, at, sessions  # noqa: F401  (fixture)
from tests.unit.test_paper_page import Here, here, store  # noqa: F401  (fixtures)
from tests.unit.test_sign_in import url  # noqa: F401  (fixture)

pytestmark = pytest.mark.req("MON-10")
tc = pytest.mark.tc
FRIDAY, TUESDAY = date(2026, 1, 23), date(2026, 1, 27)
FILTERS = {"max_gap_pct": 0.6, "vix_jump_pct": 10.0}


def begin(sessions, name="Usual", **spec):  # noqa: F811
    return sessions.start(name, any_day(day_stop=5_000.0, **spec), at=at("08:00"), **BUILD)


def told(store, sessions, now: datetime, key=(), seen=()) -> str:  # noqa: F811
    key = (now, now) if key == () else key
    seen = Seen("live", now, now, now, now) if seen == () else seen
    body = ready.body(store, sessions.all(), seen, key, now)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


@tc("TC-I224-01-1")
def test_the_closing_prices_before_it(sessions, store):  # noqa: F811
    begin(sessions, **FILTERS)
    text = told(store, sessions, at("11:00", date(2026, 1, 24)))  # a Saturday, and Monday is a holiday
    assert text.startswith("Not ready for Tue 27 Jan yet The closing prices of Fri 23 Jan are "
                           "missing: India VIX and NIFTY.")
    assert ("Without them Usual will sell nothing on Tue 27 Jan. To bring them in, open Terminal on "
            "the Mac and run: bash") in text
    assert "send-prices.command" in text and text.count("run: bash") == 1
    text = told(store, sessions, at("16:00", FRIDAY))
    assert "They are checked within an hour after the close; look again then." in text and "run: bash" not in text
    assert "no stored prices on this server" in told(None, sessions, at("16:00", FRIDAY))


@tc("TC-I224-01-2")
@pytest.mark.parametrize("key, says", [
    (None, "The live prices are not switched on. While the market is closed, open Terminal on the Mac and run: bash "
           "~/Trading/optiondesk/deploy/forward-prices.command"),
    ((60, None), "The live prices never came since they were switched on 60 minutes ago."),
    ((9999, 11), "The live prices last came 11 minutes ago."), ((9999, 180), "last came 3 hours ago."),
    ((9999, 4000), "last came 2 days ago."), ((9999, 9), "")])
def test_the_live_prices(sessions, store, key, says):  # noqa: F811
    begin(sessions)
    now = at("11:00", date(2026, 1, 24))
    made = key and (now - timedelta(minutes=key[0]), key[1] and now - timedelta(minutes=key[1]))
    text = told(store, sessions, now, made)
    assert says in text and ("live prices" in text) == bool(says)
    assert ("Everything is there." in text) == (not says)


@tc("TC-I224-01-3")
def test_sessions_and_event_days(sessions, store, monkeypatch):  # noqa: F811
    now = at("11:00", date(2026, 1, 24))
    assert "No session runs. Start one on the page Paper, before 09:20 IST on that day." in told(store, sessions, now)
    begin(sessions, "A <b>", skip_events=True)
    begin(sessions, "B")
    assert "will sell nothing" not in told(store, sessions, now)
    monkeypatch.setattr(events, "on", lambda day: [events.Event("budget", "Union Budget", "")])
    text = told(store, sessions, now)
    assert text.startswith("Ready for Tue 27 Jan Everything is there. B sells at 09:20 IST, if")
    assert "Event day, Union Budget: A <b> will sell nothing, as set." in text and "A <b> sells" not in text

    def ended(day):
        raise events.NotCovered
    monkeypatch.setattr(events, "on", ended)
    assert "The list of event days ends before Tue 27 Jan: A <b> will sell nothing. Tell Claude." in told(
        store, sessions, now) and told(store, sessions, now).startswith("Not ready")
    monkeypatch.setattr(events, "on", lambda day: [events.Event("budget", "Union Budget", "")])
    sessions.stop(2, at=now)
    assert told(store, sessions, now) == ("Nothing is sold on Tue 27 Jan Event day, Union Budget: A <b> will sell "
                                          "nothing, as set.")
    sessions.stop(1, at=now)
    assert "will sell nothing" not in told(store, sessions, now)


@tc("TC-I224-01-4")
def test_everything_is_there(sessions, store):  # noqa: F811
    begin(sessions, entry_time=at("09:50").time())
    begin(sessions, "Improved")
    text = told(store, sessions, at("20:00", date(2026, 1, 25)))
    assert text == ("Ready for Tue 27 Jan Everything is there. Improved sells at 09:20, Usual sells at 09:50 IST, if "
                    "the day filters allow it. The day's prices start at 09:15.")


@tc("TC-I224-01-4")
def test_never_ready_when_nothing_could_be_sold(sessions, store):  # noqa: F811
    begin(sessions)
    now = at("20:00", date(2026, 1, 25))
    for seen in (None, Seen("live", now, now, None, now - timedelta(seconds=31))):
        text = told(store, sessions, now, seen=seen)
        assert text == ("Not ready for Tue 27 Jan yet Paper trading is not running on the server. Tell Claude.")
    sessions.fault(1, "broken")
    assert told(store, sessions, now) == "Not ready for Tue 27 Jan yet Usual cannot be worked out now. Tell Claude."
    sessions.fault(1, "")
    early, late = (at(t) for t in ("09:17", "09:18"))
    assert told(store, sessions, early, seen=Seen("live", early, early, None, early)).startswith("Ready for")
    assert "no price of today has come. See whether Algo Lab is logged in" in told(
        store, sessions, late, seen=Seen("live", late, late, None, late))
    assert "not switched on. After the close, open Terminal" in told(store, sessions, late, None)
    text = told(store, sessions, late, (early, late - timedelta(minutes=12)))
    assert "last came 12 minutes ago. The program keeps trying, and when it is back it sends what it missed" in text


@tc("TC-I224-01-3")
def test_no_closing_prices_are_asked_for_when_nobody_sells(sessions, store, monkeypatch):  # noqa: F811
    begin(sessions, skip_events=True, **FILTERS)
    monkeypatch.setattr(events, "on", lambda day: [events.Event("budget", "Union Budget", "")])
    assert told(store, sessions, at("11:00", date(2026, 1, 24))).startswith("Nothing is sold on Tue 27 Jan")


@tc("TC-I224-01-1")
def test_only_the_session_that_needs_them_is_named(sessions, store):  # noqa: F811
    begin(sessions, "Gap", max_gap_pct=0.8)
    begin(sessions, "Plain")
    text = told(store, sessions, at("11:00", date(2026, 1, 24)))
    assert "are missing: NIFTY. Without them Gap will sell nothing on Tue 27 Jan." in text and "Plain" not in text


@tc("TC-I224-01-5")
def test_when_it_is_shown(sessions, store):  # noqa: F811
    begin(sessions)
    assert "Thu 22 Jan" in told(store, sessions, at("09:19"))
    assert told(store, sessions, at("09:20")) == "" == told(store, sessions, at("15:29"))
    assert "Fri 23 Jan" in told(store, sessions, at("15:45"))
    again = Seen("replay 2026-01-22 09:10 x1", at("08:00"), at("09:10"), None, at("08:00"))
    assert told(store, sessions, at("20:00"), seen=again) == ""
    assert "The calendar of trading days ends." in told(store, sessions, at("11:00", date(2031, 1, 4)))


@tc("TC-I224-01-1", "TC-I224-01-5")
def test_it_is_on_the_page(here):  # noqa: F811
    here.go(at("20:00"))
    assert "Not ready for Fri 23 Jan yet" in here.page()[2]


@tc("TC-I224-01-2")
def test_the_sender_is_heard_every_minute_whatever_there_is_to_send(tmp_path):
    path = Path(__file__).parents[2] / "deploy/forward/forward_prices.py"
    spec = importlib.util.spec_from_file_location("forward_prices", path)
    sender = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sender)

    class Server:
        asked = 0

        def ask(self, minute=None, body=None):
            self.asked += 1
            return ""

    server, state, night = Server(), {}, at("02:00", date(2026, 1, 24))
    for n in range(10):
        assert sender.step(server, tmp_path, state, night + timedelta(minutes=n)) == sender.BUSY
    assert server.asked == 10
    (tmp_path / str(DAY)).mkdir()  # the market's day, and nothing to send yet or any more
    for n in range(0, 600, 3):
        sender.step(server, tmp_path, state, at("15:50") + timedelta(seconds=n))
    assert 20 <= server.asked <= 24
