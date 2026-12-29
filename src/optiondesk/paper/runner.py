"""python -m optiondesk.paper.runner: works the paper sessions out, minute after minute (PBI P-03, #90; with P-05, #92,
and P-06, #93).

Whenever the feed says that another minute is complete, each session's day is worked out from its beginning with the
engine of the backtest (`Backtest.follow`), from the stored prices, the settings and what the owner closed by hand. So
paper fills are the backtest's fills, and after a restart, or after prices that came late, the outcome is the same as
without it. A process of its own, so a page that is slow never holds it up.

No price, no fill: an order waits for the next one, as in the backtest. A day on which prices were missing for more than
a few minutes while an option was sold does not count, and says so.
"""
from __future__ import annotations

import logging
import os
import sys
import time
from collections.abc import Sequence
from datetime import UTC, date, datetime
from datetime import time as clock_time
from pathlib import Path

import psycopg

from optiondesk import env, settings
from optiondesk.backtest.engine import BEFORE, OPEN, Backtest, Day
from optiondesk.backtest.session import Session as Strategy
from optiondesk.backtest.session import Trade
from optiondesk.paper.feed import Feed, FeedError, Live, Replay
from optiondesk.paper.intake import Builder
from optiondesk.paper.sessions import OpenLeg, PaperDay, Seen, Session, Sessions
from optiondesk.prices import coverage
from optiondesk.prices.store import INDIA, Store
from optiondesk.rules import RuleMissing

log = logging.getLogger("optiondesk.paper")
PAUSE = 0.5  # seconds between two looks at the feed
CHANGED = "The prices of earlier minutes changed, and with them earlier trades."
SAME, NEAR, BY_HAND, STARTED_LATE, OTHER = "same", "near", "by hand", "started late", "other"  # see `compared`


def look(sessions: Sessions, store: Store, feed: Feed) -> int:
    """Work out what is new; the number of days that were."""
    until, today, done = feed.until(), feed.now().date(), 0
    for kept in sessions.unfinished():
        if kept.day.date < today:  # the prices stopped before its end
            session = sessions.get(kept.session)
            assert session
            end = datetime.combine(kept.day.date, clock_time(23, 59), INDIA)
            done += _work_out(sessions, store, session, end, kept)
    if until is None:
        return done
    for session in sessions.all():
        kept_today = sessions.day(session.id, until.date())
        going_on = kept_today is not None and not kept_today.over
        if session.stopped_at and not going_on or session.started_at > until:
            continue
        if kept_today is None and not _is_open(Backtest(store, session.spec), until.date()):
            continue
        if kept_today is None or going_on and kept_today.until < until:
            done += _work_out(sessions, store, session, until, kept_today)
    return done


def _is_open(test: Backtest, day: date) -> bool:
    try:
        return bool(test.trading_days(day, day))
    except RuleMissing:
        return True  # the day itself then says which rule is missing


def _work_out(sessions: Sessions, store: Store, session: Session, until: datetime, kept: PaperDay | None) -> bool:
    try:
        with sessions.hold(session.id):
            sessions.keep(worked_out(sessions, store, session, until, kept))
        sessions.fault(session.id, "")
        return True
    except psycopg.OperationalError:
        raise  # the database is away: it goes on when that is back
    except Exception as e:  # one session's fault must not stop the others
        log.exception("paper session %s failed", session.id)
        sessions.fault(session.id, f"{type(e).__name__}: {e}"[:300])
        return False


def worked_out(sessions: Sessions, store: Store, session: Session, until: datetime, kept: PaperDay | None) -> PaperDay:
    """The session's day with the prices up to `until`."""
    day = until.date()
    since = session.started_at if session.started_at.date() == day else None
    found, strategy = Backtest(store, session.spec).follow(day, until, since=since,
                                                           by_hand=sessions.orders(session.id, day))
    note = kept.note if kept else ""
    if kept and found.trades[:len(kept.day.trades)] != kept.day.trades:
        note = CHANGED
        log.warning("paper session %s, %s: %s", session.id, day, note)
    whole = found.unseen <= settings.fills().most_unseen_minutes
    return PaperDay(session.id, until, found.state not in (BEFORE, OPEN), whole, found, _open(strategy), note, "")


def _open(strategy: Strategy | None) -> tuple[OpenLeg, ...]:
    if strategy is None or strategy.cycle is None:
        return ()
    return tuple(OpenLeg(right, leg.sold, leg.stop, strategy.marks[right])
                 for right, leg in strategy.cycle.legs.items() if leg.is_open)


# --- afterwards: does the backtest of that day say the same?

def compare(sessions: Sessions, store: Store) -> int:
    """Days that are over are compared with their backtest as soon as their prices were checked."""
    done = 0
    for kept in sessions.not_compared():
        session = sessions.get(kept.session)
        if session and coverage.one_day(store, session.spec.underlying, kept.day.date).state != coverage.MISSING:
            sessions.compare(session.id, kept.day.date, compared(sessions, store, session, kept.day))
            done += 1
    return done


def compared(sessions: Sessions, store: Store, session: Session, paper: Day) -> str:
    """One of the words above; "other" with the paise the backtest made."""
    if sessions.orders(session.id, paper.date):
        return BY_HAND
    if session.started_at.date() == paper.date and session.started_at.time() > session.spec.entry_time:
        return STARTED_LATE
    again = Backtest(store, session.spec).day(paper.date)
    if again.trades == paper.trades:
        return SAME
    return NEAR if _near(paper.trades, again.trades) else f"{OTHER} {again.net}"


def _near(paper: Sequence[Trade], again: Sequence[Trade]) -> bool:
    chosen = settings.trading()
    return len(paper) == len(again) and all(
        (a.right, a.side, a.reason) == (b.right, b.side, b.reason) and abs(a.price - b.price) <= chosen.paper_rupees
        and abs(a.at - b.at).total_seconds() <= chosen.paper_minutes * 60 for a, b in zip(paper, again, strict=True))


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
    live = Path(os.environ["OD_LIVE"]) if os.environ.get("OD_LIVE") else None  # today's prices, handed in (P-01)
    sessions, store = Sessions(os.environ["OD_DATABASE_URL"]), Store(Path(os.environ["OD_PRICES"]), also=live)
    sessions.create_schema()
    parent = os.getppid()
    with sessions.only_runner() as mine:
        if not mine:
            return 0
        feed, began = the_feed(env.current(), sessions, live or store.root, os.environ.get("OD_REPLAY"))
        builder = Builder(live) if live and feed.name == "live" else None
        while os.getppid() == parent:  # the app that started it is still there
            if builder:
                builder.build(feed.now())
            now, until = feed.now(), feed.until()
            sessions.look(Seen(feed.name, began, now, until, datetime.now(UTC)))
            if not look(sessions, store, feed):
                compare(sessions, store)
            time.sleep(PAUSE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
