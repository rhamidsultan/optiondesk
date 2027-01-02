"""Messages to the owner and the health of each part (#229). Telegram is a made-up one; no message leaves."""
import html
import io
import json
import logging
import re
import urllib.error
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from optiondesk.alerts import admin, health, telegram, watch
from optiondesk.alerts.store import CRITICAL, INFO, WARNING, Alerts, Event
from optiondesk.alerts.telegram import Chat, TelegramError
from optiondesk.alerts.worker import Worker
from optiondesk.backtest.engine import LEFT
from optiondesk.backtest.session import DAY_STOP
from optiondesk.backups import Backups, State
from optiondesk.beats import Beats
from optiondesk.paper import runner
from optiondesk.paper.admin import FeedKey
from optiondesk.paper.sessions import Seen
from optiondesk.web import alerts_page
from tests.unit.test_backtest_engine import DAY
from tests.unit.test_paper import Hand, at, sessions, start, store  # noqa: F401  (fixtures)
from tests.unit.test_sign_in import A, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("MON-01", "MON-02", "MON-03", "MON-04")
tc = pytest.mark.tc
TOKEN = "123456789:" + "A" * 35
OWNER = 4711
PING = "https://hc-ping.com/" + "a" * 8 + "-1111-2222-3333-" + "b" * 12


class Phone:
    """Telegram, with what arrived and the taps that wait."""

    def __init__(self) -> None:
        self.got, self.taps, self.down = [], [], ""

    def __call__(self, token, what, data):
        assert token == TOKEN
        if self.down:
            raise TelegramError(self.down)
        if what == "sendMessage":
            assert data["chat_id"] == OWNER
            self.got.append((data["text"], "reply_markup" in data))
        if what == "getUpdates":
            return [t for t in self.taps if t["update_id"] >= data["offset"]]

    def tap(self, number, who=OWNER):
        self.taps.append({"update_id": len(self.taps) + 1, "callback_query": {
            "id": "1", "from": {"id": who}, "data": f"seen:{number}"}})


@pytest.fixture
def work(sessions, store, url, tmp_path_factory) -> Worker:  # noqa: F811
    folder, pings = tmp_path_factory.mktemp("keys"), []
    out = Worker(sessions, Alerts(url), Beats(url), FeedKey(url), Backups(url), store, folder, "STAGING", Phone(),
                 pings.append)
    for keeper in (out.alerts, out.beats, out.key):
        keeper.create_schema()
    out.pings = pings
    fine = datetime(2100, 1, 1, tzinfo=UTC)
    out.backups = SimpleNamespace(state=lambda: State(fine, fine, fine))
    connect(out)
    return out


def connect(work):
    (work.folder / "telegram.json").write_text(json.dumps({"token": TOKEN, "chat": OWNER, "name": "my_bot"}))


def run(work, moment: datetime, seen: datetime | None = None, until: datetime | None = None) -> list[str]:
    """Paper trading works the day out up to this moment, and the alerts look."""
    runner.look(work.sessions, work.store, Hand(moment))
    work.sessions.look(Seen("live", at("08:00"), moment, until or moment, seen or moment))
    before = len(work.ask.got)
    work.once(moment)
    return [text for text, _ in work.ask.got[before:]]


@tc("TC-I229-01-2")
def test_the_day_of_a_session_in_messages(work):
    start(work.sessions, at("09:05"), "Usual")
    assert run(work, at("09:21")) == ["STAGING · Usual, 09:20 IST\nSold the 23,500 call at ₹99.75\nSold the 23,500 put "
                                      f"at ₹99.75\nDay so far: {net(work)} after charges."]
    assert run(work, at("09:22")) == []  # once
    assert run(work, at("10:01"))[0].startswith("STAGING · Usual, 10:00 IST\n"
                                                "Bought back the 23,500 call (stopped) at ₹135.50")
    assert "Sold the 23,500 call again at ₹89.75" in run(work, at("10:31"))[0]
    last = run(work, at("15:16"))
    assert len(last) == 2 and "Bought back the 23,500 put (square-off) at ₹60.25" in last[0]
    assert last[1] == "STAGING · Usual, Thu 22 Jan\nDone: +₹34.58 after charges."
    again = replace(work, after=0, asked=None)  # the same database, a program that was started again
    assert run(again, at("15:20")) == []


