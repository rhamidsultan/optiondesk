"""Paper sessions (PBI P-03, #90; with P-05, #92, and P-06, #93): the day so far, orders by hand, restarts, missing
prices. The day is the one worked out by hand in test_backtest_engine."""
import json
import random
import sys
import time as clock
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal as D

import psycopg
import pytest

from optiondesk import env
from optiondesk.backtest.engine import Backtest, ByHand
from optiondesk.backtest.worker import Helper
from optiondesk.paper import runner
from optiondesk.paper.feed import FeedError, Live, Replay, lag
from optiondesk.paper.sessions import MOST_SESSIONS, Refused, Sessions
from optiondesk.prices.store import INDIA, Store
from tests.price_files import any_day, fill, report
from tests.unit.test_backtest_engine import DAY, EXPIRY, STORY, STRIKES, prices
from tests.unit.test_sign_in import url  # noqa: F401  (fixture)
from tests.wild_days import DAY as WILD_DAY
from tests.wild_days import FILLS, store_of

pytestmark = pytest.mark.req("PAP-01", "PAP-06")
tc = pytest.mark.tc
BUILD = {"version": "1.0", "commit": "c" * 40}


def at(text: str, day: date = DAY) -> datetime:
    return datetime.fromisoformat(f"{day}T{text}").replace(tzinfo=INDIA)


class Hand:
    """A feed whose time a test sets."""
    name = "by hand"

    def __init__(self, now: datetime) -> None:
        self.time, self.known = now, True

    def now(self) -> datetime:
        return self.time

    def until(self) -> datetime | None:
        return self.time.replace(second=0) if self.known else None


@pytest.fixture
def sessions(url) -> Sessions:  # noqa: F811
    out = Sessions(url)
    out.create_schema()
    out.create_schema()
    return out


@pytest.fixture
def store(tmp_path) -> Store:
    return prices(tmp_path)


def start(sessions: Sessions, when: datetime, name: str = "Straddle", **spec) -> int:
    return sessions.start(name, any_day(day_stop=5_000.0, **spec), at=when, **BUILD)


def new_prices(store: Store, name: str = "1") -> None:
    """As after an import."""
    (store.root / "imports.json").write_text(json.dumps({"units": {"a": {"sha256": name}}}))


def told(day) -> list[tuple]:
    return [(f"{t.at:%H:%M}", t.side, t.right, str(t.price), t.reason) for t in day.trades]


# --- the engine: a day as far as it is known

@tc("TC-P-03-1")
def test_the_day_so_far(store):
    test = Backtest(store, any_day())
    states = {}
    for now in ("09:00", "09:20", "09:21", "10:00", "10:01", "10:31", "15:15", "15:16", "15:29", "15:30"):
        day, _ = test.follow(DAY, at(now))
        states[now] = (day.state, len(day.trades))
    assert states == {"09:00": ("before", 0), "09:20": ("before", 0), "09:21": ("open", 2), "10:00": ("open", 2),
                      "10:01": ("open", 3), "10:31": ("open", 4), "15:15": ("open", 4), "15:16": ("traded", 6),
                      "15:29": ("traded", 6), "15:30": ("traded", 6)}
    whole = test.day(DAY)
    assert test.follow(DAY, at("15:30"))[0] == whole and test.follow(DAY, at("23:59"))[0] == whole


@tc("TC-P-03-1", "TC-P-05-1")
@pytest.mark.parametrize("seed", range(6))
def test_what_happened_stays_and_the_end_is_the_backtest(tmp_path, seed):
    chance = random.Random(seed)
    store = store_of(tmp_path, seed, chance.choice([.02, .05, .1]))
    test = Backtest(store, any_day(reentries=4, stop_from_low=seed % 2 == 0, day_stop=3_000.0), fills=FILLS)
    before = ()
    for minute in sorted(chance.sample(range(5, 376), 25)):
        now = at("09:15", WILD_DAY) + timedelta(minutes=minute)
        trades = test.follow(WILD_DAY, now)[0].trades
        assert trades[:len(before)] == before and all(t.at < now for t in trades)
        before = trades
    assert test.follow(WILD_DAY, at("23:59", WILD_DAY))[0].trades == test.day(WILD_DAY).trades


