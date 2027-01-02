"""Attempts to break the alerts (#229). Telegram is a made-up one; no message leaves."""
import json
import os
import subprocess
import sys
import time
from dataclasses import replace
from datetime import date, timedelta

import pytest

from optiondesk.alerts import telegram, watch
from optiondesk.alerts.store import CRITICAL, INFO, WARNING, Event
from optiondesk.alerts.telegram import TelegramError
from optiondesk.backtest.session import DAY_STOP
from optiondesk.paper import runner
from optiondesk.paper.sessions import Seen
from tests.unit.test_alerts import OWNER, TOKEN, Phone, connect, run, work  # noqa: F401  (fixtures)
from tests.unit.test_backtest_engine import DAY
from tests.unit.test_paper import Hand, at, sessions, start, store  # noqa: F401  (fixtures)
from tests.unit.test_sign_in import url  # noqa: F401  (fixture)

pytestmark = pytest.mark.req("MON-01", "MON-02", "MON-03", "MON-04")
tc = pytest.mark.tc


def note(work, now, key="x", kind="trouble", level=WARNING):  # noqa: F811
    work.alerts.note([Event(key, kind, level, key, "")], now)


def seconds(n):
    return timedelta(seconds=n)


# --- AC2

@tc("TC-I229-01-2")
@pytest.mark.parametrize("late, count", [(9, 1), (11, 0), (25, 0)])
def test_a_trade_is_not_sent_when_older_than_ten_minutes(work, late, count):  # noqa: F811
    """Telegram was away meanwhile."""
    start(work.sessions, at("09:05"), "Usual")
    work.ask.down = "away"
    run(work, at("09:21"))
    work.ask.down = ""
    assert len([t for t in run(work, at("09:20") + timedelta(minutes=late)) if "Sold" in t]) == count


@tc("TC-I229-01-2")
def test_the_result_of_a_day_is_welcome_hours_later(work):  # noqa: F811
    """The alerts program was away from before the close until 20:00. Trades that old are no news, the result is."""
    start(work.sessions, at("09:05"), "Usual")
    runner.look(work.sessions, work.store, Hand(at("15:30")))
    got = run(work, at("20:00"))
    assert len([t for t in got if "Done:" in t]) == 1 and not [t for t in got if "Sold" in t]


@tc("TC-I229-01-2")
def test_only_one_alerts_program_sends(work):  # noqa: F811
    """As while a version is being replaced."""
    with work.alerts.only_sender() as first, work.alerts.only_sender() as second:
        assert first and not second
    with work.alerts.only_sender() as again:
        assert again


# --- AC3

@tc("TC-I229-01-3")
def test_prices_that_come_late_but_come_are_one_warning(work):  # noqa: F811
    """Three minutes behind for ten minutes: the same trouble, not ten."""
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("11:00"))
    got = []
    for minute in range(1, 11):
        now = at("11:00") + timedelta(minutes=minute)
        got += [t for t in run(work, now, until=now - timedelta(minutes=3)) if "prices have stopped" in t]
    assert len(got) == 1


@tc("TC-I229-01-3")
def test_the_same_fault_again_later_is_told_again(work):  # noqa: F811
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("11:00"))
    got = []
    for when, fault in (("11:01", "OSError: disk"), ("11:02", ""), ("11:06", ""), ("13:00", "OSError: disk")):
        work.sessions.fault(1, fault)
        work.sessions.look(Seen("live", at("08:00"), at(when), at(when), at(when)))
        before = len(work.ask.got)
        work.once(at(when))
        got.append(len([t for t, _ in work.ask.got[before:] if "⚠️" in t and "cannot be worked out" in t]))
    assert got == [1, 0, 0, 1]


@tc("TC-I229-01-3")
def test_a_warning_comes_within_two_minutes_and_not_on_closed_days(work):  # noqa: F811
    start(work.sessions, at("09:05"), "Usual")
    session = work.sessions.get(1)

    def told(now, seen, until):
        return [e.title for e in watch.trouble([(session, None)], Seen("live", at("08:00"), now, until, seen), now)
                or ()]
    now = at("11:00")
    assert told(now, now - seconds(59), now) == [] and told(now, now, now - seconds(119)) == []
    assert told(now, now - seconds(119), now) == ["Paper trading has stopped"]
    assert told(now, now, now - seconds(181)) == ["The prices have stopped"]
    for day in (date(2026, 1, 26), date(2026, 1, 24)):  # a holiday, a Saturday
        assert told(at("11:00", day), at("08:00", day), None) == []
    for closed in ("00:00", "09:14", "15:30", "23:59"):  # and around midnight
        assert told(at(closed), at("08:00", DAY - timedelta(days=1)), None) == []
    assert told(at("09:18"), at("09:18"), None) == told(at("15:29"), at("15:29"), None) == ["The prices have stopped"]