def net(work) -> str:
    return watch.signed_text(work.sessions.day(1, DAY).day.net)


@tc("TC-I229-01-2")
def test_old_trades_and_replays_are_no_news(work):
    start(work.sessions, at("09:05"), "Usual")
    assert run(work, at("09:31")) == []  # the alerts were away when it sold
    replay = Seen("replay 2026-01-22 09:10 x1", at("09:00"), at("09:30"), None, at("09:00"))
    assert watch.look(None, [], replay, None, at("09:30")) == [] and watch.trouble([], replay, at("09:30")) is None


@tc("TC-I229-01-2")
def test_the_end_of_a_day_in_words(work):
    start(work.sessions, at("09:05"), "Usual")
    runner.look(work.sessions, work.store, Hand(at("15:30")))
    session, kept = work.sessions.get(1), work.sessions.day(1, DAY)
    trades = (*kept.day.trades[:-1], replace(kept.day.trades[-1], reason=DAY_STOP))
    stopped = watch._day(session, replace(kept, day=replace(kept.day, trades=trades, net=-250_000)), at("15:30"))[0]
    assert stopped.level == WARNING and stopped.text == "Done: −₹2,500.00 after charges. It reached its loss limit."
    no = replace(kept.day, state=LEFT, reason="India VIX 26 is above 25", trades=())
    left = watch._day(session, replace(kept, day=no), at("15:30"))
    assert left[0].text == "Sold nothing: India VIX 26 is above 25." and left[0].level == INFO
    assert "does not count: in doubt" in watch._day(session, replace(kept, left_out="in doubt"), at("15:30"))[0].text
    assert watch._day(session, replace(kept, over=False), at("15:30")) == []


@tc("TC-I229-01-3")
def test_what_goes_wrong_while_the_market_is_open(work):
    assert run(work, at("11:00"), seen=at("10:50")) == []  # no session: nobody waits for it
    start(work.sessions, at("09:05"), "Usual")
    assert run(work, at("09:17"), seen=at("09:00")) == []  # the prices are only beginning
    got = run(work, at("12:01"), seen=at("11:59"))
    assert got == ["⚠️ STAGING · Paper trading has stopped\nThe program on the server does not answer. No stop is "
                   "watched until it is back; then it makes up for the time in between."]
    assert work.ask.got[-1][1]  # with a button
    assert run(work, at("12:05"), seen=at("11:59")) == []  # the same time
    assert run(work, at("12:20")) == []
    assert run(work, at("12:23")) == ["STAGING · Over: Paper trading has stopped\nThis is of 12:20 IST."]
    assert "has stopped" in run(work, at("13:00"), seen=at("12:55"))[0]  # another time


@tc("TC-I229-01-3")
def test_prices_that_stop_are_told_once_and_when_they_are_back(work):
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("12:58"))
    told = ("⚠️ STAGING · The prices have stopped\nThe last ones are of {} IST. No stop can be seen until they are "
            "back. See whether Algo Lab is logged in and records.")
    assert run(work, at("13:08"), until=at("13:05")) == [told.format("13:05")]
    for minute in range(9, 30):  # a minute comes now and then
        assert run(work, at(f"13:{minute:02d}"), until=at(f"13:{minute - 3:02d}")) == []
    assert run(work, at("13:30")) == [] == run(work, at("13:32"), until=at("13:29"))  # good for a moment only
    assert run(work, at("13:33")) == []
    assert run(work, at("13:36")) == ["STAGING · Over: The prices have stopped\nThis is of 13:33 IST."]
    assert run(work, at("13:39"), until=at("13:36")) == [told.format("13:36")]  # a new one at once
    got = run(work, at("13:45"), seen=at("13:40"), until=at("13:36"))  # and then paper trading is gone as well
    assert len(got) == 1 and "Paper trading has stopped" in got[0]
    assert run(work, at("13:50"), seen=at("13:40"), until=at("13:36")) == []  # nobody says that the prices are back