@tc("TC-P-03-5")
@pytest.mark.parametrize("orders, says", [
    # the call alone: out at the next minute's open, 0.25 worse, and never sold again; the put goes on
    ([("09:40:10", ("CE",))], [("09:41", "buy", "CE", "100.25", "closed by you"),
                               ("15:15", "buy", "PE", "60.25", "square-off")]),
    ([("10:10:00", ("CE",))], [("10:00", "buy", "CE", "135.50", "stopped"),  # it was out: it stays out at 10:30
                               ("15:15", "buy", "PE", "60.25", "square-off")]),
    ([("10:09:59", ("CE", "PE"))], [("10:00", "buy", "CE", "135.50", "stopped"),
                                    ("10:10", "buy", "PE", "60.25", "closed by you")]),
    ([("09:30:00", ("CE",)), ("09:31:30", ("PE",))], [("09:30", "buy", "CE", "100.25", "closed by you"),
                                                      ("09:32", "buy", "PE", "100.25", "closed by you")]),
])
def test_what_the_owner_closes(store, orders, says):
    by_hand = [ByHand(at(when), rights) for when, rights in orders]
    day, _ = Backtest(store, any_day()).follow(DAY, at("23:59"), by_hand=by_hand)
    assert told(day)[2:] == says and day.state == "traded"


def test_a_day_that_was_stopped_before_it_began_and_one_started_late(store):
    test = Backtest(store, any_day())
    day, _ = test.follow(DAY, at("09:30"), by_hand=[ByHand(at("08:00"), ("CE", "PE"))])
    assert (day.state, day.reason) == ("left", "stopped by you before the entry time")
    assert test.follow(DAY, at("09:30"), since=at("09:20:01"))[0].reason == "started after the entry time"
    assert test.follow(DAY, at("09:30"), since=at("09:20"))[0].state == "open"


# --- the runner

@tc("TC-P-05-1", "TC-P-03-3")
def test_a_day_with_many_restarts_is_the_backtest_of_that_day(sessions, store, url):  # noqa: F811
    feed = Hand(at("09:10"))
    number = start(sessions, at("09:10"))
    seen = []
    while feed.time <= at("15:32"):
        again = Sessions(url)  # nothing is kept in memory from one minute to the next
        runner.look(again, store, feed)
        kept = again.day(number, DAY)
        seen.append(len(kept.day.trades) if kept else None)
        feed.time += timedelta(minutes=7, seconds=13)
    kept = sessions.day(number, DAY)
    assert seen == sorted(seen) and kept.over and not kept.left_out and not kept.legs
    whole = Backtest(store, any_day(day_stop=5_000.0)).day(DAY)
    assert replace(kept.day, sources={}) == replace(whole, sources={})  # it was over at 15:16, before the last prices
    assert runner.look(sessions, store, feed) == 0  # over is over
    assert runner.compare(sessions, store) == 1 and sessions.day(number, DAY).compared == "same"
    assert runner.compare(sessions, store) == 0


@tc("TC-P-03-2")
def test_sessions_side_by_side(sessions, store):
    one, two = start(sessions, at("09:00")), start(sessions, at("09:00"), lots=2, reentries=0)
    feed = Hand(at("10:31:05"))
    assert runner.look(sessions, store, feed) == 2
    a, b = sessions.day(one, DAY), sessions.day(two, DAY)
    assert [leg.right for leg in a.legs] == ["CE", "PE"] and [leg.right for leg in b.legs] == ["PE"]
    assert (a.day.quantity, b.day.quantity, len(a.day.trades), len(b.day.trades)) == (65, 130, 4, 3)
    call = a.legs[0]  # sold again at 89.75: 30% above, on the price step
    assert (call.sold, call.stop, call.last) == (D("89.75"), D("116.70"), D("90.00"))
    assert a.until == at("10:31") and not a.over


@tc("TC-P-03-5")
def test_orders_of_the_owner(sessions, store):
    number = start(sessions, at("09:00"))
    feed = Hand(at("09:45:10"))
    runner.look(sessions, store, feed)
    sessions.close(number, ["CE"], at=at("09:42"))  # a clock that is behind changes nothing that is done
    assert sessions.orders(number, DAY) == [ByHand(at("09:45"), ("CE",))]
    feed.time = at("09:50")
    runner.look(sessions, store, feed)
    assert told(sessions.day(number, DAY).day)[-1] == ("09:45", "buy", "CE", "100.25", "closed by you")
    assert sessions.day(number, DAY).left_out == ""
    assert sessions.stop(number, at=at("09:51:30")) and not sessions.stop(number, at=at("09:52"))
    feed.time = at("09:53")
    runner.look(sessions, store, feed)
    kept = sessions.day(number, DAY)
    assert kept.over and told(kept.day)[-1] == ("09:52", "buy", "PE", "100.25", "closed by you")
    runner.compare(sessions, store)
    assert sessions.day(number, DAY).compared == "by hand"
    feed.time = at("10:00", date(2026, 1, 23))
    assert runner.look(sessions, store, feed) == 0 and len(sessions.days(number)) == 1  # stopped
    assert not sessions.stop(99, at=at("10:00"))
    for rights in ([], ["XX"]):
        with pytest.raises(Refused):
            sessions.close(number, rights, at=at("10:00"))
    with pytest.raises(Refused, match="no such session"):
        sessions.close(99, ["CE"], at=at("10:00"))