@tc("TC-I229-01-3")
def test_a_stopped_session_without_an_open_option_is_no_alarm(work):  # noqa: F811
    start(work.sessions, at("09:05"), "Usual")
    run(work, at("09:31"))
    work.sessions.stop(1, at=at("10:00"))
    kept = work.sessions.day(1, DAY)
    look = lambda k: watch.trouble([(work.sessions.get(1), k)], None, at("11:00"))  # noqa: E731
    assert kept.legs and len(look(kept)) == 1  # still sold: its stop matters
    assert look(replace(kept, legs=())) is look(None) is None


# --- AC4

@tc("TC-I229-01-4")
def test_readiness_comes_once_an_evening_also_past_midnight(work):  # noqa: F811
    start(work.sessions, at("09:05"), "Usual")
    eve, day = date(2026, 1, 26), date(2026, 1, 27)
    got = []
    for d, when in ((eve, "18:59"), (eve, "19:00"), (eve, "19:01"), (eve, "23:59"), (day, "00:00"), (day, "00:01"),
                    (day, "08:14"), (day, "08:15"), (day, "08:16"), (day, "09:19")):
        before = len(work.ask.got)
        work.once(at(when, d))
        got += [when for t, _ in work.ask.got[before:] if "eady for Tue 27 Jan" in t]
    assert got == ["19:00", "08:15"]


@tc("TC-I229-01-4", "TC-I229-01-7")
def test_what_is_missing_still_arrives_when_telegram_was_away_for_half_an_hour(work):  # noqa: F811
    start(work.sessions, at("09:05"), "Usual")
    day = date(2026, 1, 27)
    work.ask.down = "away"
    for minutes in range(0, 36, 5):
        work.once(at("08:15", day) + timedelta(minutes=minutes))
    work.ask.down = ""
    for minutes in (40, 45, 50):  # 09:05: 15 minutes before it would sell
        work.once(at("08:15", day) + timedelta(minutes=minutes))
    assert any("Not ready for Tue 27 Jan" in t for t, _ in work.ask.got)


# --- AC5

class Strict(Phone):
    """As the real one: a tap can be answered for a short time only, and updates below the offset are forgotten."""
    old = False

    def __call__(self, token, what, data):
        if what == "answerCallbackQuery" and self.old:
            raise TelegramError("Telegram answered with error 400")  # query is too old
        return super().__call__(token, what, data)


@tc("TC-I229-01-5")
def test_a_tap_that_waited_too_long_still_counts(work):  # noqa: F811
    """The alerts program or Telegram was away for a few minutes after the tap."""
    work.ask, now = Strict(), at("11:00")
    note(work, now, level=CRITICAL)
    work.once(now)
    work.ask.tap(1)
    work.ask.old = True
    work.once(now + timedelta(minutes=3))
    work.once(now + timedelta(minutes=6))
    assert work.alerts.latest()[0].seen_at, "Seen was tapped, and it comes again for ever"
    assert len(work.ask.got) == 1


@tc("TC-I229-01-5")
def test_seen_works_after_a_restart_and_twice(work):  # noqa: F811
    now = at("11:00")
    note(work, now, level=CRITICAL)
    work.once(now)
    work.ask.tap(1)
    work.ask.tap(1)
    again = replace(work, after=0, asked=None)
    again.once(now + seconds(5))
    assert again.after == 2 and work.alerts.latest()[0].seen_at == now + seconds(5)
    replace(work, after=0).once(now + timedelta(minutes=5))  # once more: the taps are told again
    assert work.alerts.latest()[0].seen_at == now + seconds(5) and len(work.ask.got) == 1


@tc("TC-I229-01-5")
def test_seen_works_with_another_bot(work):  # noqa: F811
    """The owner connects a new bot while the program runs; its updates have numbers of their own."""
    now = at("11:00")
    work.ask.taps.append({"update_id": 900_000_000, "message": {}})
    work.once(now)
    other = "987654321:" + "B" * 35
    new = Phone()
    work.ask = lambda token, what, data: new(TOKEN, what, data) if token == other else pytest.fail("the old bot")
    (work.folder / "telegram.json").write_text(json.dumps({"token": other, "chat": OWNER, "name": "new_bot"}))
    note(work, now, level=CRITICAL)
    work.once(now + seconds(5))
    new.tap(1)
    work.once(now + seconds(10))
    assert work.alerts.latest()[0].seen_at


@tc("TC-I229-01-5")
def test_when_a_critical_one_is_due(work):  # noqa: F811
    now, due = at("11:00"), lambda s: [a.title for a in work.alerts.due(at("11:00") + seconds(s))]
    note(work, now, "info", "trade", INFO)
    note(work, now, "bad", level=CRITICAL)
    assert due(0) == ["bad", "info"]  # the urgent first
    work.alerts.sent(1, now)
    work.alerts.sent(2, now)
    assert due(119) == [] and due(120) == ["bad"] and due(86_400) == ["bad"]
    work.alerts.failed(2, now + seconds(120))
    assert due(129) == [] and due(130) == ["bad"]
    for _ in range(20):
        work.alerts.failed(2, now + seconds(200))
    assert due(499) == [] and due(500) == ["bad"]
    work.alerts.seen(2, now)
    assert due(86_400) == []