@tc("TC-I229-01-3")
def test_good_minutes_before_paper_trading_went_away_do_not_count(work):
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("11:00"))
    run(work, at("11:04"), until=at("11:00"))  # the prices stop
    run(work, at("11:05"), until=at("11:04"))  # good for a moment
    run(work, at("11:09"), seen=at("11:05"), until=at("11:04"))  # paper trading is away
    got = run(work, at("11:10"))
    assert not [t for t in got if "Over: The prices" in t]


@tc("TC-I229-01-3")
def test_a_warning_that_comes_after_its_trouble_says_so(work):
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("11:00"))
    work.ask.down = "Telegram could not be reached"
    run(work, at("11:05"), seen=at("11:00"))
    run(work, at("11:10"))
    run(work, at("11:14"))
    work.ask.down = ""
    got = run(work, at("13:00"))
    assert len(got) == 1 and got[0].endswith("It was over at 11:10 IST.\nThis is of 11:05 IST.")


@tc("TC-I229-01-3")
def test_no_word_of_late_prices_once_the_day_is_over(work):
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("15:16"))  # all is bought back
    for minute in range(30, 45):
        assert run(work, at(f"15:{minute}"), until=at(f"15:{minute - 4}")) == []
    assert run(work, at("15:40"), seen=at("15:20")) == []


@tc("TC-I229-01-3")
def test_a_session_that_fails_twice_is_told_twice(work):
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("10:59"))
    for moment, fault, told in (("11:00", "RuntimeError: odd", True), ("11:02", "RuntimeError: other", False),
                                ("11:20", "", False), ("11:24", "", False),
                                ("13:00", "RuntimeError: odd", True)):
        work.sessions.fault(1, fault)
        work.sessions.look(Seen("live", at("08:00"), at(moment), at(moment), at(moment)))
        before = len(work.ask.got)
        work.once(at(moment))
        assert any("Usual cannot be worked out\nIt is tried again every minute. Tell Claude: RuntimeError: odd" in text
                   for text, _ in work.ask.got[before:]) is told


@tc("TC-I229-01-2")
def test_a_day_that_ends_late_is_told(work):
    """The prices stop at 14:00 and come after midnight."""
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("14:00"))
    runner.look(work.sessions, work.store, Hand(at("15:30")))
    late = at("00:30", date(2026, 1, 23))
    work.once(late)
    assert work.ask.got[-1][0].startswith("STAGING · Usual, Thu 22 Jan\nDone: ")
    work.once(late + timedelta(minutes=5))
    work.alerts.tidy(late + timedelta(days=200))
    work.once(at("09:00", date(2026, 1, 23)))  # found a day later: no news
    assert len([t for t, _ in work.ask.got if "Done" in t]) == 1
    assert len([t for t, _ in work.ask.got if "Done" in t]) == 1


@tc("TC-I229-01-5")
def test_a_tap_that_waited_counts(work):
    """Telegram refuses to answer an old tap; and after a quiet week it may number the taps from anywhere."""
    def grumpy(token, what, data):
        if what == "answerCallbackQuery":
            raise TelegramError("Telegram answered with error 400")
        return phone(token, what, data)
    phone, work.ask = work.ask, grumpy
    now = at("11:00")
    for number in (1, 2):
        work.alerts.note([Event(str(number), "trouble", CRITICAL, "Stop missing", "")], now)
    phone.tap(1)
    work.once(now)
    assert work.alerts.latest()[1].seen_at and work.after == 1
    work.once(now + timedelta(seconds=5))
    assert work.after == 0
    phone.taps.clear()
    phone.tap(2)
    work.once(now + timedelta(seconds=10))
    assert all(a.seen_at for a in work.alerts.latest())