@tc("TC-P-05-2")
def test_a_session_started_during_the_day_waits_for_the_next(sessions, store):
    number = start(sessions, at("10:05"))
    feed = Hand(at("10:04"))
    assert runner.look(sessions, store, feed) == 0
    feed.time = at("10:07")
    runner.look(sessions, store, feed)
    kept = sessions.day(number, DAY)
    assert kept.over and kept.day.reason == "started after the entry time" and not kept.day.trades
    runner.compare(sessions, store)
    assert sessions.day(number, DAY).compared == "started late"


@tc("TC-P-06-1")
def test_closed_days_and_missing_prices(sessions, tmp_path):
    store = prices(tmp_path, but="clock NOT BETWEEN '11:00' AND '11:07'")
    number = start(sessions, at("08:00"))
    feed = Hand(at("11:05"))
    runner.look(sessions, store, feed)
    assert not sessions.day(number, DAY).left_out and sessions.day(number, DAY).day.unseen == 5
    feed.time = at("15:30")
    runner.look(sessions, store, feed)
    kept = sessions.day(number, DAY)
    assert kept.over and kept.left_out == runner.UNSEEN.format(8) and len(kept.day.trades) == 6
    other = start(sessions, at("10:00", date(2026, 1, 24)))  # a Saturday; the Monday is a holiday
    feed.time = at("11:00", date(2026, 1, 26))
    runner.look(sessions, store, feed)
    assert sessions.days(other) == []


@tc("TC-P-06-1")
def test_a_day_whose_prices_stop_is_closed_the_next_day(sessions, tmp_path):
    store = prices(tmp_path, but="clock < '09:50'")
    number = start(sessions, at("08:00"))
    feed = Hand(at("09:50"))
    runner.look(sessions, store, feed)
    feed.known = False
    feed.time = at("18:00")
    assert runner.look(sessions, store, feed) == 0 and not sessions.day(number, DAY).over
    feed.time = at("08:30", date(2026, 1, 23))
    assert runner.look(sessions, store, feed) == 1
    kept = sessions.day(number, DAY)
    assert kept.over and "minutes an option" in kept.left_out and kept.legs == ()
    assert told(kept.day)[-1][4] == "last price of the day"


def test_prices_that_change_afterwards_are_told(sessions, store, tmp_path):
    number = start(sessions, at("08:00"))
    feed = Hand(at("09:30"))
    runner.look(sessions, store, feed)
    fill(store, DAY, expiry=EXPIRY, strikes=STRIKES, price=STORY.replace("100", "101"))
    feed.time = at("09:31")
    runner.look(sessions, store, feed)
    assert sessions.day(number, DAY).left_out == runner.PRICES_CHANGED
    feed.time = at("09:32")
    runner.look(sessions, store, feed)
    assert sessions.day(number, DAY).left_out == runner.PRICES_CHANGED  # it stays so


def test_one_fault_does_not_stop_the_others(sessions, store, monkeypatch):
    bad, good = start(sessions, at("08:00"), lots=3), start(sessions, at("08:00"))
    real = Backtest.follow

    def breaks(self, *a, **k):
        if self.spec.lots == 3:
            raise RuntimeError("broken")
        return real(self, *a, **k)

    monkeypatch.setattr(Backtest, "follow", breaks)
    tried = {}
    assert runner.look(sessions, store, Hand(at("09:30")), tried) == 1
    assert runner.look(sessions, store, Hand(at("09:30")), tried) == 0  # not again and again in the same minute
    assert sessions.get(bad).fault == "RuntimeError: broken" and sessions.day(good, DAY).day.state == "open"
    monkeypatch.setattr(Backtest, "follow", real)
    runner.look(sessions, store, Hand(at("09:31")))
    assert sessions.get(bad).fault == "" and sessions.day(bad, DAY).day.state == "open"
    monkeypatch.setattr(Backtest, "follow", lambda *a, **k: (_ for _ in ()).throw(psycopg.OperationalError()))
    with pytest.raises(psycopg.OperationalError):
        runner.look(sessions, store, Hand(at("09:32")))


