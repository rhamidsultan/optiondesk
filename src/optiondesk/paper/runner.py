"""python -m optiondesk.paper.runner: works the paper sessions out, minute after minute (PBI P-03, #90; with P-05, #92,
and P-06, #93).

Whenever the feed says that another minute is complete, each session's day is worked out from its beginning with the
engine of the backtest (`Backtest.follow`), from the stored prices, the settings and what the owner closed by hand. So
paper fills are the backtest's fills, and a restart changes nothing. A process of its own, so a page that is slow
never holds it up.

No price, no fill: an order waits for the next one, as in the backtest. A day does not count, and says why, when prices
were missing for more than a few minutes while an option was sold, and when trades it had shown came out differently
later: because prices of earlier minutes changed, or because the app was updated during the day.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock_time
from pathlib import Path

import psycopg

from optiondesk import env, settings
from optiondesk.backtest.engine import BEFORE, LEFT, OPEN, Backtest
from optiondesk.backtest.session import LATE, STOPPED_BEFORE, Trade
from optiondesk.backtest.session import Session as Strategy
from optiondesk.build import build_info
from optiondesk.paper.feed import Feed, FeedError, Live, Replay
from optiondesk.paper.intake import Builder, folder_of
from optiondesk.paper.sessions import OpenLeg, PaperDay, Seen, Session, Sessions
from optiondesk.prices import coverage
from optiondesk.prices.store import BAR, INDIA, Store
from optiondesk.prices.version import price_version
from optiondesk.rules import RuleMissing

log = logging.getLogger("optiondesk.paper")
PAUSE = 0.5  # seconds between two looks at the feed
MOST_AT_ONCE = 5  # days compared before the feed is looked at again
MISSED = 20  # days back in which a trading day without anything is listed afterwards
PRICES_CHANGED = "prices of earlier minutes changed, and with them trades it had shown"
UPDATED = "the app was updated during the day and works its earlier trades out differently"
AFTERWARDS = "worked out afterwards, on {:%d %b}: at the time there were no prices, or nothing ran"
CAME_LATE = ("a price it needed came late: only at {:%H:%M} could it be worked out that it sold at {:%H:%M}, which no "
             "real order could have done")
UNSEEN = "for {} minutes an option it had sold had no price, so its stop could not be seen"
# What `compared` says of a day that is over; "near" and "other" with the paise the backtest made, "left" with its
# reason.
SAME, NEAR, BY_HAND, STARTED_LATE, OTHER, LEFT_ALONE = "same", "near", "by hand", "started late", "other", "left"
Tried = dict[tuple[int, date], datetime]


def look(sessions: Sessions, store: Store, feed: Feed, tried: Tried | None = None) -> int:
    """Work out what is new; the number of days that were. `tried` remembers the minute in which a session failed, so
    that it is tried again only with the next one."""
    until, today, done, tried = feed.until(), feed.now().date(), 0, {} if tried is None else tried
    for kept in sessions.unfinished():
        if kept.day.date < today:  # the prices stopped before its end
            session = sessions.get(kept.session)
            assert session
            done += _work_out(sessions, store, session, _end(kept.day.date), kept, feed.name, tried)
    for session in sessions.all():
        if not session.stopped_at and tried.get((session.id, date.min)) != _end(today):
            tried[session.id, date.min] = _end(today)  # once a day
            for day in _missed(sessions, store, session, today):
                done += _work_out(sessions, store, session, _end(day), None, feed.name, tried)
        if until is None or session.started_at > until:
            continue
        kept_today = sessions.day(session.id, until.date())
        going_on = kept_today is not None and not kept_today.over
        if session.stopped_at and not going_on:
            continue
        if kept_today is None and not _trading(Backtest(store, session.spec), until.date(), until.date()):
            continue
        if kept_today is None or going_on and kept_today.until < until:
            done += _work_out(sessions, store, session, until, kept_today, feed.name, tried)
    return done


def _end(day: date) -> datetime:
    return datetime.combine(day, clock_time(23, 59), INDIA)


def _trading(test: Backtest, first: date, last: date) -> list[date]:
    try:
        return test.trading_days(first, last)
    except RuleMissing:
        return [last]  # the day itself then says which rule is missing


def _missed(sessions: Sessions, store: Store, session: Session, today: date) -> list[date]:
    """Trading days since it was started that have nothing at all: the runner or the prices were away all day."""
    first = max(session.started_at.date(), today - timedelta(days=MISSED))
    if first >= today:
        return []
    here = {d.day.date for d in sessions.days(session.id)}
    return [d for d in _trading(Backtest(store, session.spec), first, today - timedelta(days=1)) if d not in here]


def _work_out(sessions: Sessions, store: Store, session: Session, until: datetime, kept: PaperDay | None, feed: str,
              tried: Tried) -> bool:
    if tried.get((session.id, until.date())) == until:
        return False
    try:
        with sessions.hold(session.id):
            sessions.keep(worked_out(sessions, store, session, until, kept, feed))
        sessions.fault(session.id, "")
        return True
    except psycopg.OperationalError:
        raise  # the database is away: it goes on when that is back
    except Exception as e:  # one session's fault must not stop the others
        log.exception("paper session %s failed", session.id)
        tried[session.id, until.date()] = until
        sessions.fault(session.id, f"{type(e).__name__}: {e}"[:300])
        return False


def worked_out(sessions: Sessions, store: Store, session: Session, until: datetime, kept: PaperDay | None,
               feed: str = "live") -> PaperDay:
    """The session's day with the prices up to `until`."""
    day, now, fills = until.date(), " ".join(build_info()), settings.fills()
    since = session.started_at if session.started_at.date() == day else None
    found, strategy = Backtest(store, session.spec).follow(day, until, since=since,
                                                           by_hand=sessions.orders(session.id, day))
    stays = (PRICES_CHANGED, UPDATED, CAME_LATE[:30])  # once such a thing happened, the day no longer counts
    why = kept.left_out if kept and kept.left_out.startswith(stays) else ""
    if kept and not why and found.trades[:len(kept.day.trades)] != kept.day.trades:
        why = PRICES_CHANGED if kept.build == now else UPDATED
        log.warning("paper session %s, %s: %s", session.id, day, why)
    if found.unseen > fills.most_unseen_minutes:
        why = why or UNSEEN.format(found.unseen)
    over = found.state not in (BEFORE, OPEN)
    if found.state == LEFT and not found.filtered and found.reason not in (LATE, STOPPED_BEFORE):
        # a price or a rule it needs is not there: it may still come while the entry waits for a price anyway
        over = until >= datetime.combine(day, session.spec.entry_time, INDIA) + BAR * (fills.entry_wait_minutes + 1)
    remark = kept.remark if kept else ""
    if kept and kept.day.state == LEFT and found.trades:
        why = CAME_LATE.format(until, found.trades[0].at).rstrip(".")
    if until == _end(day) and not (kept and kept.day.trades):
        remark = AFTERWARDS.format(datetime.now(INDIA))
    return PaperDay(session.id, until, over, found, _open(strategy), why, now, feed, remark)