@tc("TC-I229-01-7")
def test_a_bad_price_file_holds_nothing_back(work, monkeypatch):
    start(work.sessions, at("09:05"), "Usual")

    def broken(*_):
        raise ValueError("odd file")
    monkeypatch.setattr(watch, "find", broken)
    (work.folder / "watchdog.json").write_text(json.dumps({"url": PING}))
    got = run(work, at("08:30"))
    assert len(got) == 1 and "cannot be checked" in got[0] and work.pings == [PING] and work.beats.all()["alerts"]


@tc("TC-I229-01-6")
def test_a_warning_cannot_be_switched_off(work):
    work.alerts.mute("day", True)
    work.alerts.note([Event("a", "day", INFO, "A", ""), Event("b", "day", WARNING, "B", "")], at("15:16"))
    work.once(at("15:16"))
    assert [t for t, _ in work.ask.got] == ["⚠️ STAGING · B"]


@tc("TC-I229-01-7")
def test_an_old_fault_of_telegram_is_cleared(work):
    work.ask.down = "Telegram could not be reached"
    work.once(at("11:00"))
    assert work.alerts.channels()["telegram"].error
    work.ask.down = ""
    work.once(at("11:01"))
    channel = work.alerts.channels()["telegram"]
    assert channel.error == "" and channel.ok_at is None  # it answers; nothing has arrived
    phone = work.ask

    def blocked(token, what, data):
        if what == "sendMessage":
            raise TelegramError("you have blocked the bot", lasting=True)
        return phone(token, what, data)
    work.ask = blocked
    work.alerts.note([Event("a", "trouble", WARNING, "A", "")], at("11:02"))
    work.once(at("11:02"))
    work.once(at("11:02") + timedelta(seconds=2))  # not tried yet again
    assert work.alerts.channels()["telegram"].error == "you have blocked the bot"


@tc("TC-I229-01-4")
def test_whether_the_next_day_can_come(work):
    start(work.sessions, at("09:05"), "Usual")
    key = (at("08:00"), None)
    look = lambda moment: [e for e in watch.look(work.store, [(work.sessions.get(1), None)], Seen(  # noqa: E731
        "live", moment, moment, moment, moment), (key[0], moment) if key[1] else None, moment) if e.kind == "ready"]
    sunday, monday = date(2026, 1, 26), date(2026, 1, 27)  # a holiday, and the trading day after it
    assert look(at("18:59", sunday)) == [] and look(at("20:00", date(2026, 1, 24))) == []  # not two days ahead
    found = look(at("19:00", sunday))[0]
    assert found.title == "Not ready for Tue 27 Jan" and found.level == WARNING
    assert "forward-prices.command" in found.text
    assert look(at("08:15", monday))[0].key != found.key and look(at("08:14", monday)) == []
    key = (at("08:00"), at("08:00"))
    assert look(at("19:00", sunday)) == []  # all well in the evening: nothing to say
    assert look(at("08:15", monday))[0].text == "Usual sells at 09:20 IST."
    key = (at("08:00"), None)  # the connection is lost after that
    assert look(at("08:30", monday))[0].title == "Not ready for Tue 27 Jan"


@tc("TC-I229-01-5")
def test_a_critical_one_comes_again_until_it_was_seen(work):
    now = at("11:00")
    work.alerts.note([Event("x", "trouble", CRITICAL, "Stop missing", "Look now.")], now)
    for minutes, count in ((0, 1), (1, 1), (2, 2), (3, 2), (4, 3)):
        work.once(now + timedelta(minutes=minutes))
        assert len(work.ask.got) == count
    assert work.ask.got[0][0].startswith("🔴 STAGING · Stop missing")
    work.ask.tap(1, who=99)  # somebody else
    work.once(now + timedelta(minutes=6))
    assert len(work.ask.got) == 4
    work.ask.tap(1)
    work.once(now + timedelta(minutes=8))
    work.once(now + timedelta(minutes=20))
    assert len(work.ask.got) == 4 and work.alerts.latest()[0].seen_at
    assert not work.alerts.seen(1, now)  # once