@tc("TC-P-03-3")
def test_the_comparison_with_the_backtest(sessions, store):
    number = start(sessions, at("08:00"))
    runner.look(sessions, store, Hand(at("23:59")))
    session, kept = sessions.get(number), sessions.day(number, DAY)
    paper, first = kept.day, kept.day.trades[0]

    def compared(trades) -> str:
        return runner.compared(sessions, store, session, replace(kept, day=replace(paper, trades=trades)))

    near = (replace(first, price=first.price + D("0.50")), *paper.trades[1:])
    assert compared(near).startswith("near ") and int(compared(near).split()[1])
    for trades in (paper.trades[:-1], (replace(first, price=first.price + D("0.55")), *paper.trades[1:]),
                   (replace(first, at=first.at + timedelta(minutes=2)), *paper.trades[1:])):
        assert compared(trades) == f"other {paper.net}"
    (store.root / "dq" / "NIFTY" / f"{DAY}.json").unlink()  # not checked yet: it waits
    assert runner.compare(sessions, store) == 1 and sessions.day(number, DAY).compared == ""
    report(store, DAY, expiry=EXPIRY)
    new_prices(store)
    assert runner.compare(sessions, store) == 1 and sessions.day(number, DAY).compared == "same"
    assert runner.compare(sessions, store) == 0
    report(store, DAY, expiry=EXPIRY, issues=[{"kind": "spike", "label": "fault", "instrument": "NIFTY",
                                               "example": f"{DAY} 10:00", "count": 1}])
    new_prices(store, "2")  # other prices: it is asked again
    assert runner.compare(sessions, store) == 1
    assert sessions.day(number, DAY).compared == "left the index does not look right at 10:00"


@tc("TC-P-05-3")
def test_an_update_during_the_day_that_changes_the_morning_is_told(sessions, store, monkeypatch):
    number = start(sessions, at("08:00"))
    feed = Hand(at("11:00"))
    runner.look(sessions, store, feed)
    monkeypatch.setattr(runner, "build_info", lambda: ("2.0", "d" * 40))
    feed.time = at("11:01")
    runner.look(sessions, store, feed)
    assert sessions.day(number, DAY).left_out == "" and sessions.day(number, DAY).build == "2.0 " + "d" * 40
    monkeypatch.setattr(runner, "build_info", lambda: ("3.0", "e" * 40))
    monkeypatch.setattr("optiondesk.settings.fills", lambda: replace(FILLS, market_slippage=D("1.00")))
    feed.time = at("11:02")
    runner.look(sessions, store, feed)
    assert sessions.day(number, DAY).left_out == runner.UPDATED


@tc("TC-P-06-2")
def test_days_without_anything_are_listed_afterwards(sessions, store):
    number = start(sessions, at("08:00", date(2026, 1, 20)))
    feed = Hand(at("08:00", date(2026, 1, 27)))
    assert runner.look(sessions, store, feed) == 5
    found = {str(d.day.date)[8:]: (d.day.state, d.over, bool(d.day.reason)) for d in sessions.days(number)}
    assert found == {"20": ("left", True, True), "21": ("left", True, True), "22": ("traded", True, False),
                     "23": ("left", True, True), "27": ("before", False, False)}
    assert runner.look(sessions, store, feed) == 0


@tc("TC-P-05-4")
def test_a_price_that_comes_a_little_late_is_waited_for(sessions, tmp_path):
    for name, comes in (("in time", "09:24"), ("too late", "09:27")):
        store = prices(tmp_path / name)
        number = sessions.start(name, any_day(day_stop=5_000.0, vix_min=10.0), at=at("08:00"), **BUILD)
        feed = Hand(at("09:21"))
        while feed.time <= at("09:30"):
            if feed.time == at(comes):
                fill(store, DAY, underlying="INDIAVIX", price="13")
            runner.look(sessions, store, feed)
            if feed.time == at("09:22"):
                assert (d := sessions.day(number, DAY)).day.reason == "India VIX is not known" and not d.over
            feed.time += timedelta(minutes=1)
        kept = sessions.day(number, DAY)
        assert (kept.day.state, kept.over) == (("open", False) if name == "in time" else ("left", True))
        if name == "too late":
            assert runner.compared(sessions, store, sessions.get(number), kept).startswith("other ")
        sessions.stop(number, at=at("09:30"))


def test_closing_in_the_evening_is_not_closing_by_hand(sessions, store):
    number = start(sessions, at("08:00"))
    feed = Hand(at("15:30"))
    runner.look(sessions, store, feed)
    sessions.stop(number, at=at("18:00"))
    runner.compare(sessions, store)
    assert sessions.day(number, DAY).compared == "same"