@tc("TC-I229-01-5")
def test_a_critical_one_that_never_got_out_is_kept(work):  # noqa: F811
    note(work, at("11:00"), level=CRITICAL)
    assert len(work.alerts.due(at("15:00"))) == 1


# --- AC6

@tc("TC-I229-01-6")
@pytest.mark.parametrize("kind", ["trade", "day", "ready"])
def test_a_critical_one_of_a_muted_kind_still_comes(work, kind):  # noqa: F811
    work.alerts.mute(kind, True)
    note(work, at("11:00"), kind=kind, level=CRITICAL)
    work.once(at("11:00"))
    assert len(work.ask.got) == 1


@tc("TC-I229-01-6")
def test_the_warning_of_a_loss_limit_still_comes_with_day_results_muted(work):  # noqa: F811
    """"Warnings cannot be muted", and the page says "Warnings always come"."""
    start(work.sessions, at("09:05"), "Usual")
    runner.look(work.sessions, work.store, Hand(at("15:30")))
    kept = work.sessions.day(1, DAY)
    trades = (*kept.day.trades[:-1], replace(kept.day.trades[-1], reason=DAY_STOP))
    found = watch._day(work.sessions.get(1), replace(kept, day=replace(kept.day, trades=trades, net=-250_000)),
                       at("15:31"))
    assert found[0].level == WARNING
    work.alerts.mute("day", True)
    work.alerts.note(found, at("15:31"))
    assert len(work.alerts.due(at("15:31"))) == 1


# --- AC7

@tc("TC-I229-01-7")
@pytest.mark.parametrize("odd", [[{}], [5], {"a": 1}, 7, "x", [{"update_id": None}],
                                 [{"update_id": 1, "callback_query": "x"}],
                                 [{"update_id": 1, "callback_query": {"data": "seen:1", "from": "x"}}]])
def test_an_odd_answer_stops_nothing(work, odd):  # noqa: F811
    got = []

    def phone(token, what, data):
        if what == "getUpdates":
            return odd
        got.append(data)
    work.ask = phone
    note(work, at("11:00"))
    work.once(at("11:00"))  # raises: the program ends, and starts again into the same answer
    assert len(got) == 1


@tc("TC-I229-01-7")
@pytest.mark.parametrize("raw", [b"", b"<html>", b"[]", b"null", b'{"ok": false}', b"\xff\xfe", b"5"])
def test_an_odd_body_is_a_telegram_error(monkeypatch, raw):
    import io
    monkeypatch.setattr(telegram.urllib.request, "urlopen", lambda *_, **__: io.BytesIO(raw))
    with pytest.raises(TelegramError) as e:
        telegram.ask(TOKEN, "getUpdates", {})
    assert TOKEN not in str(e.value)


@tc("TC-I229-01-7", "TC-I229-01-8")
def test_the_page_no_longer_says_it_is_broken_when_it_works_again(work):  # noqa: F811
    """One look failed, nothing was due; afterwards Telegram answers every 5 seconds."""
    work.ask.down = "Telegram could not be reached (TimeoutError)"
    work.once(at("11:00"))
    work.ask.down = ""
    for n in range(1, 20):
        work.once(at("11:00") + seconds(5 * n))
    assert work.alerts.channels()["telegram"].error == ""


@tc("TC-I229-01-7")
def test_one_message_that_is_refused_does_not_hold_the_others(work):  # noqa: F811
    good = work.ask

    def phone(token, what, data):
        if what == "sendMessage" and "poison" in data["text"]:
            raise TelegramError("Telegram answered with error 400")
        return good(token, what, data)
    work.ask, now = phone, at("11:00")
    for key in ("poison", "b", "c"):
        note(work, now, key)
    work.once(now)
    work.once(now + seconds(5))
    assert len(good.got) == 2


@tc("TC-I229-01-7")
def test_the_program_lives_through_a_database_that_is_away(work, tmp_path):  # noqa: F811
    env = {**os.environ, "OD_ENV": "test", "OD_ALERTS": str(tmp_path),
           "OD_DATABASE_URL": "postgresql://od:od@127.0.0.1:1/none"}
    env.pop("OD_PRICES", None)
    p = subprocess.Popen([sys.executable, "-m", "optiondesk.alerts.worker"], env=env, stderr=subprocess.PIPE, text=True)
    try:
        time.sleep(4)
        assert p.poll() is None
    finally:
        p.kill()
    said = p.communicate()[1]
    assert "the database is away" in said and "od:od" not in said and "Traceback" not in said


@tc("TC-I229-01-2")
def test_a_replay_of_today_sends_nothing(work):  # noqa: F811
    """A session with fresh trades, so that there is something to leave out."""
    start(work.sessions, at("09:05"), "Usual")
    now = at("09:21")
    runner.look(work.sessions, work.store, Hand(now))
    today = [(work.sessions.get(1), work.sessions.day(1, DAY))]
    look = lambda name: watch.look(work.store, today, Seen(name, now, now, now, now), None, now)  # noqa: E731
    assert len(look("live")) == 1 and look("replay 2026-01-22 09:10 x1") == []