@tc("TC-I229-01-6")
def test_what_is_switched_off(work):
    now = at("11:00")
    work.alerts.mute("trade", True)
    work.alerts.note([Event("a", "trade", INFO, "A", ""), Event("b", "trouble", WARNING, "B", "")], now)
    work.once(now)
    assert [t for t, _ in work.ask.got] == ["⚠️ STAGING · B"] and work.alerts.muted() == {"trade"}
    work.alerts.mute("trade", False)
    with pytest.raises(ValueError, match="cannot be switched off"):
        work.alerts.mute("trouble", True)


@tc("TC-I229-01-7")
def test_when_telegram_is_away(work, caplog):
    now, work.ask.down = at("11:00"), "Telegram could not be reached"
    work.alerts.note([Event("a", "trouble", WARNING, "A", "")], now)
    for seconds in range(0, 60, 5):
        work.once(now + timedelta(seconds=seconds))
    alert = work.alerts.latest()[0]
    assert alert.sent_at is None and 2 <= alert.tries <= 4  # not every time
    assert work.alerts.channels()["telegram"].error.startswith("Telegram could not be reached")
    assert len([r for r in caplog.records if r.levelno >= logging.WARNING]) <= 1 and TOKEN not in caplog.text
    work.ask.down = ""
    work.once(now + timedelta(minutes=3))
    assert len(work.ask.got) == 1 and work.alerts.channels()["telegram"].error == ""
    work.alerts.note([Event("old", "trade", INFO, "Old", "")], now)
    work.once(now + timedelta(minutes=31))
    assert len(work.ask.got) == 1  # too late to be news
    work.alerts.note([Event("bad", "trouble", WARNING, "Bad", "It is so.")], now)
    work.once(now + timedelta(hours=2))  # a warning is told whenever it can be, with its time
    assert work.ask.got[-1][0] == "⚠️ STAGING · Bad\nIt is so.\nThis is of 11:00 IST."


@tc("TC-I229-01-1")
def test_without_a_bot_nothing_is_lost_and_nothing_breaks(work):
    for text in (None, "", "{}", "[1]", json.dumps({"token": "x", "chat": 1, "name": "n"}),
                 json.dumps({"token": TOKEN, "chat": "1", "name": "n"})):
        (work.folder / "telegram.json").unlink(missing_ok=True)
        if text is not None:
            (work.folder / "telegram.json").write_text(text)
        work.once(at("11:00"))
        assert work.alerts.channels()["telegram"].label == ""
    work.alerts.note([Event("a", "trade", INFO, "A", "")], at("11:00"))
    connect(work)
    work.once(at("11:05"))
    assert len(work.ask.got) == 1 and TOKEN not in repr(Chat.load(work.folder / "telegram.json"))


@tc("TC-I229-01-1")
def test_the_key_is_in_no_error(monkeypatch):
    def fail(error):
        def call(request, timeout):
            raise error
        monkeypatch.setattr(telegram.urllib.request, "urlopen", call)
        with pytest.raises(TelegramError) as e:
            telegram.ask(TOKEN, "sendMessage", {})
        assert TOKEN not in str(e.value) and e.value.__cause__ is None and e.value.__suppress_context__
        return str(e.value)
    address = f"{telegram.HOST}/bot{TOKEN}/sendMessage"
    assert "does not know this bot" in fail(urllib.error.HTTPError(address, 401, "no", {}, None))
    assert "error 500" in fail(urllib.error.HTTPError(address, 500, address, {}, None))
    assert "could not be reached" in fail(urllib.error.URLError(address))
    monkeypatch.setattr(telegram.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(b'{"ok": false}'))
    with pytest.raises(TelegramError, match="refused"):
        telegram.ask(TOKEN, "sendMessage", {})