def _open(strategy: Strategy | None) -> tuple[OpenLeg, ...]:
    if strategy is None or strategy.cycle is None:
        return ()
    return tuple(OpenLeg(right, leg.sold, leg.stop, strategy.marks[right])
                 for right, leg in strategy.cycle.legs.items() if leg.is_open)


# --- afterwards: does the backtest of that day say the same?

def checked_prices(store: Store) -> str:
    """Changes whenever the history or the days handed in beside it have something new that was checked."""
    beside = sorted(p.name for root in store.roots[1:] for p in root.glob("dq/*/*.json"))
    return " ".join([price_version(store), *beside[-1:]])


def compare(sessions: Sessions, store: Store) -> int:
    """Days that are over are compared with their backtest as soon as their prices were checked, and again whenever
    other prices were brought in."""
    done, prices = 0, checked_prices(store)
    for kept in sessions.to_compare(prices, MOST_AT_ONCE):
        session = sessions.get(kept.session)
        assert session
        checked = coverage.one_day(store, session.spec.underlying, kept.day.date).state != coverage.MISSING
        sessions.compare(session.id, kept.day.date, compared(sessions, store, session, kept) if checked else "", prices)
        done += 1
    return done


def started_late(session: Session, day: date) -> bool:
    """Whether it was started after that day's entry time: then the day is not one of its rules."""
    return session.started_at.date() == day and session.started_at.time() > session.spec.entry_time