def test_the_signature_changes_with_everything_there_is_to_show(sessions, store):
    seen = [sessions.signature()]

    def changed() -> bool:
        seen.append(sessions.signature())
        return seen[-1] != seen[-2] and sessions.signature() == seen[-1]

    number = start(sessions, at("08:00"))
    assert changed()
    for now in ("09:30", "09:31"):
        runner.look(sessions, store, Hand(at(now)))
        assert changed()
    sessions.close(number, ["CE"], at=at("09:31"))
    assert changed()
    sessions.fault(number, "x")
    assert changed()
    runner.look(sessions, store, Hand(at("15:30")))
    assert changed()
    runner.compare(sessions, store)
    assert changed() and not changed()


def test_not_too_many_sessions(sessions):
    for _ in range(MOST_SESSIONS):
        last = start(sessions, at("08:00"))
    with pytest.raises(Refused, match="running already"):
        start(sessions, at("08:00"))
    sessions.stop(last, at=at("08:01"))
    assert start(sessions, at("08:02")) and [s.id for s in sessions.all() if s.state == "stopped"] == [last]
    assert sessions.all()[-1].id == last  # the stopped ones come last


# --- the feed

def test_a_replay():
    began = datetime(2026, 12, 30, 1, 0, tzinfo=UTC)
    real = [began]
    feed = Replay("2026-01-22 09:10 x60", began, lambda: real[0])
    assert feed.now() == at("09:10") == feed.until()
    real[0] += timedelta(seconds=10.5)
    assert feed.now() == at("09:20:30") and feed.until() == at("09:20")
    real[0] += timedelta(days=1)
    assert feed.now() == at("23:59")
    for wrong in ("2026-01-22", "yesterday 09:10 x1", "2026-01-22 09:10 x0.5", "2026-01-22 9:10 x1"):
        with pytest.raises(FeedError):
            Replay(wrong, began, lambda: began)


def test_the_live_file(tmp_path):
    now = [at("10:31:20")]
    feed = Live(tmp_path, lambda: now[0].astimezone(UTC))
    assert feed.until() is None and feed.now() == at("10:31:20")

    def tell(value) -> datetime | None:
        (tmp_path / "live.json").write_text(json.dumps(value) if not isinstance(value, str) else value)
        return feed.until()

    assert tell({"until": "2026-01-22T10:31:00+05:30"}) == at("10:31") == tell({"until": "2026-01-22T05:01:00+00:00"})
    for wrong in ("", "{", "[]", {"until": 5}, {"until": "2026-01-22T10:31:00"}, {"until": "2026-01-22T10:32:00+05:30"},
                  {"until": "2026-01-21T10:31:00+05:30"}, {}):
        assert tell(wrong) is None
    assert lag(at("10:33:20"), at("10:31")) == timedelta(minutes=1, seconds=20)
    assert lag(at("10:31:59"), at("10:31")) == timedelta(0) and lag(at("10:31"), None) is None


def test_live_never_replays_and_a_replay_goes_on_after_a_restart(sessions, tmp_path):
    with pytest.raises(FeedError, match="never replays"):
        runner.the_feed(env.Environment("live"), sessions, tmp_path, "2026-01-22 09:10 x60")
    test = env.Environment("test")
    first, began = runner.the_feed(test, sessions, tmp_path, "2026-01-22 09:10 x60")
    sessions.look(runner.Seen(first.name, began, first.now(), first.until(), datetime.now(UTC)))
    assert runner.the_feed(test, sessions, tmp_path, "2026-01-22 09:10 x60")[1] == began
    assert runner.the_feed(test, sessions, tmp_path, "2026-01-22 09:10 x1")[1] > began
    assert runner.the_feed(test, sessions, tmp_path, None)[0].name == "live"


@tc("TC-P-03-1")
def test_the_runner_is_a_process_of_its_own(sessions, store, url, monkeypatch):  # noqa: F811
    monkeypatch.setenv("OD_REPLAY", f"{DAY} 09:15 x3000")
    monkeypatch.setenv("OD_ENV", "test")
    number = start(sessions, at("09:00"))
    helper = Helper(url, store.root, [sys.executable, "-m", "optiondesk.paper.runner"], wait=0.1)
    helper.start()
    try:
        until = clock.monotonic() + 60
        while not ((kept := sessions.day(number, DAY)) and kept.compared) and clock.monotonic() < until:
            clock.sleep(0.1)
        assert kept and kept.over and kept.compared == "same" and sessions.feed().name == f"replay {DAY} 09:15 x3000"
        with sessions.only_runner() as mine:
            assert not mine
    finally:
        helper.end()