@tc("TC-I229-01-1")
def test_connecting_the_bot(monkeypatch, capsys):
    told, sent = [], []

    def call(token, what, data):
        if what == "getMe":
            return {"username": "my_bot"}
        if what == "getUpdates":
            word = re.search(r"start=(\S+)", told[0])[1]
            people = [(1, "/start", "private"), (2, "/start wrong", "private"), (3, f"/start {word}", "group"),
                      (OWNER, f"/start {word}", "private")]
            return [{"update_id": n + 1, "message": {"text": text, "chat": {"id": who, "type": kind}}}
                    for n, (who, text, kind) in enumerate(people)]
        sent.append(data)
    found = admin.connect(TOKEN, told.append, call, pause=0)
    assert found == Chat(TOKEN, OWNER, "my_bot") and sent[0]["chat_id"] == OWNER and TOKEN not in "".join(told)
    assert admin.connect("nonsense", told.append, call) is None and "BotFather" in told[-1]
    nobody = lambda t, what, d: {"username": "b"} if what == "getMe" else []  # noqa: E731
    assert admin.connect(TOKEN, told.append, nobody, 0.01, 0) is None
    monkeypatch.setattr(admin, "connect", lambda *_: found)
    assert admin.main(["telegram"], io.StringIO(TOKEN + "\n")) == 0
    out = capsys.readouterr()
    assert json.loads(out.out)["chat"] == OWNER and TOKEN not in out.err and admin.main(["x"]) == 2


@tc("TC-I229-01-9")
def test_somebody_outside_hears_from_here_while_all_is_well(work):
    start(work.sessions, at("09:05"), "Usual")
    (work.folder / "watchdog.json").write_text(json.dumps({"url": PING}))
    run(work, at("11:00"))
    run(work, at("11:00") + timedelta(seconds=30))
    assert work.pings == [PING]
    run(work, at("11:01"))
    assert len(work.pings) == 2 and work.alerts.channels()["watchdog"].ok_at
    run(work, at("11:05"), seen=at("11:01"))
    assert len(work.pings) == 2  # paper trading is gone: the one outside will say so as well
    run(work, at("18:00"), seen=at("15:00"))
    assert len(work.pings) == 3  # the market is closed

    def away(_):
        raise TimeoutError
    work.ping = away
    run(work, at("18:02"))
    assert "could not be reached" in work.alerts.channels()["watchdog"].error
    for odd in ("https://evil.example/", "http://hc-ping.com/x", 5):
        (work.folder / "watchdog.json").write_text(json.dumps({"url": odd}))
        run(work, at("18:05"))
        assert work.alerts.channels()["watchdog"].label == ""


@tc("TC-I229-01-8")
def test_the_health_of_each_part():
    now = datetime(2026, 1, 28, 9, 0, tzinfo=UTC)
    for seconds, state in ((59, health.GOOD), (60, health.LATE), (119, health.LATE), (120, health.BAD)):
        assert health.heard("x", now - timedelta(seconds=seconds), now).state == state
    assert health.heard("x", None, now).state == health.BAD
    assert health.heard("x", now - timedelta(hours=3), now).text == "Was last heard of 3 hours ago."
    # on a Wednesday the day before yesterday must be there: Monday is a holiday, so Friday
    assert health.prices(date(2026, 1, 23), now).state == health.GOOD
    assert health.prices(date(2026, 1, 22), now).text == "Up to Thu 22 Jan 2026. Fri 23 Jan is missing."
    assert health.prices(None, now).state == health.BAD
    wednesday = at("14:30", date(2026, 1, 28))
    for until, state in (("14:29", health.GOOD), ("14:28", health.LATE), ("14:27", health.BAD)):
        assert health.live(at(until, wednesday.date()), wednesday).state == state
    assert health.live(at("15:30"), wednesday).text == "None of today has come."
    assert health.live(None, at("20:00")).text == "The market is closed."
    assert health.paper(now, ["Usual cannot be worked out: odd."], now).state == health.BAD
    assert health.prices(date(2026, 1, 1), datetime(2031, 1, 1, tzinfo=UTC)).state == health.LATE
    assert [health.disk(free * 2**30, 100 * 2**30).state for free in (15, 14, 4)] == [
        health.GOOD, health.LATE, health.BAD]