def compared(sessions: Sessions, store: Store, session: Session, kept: PaperDay) -> str:
    """One of the words above."""
    paper = kept.day
    if any(order.at < kept.until for order in sessions.orders(session.id, paper.date)):
        return BY_HAND
    if started_late(session, paper.date):
        return STARTED_LATE
    again = Backtest(store, session.spec).day(paper.date)
    if again.trades == paper.trades:
        return SAME
    if again.state == LEFT:
        return f"{LEFT_ALONE} {again.reason}"
    return f"{NEAR if _near(paper.trades, again.trades) else OTHER} {again.net}"


def backtest_net(kept: PaperDay) -> int | None:
    """What the backtest made on that day, in paise; None when it was not compared."""
    word, _, more = kept.compared.partition(" ")
    if word == SAME:
        return kept.day.net
    return int(more) if word in (NEAR, OTHER) and more else None


def near(a: Trade, b: Trade) -> bool:
    """The same trade but for a price that was stored a little differently."""
    chosen = settings.trading()
    return ((a.right, a.side, a.reason) == (b.right, b.side, b.reason) and abs(a.price - b.price) <= chosen.paper_rupees
            and abs(a.at - b.at).total_seconds() <= chosen.paper_minutes * 60)


def _near(paper: Sequence[Trade], again: Sequence[Trade]) -> bool:
    return len(paper) == len(again) and all(near(a, b) for a, b in zip(paper, again, strict=True))


# --- the process

def the_feed(environment: env.Environment, sessions: Sessions, root: Path, text: str | None) -> tuple[Feed, datetime]:
    """The feed and when it began: a replay goes on where it was when the runner starts again."""
    now = datetime.now(UTC)
    if not text:
        return Live(root, lambda: datetime.now(UTC)), now
    if environment.is_live:
        raise FeedError("the live environment never replays a day")
    before = sessions.feed()
    began = before.began_at if before and before.name == f"replay {text}" else now
    return Replay(text, began, lambda: datetime.now(UTC)), began


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
    live = folder_of(env.current())  # today's prices, handed in (P-01)
    sessions, store = Sessions(os.environ["OD_DATABASE_URL"]), Store(Path(os.environ["OD_PRICES"]), also=live)
    parent = os.getppid()
    while os.getppid() == parent:  # what started it is still there
        try:
            _go_on(sessions, store, live, parent)
        except psycopg.OperationalError as e:
            log.warning("the database is away: %s", type(e).__name__)
        time.sleep(PAUSE)
    return 0


def _go_on(sessions: Sessions, store: Store, live: Path | None, parent: int) -> None:
    """Until the database goes away. Returns at once if another runner, of the version before, is still ending."""
    sessions.create_schema()
    with sessions.only_runner() as mine:
        if not mine:
            return
        feed, began = the_feed(env.current(), sessions, live or store.root, os.environ.get("OD_REPLAY"))
        builder = Builder(live) if live and feed.name == "live" else None
        tried: Tried = {}
        while os.getppid() == parent:
            if builder:
                builder.build(feed.now())
            now, until = feed.now(), feed.until()
            busy = look(sessions, store, feed, tried) or (builder and builder.check(now))
            sessions.look(Seen(feed.name, began, now, until, datetime.now(UTC)))
            if not busy:
                compare(sessions, store)
            time.sleep(PAUSE)


if __name__ == "__main__":
    sys.exit(main())