def text_of(body: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", body)).split())


@tc("TC-I229-01-1", "TC-I229-01-5", "TC-I229-01-6")
def test_the_page(work):
    text = text_of(alerts_page.body(work.alerts))
    assert "No message reaches you yet." in text and "sudo deploy/alerts.sh telegram" in text and "None so far." in text
    now = at("11:00")
    work.alerts.note([Event("a", "trouble", WARNING, "Odd <b>", "One\nTwo <i>")], now)
    alerts_page.change(work.alerts, "mute", {"id": "day", "on": True}, now)
    alerts_page.change(work.alerts, "test", {}, now)
    work.once(now)
    body = alerts_page.body(work.alerts)
    text = text_of(body)
    assert "<b>" not in body and "Odd <b> warning One Two <i> Thu 22 Jan, 11:00 IST · sent Seen" in text
    assert "your bot my_bot. The last message arrived Thu 22 Jan, 11:00 IST." in text and TOKEN not in body
    switches = re.findall(r'data-mute="(\w+)"( checked)?', body)
    assert switches == [("trade", " checked"), ("day", ""), ("ready", " checked")]
    alerts_page.change(work.alerts, "seen", {"id": "1"}, now)
    assert alerts_page.body(work.alerts).count("data-seen-alert") == 1
    for wrong in ("x", "²", "9" * 30):
        with pytest.raises(ValueError, match="no such alert"):
            alerts_page.change(work.alerts, "seen", {"id": wrong}, now)


@tc("TC-I229-01-8")
def test_the_page_health(work, tmp_path):
    now = at("11:00")
    work.sessions.look(Seen("live", now, now, now, now))
    body = alerts_page.health(work.alerts, work.beats, work.sessions, work.backups, work.store, tmp_path, "1.0 <x>",
                              now)
    text = text_of(body)
    assert "Backtests problem Was never heard of." in text and "Paper trading works Runs." in text and "<x>" not in body
    assert "Not connected: if this server dies, nobody tells you." in text and "GB free of" in text


@tc("TC-I229-01-1", "TC-I229-01-6", "TC-I229-01-8")
def test_over_the_web(w):  # noqa: F811
    phone = w.browser(A)
    for keeper in (Alerts, Beats, FeedKey):
        keeper(w.url).create_schema()
    from optiondesk.paper.sessions import Sessions
    Sessions(w.url).create_schema()
    assert phone.post("/api/alerts/test", json={}).status_code == 401
    w.enrol(phone)
    for path in ("/alerts", "/health-page"):
        page = phone.get(path)
        assert page.status_code == 200 and page.text.count("<h1") == 1 and "style=" not in page.text
        assert f'href="{path}"' in phone.get("/more").text
    assert phone.post("/api/alerts/mute", json={"id": "trade", "on": True}).status_code == 200
    assert phone.post("/api/alerts/mute", json={"id": "trouble", "on": True}).json()["error"]
    assert phone.post("/api/alerts/seen", json={"id": "x"}).status_code == 400
    assert phone.post("/api/alerts/test", json={}).status_code == 200
    assert phone.post("/api/alerts/else", json={"id": "1"}).status_code == 404
    assert "Test" in phone.get("/alerts").text and Alerts(w.url).muted() == {"trade"}
