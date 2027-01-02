"""What is worth a message, worked out from what the other parts keep (#229). Looked at again and again, the same event
gives the same key, so it is told once, also after a restart."""
from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime, time, timedelta
from itertools import groupby

from optiondesk import calendar as trading_calendar
from optiondesk.alerts.store import INFO, WARNING, Event
from optiondesk.backtest.engine import LEFT, TRADED
from optiondesk.backtest.leg import REENTERED
from optiondesk.backtest.session import DAY_STOP, DAY_TARGET, SELL, Trade
from optiondesk.numbers import indian
from optiondesk.paper.feed import lag
from optiondesk.paper.ready import EXCHANGE, SEGMENT, Key, Ready, find
from optiondesk.paper.sessions import PaperDay, Seen, Session
from optiondesk.prices.store import INDIA, Store
from optiondesk.rules import RuleMissing
from optiondesk.words import day_text, signed_text

log = logging.getLogger("optiondesk.alerts")
FRESH = timedelta(minutes=10)  # an older trade is no news
GONE = "gone"
SILENT = timedelta(seconds=60)  # a runner that looks twice a second is gone by then
STOPPED = timedelta(minutes=1)  # prices this far behind, beyond the minute that is going on
SETTLED = timedelta(minutes=3)  # after the opening
EVENING, MORNING, NOON = time(19, 0), time(8, 15), time(12, 0)
LEGS = {"CE": "call", "PE": "put"}
Today = Sequence[tuple[Session, PaperDay | None]]


def market_is_open(now: datetime) -> bool:
    """Long enough open for prices to be there, and not closed yet."""
    now, calendar = now.astimezone(INDIA), trading_calendar.current()
    try:
        if not calendar.is_trading(EXCHANGE, now.date()):
            return False
        hours = calendar.session(EXCHANGE, SEGMENT, now.date())
    except RuleMissing:
        return False
    return datetime.combine(now.date(), hours.open, INDIA) + SETTLED <= now < datetime.combine(now.date(), hours.close,
                                                                                              INDIA)


def _did(t: Trade, strike: int | None) -> str:
    what = f"Sold the {indian(strike or 0)} {LEGS[t.right]}{' again' if t.reason == REENTERED else ''}" if (
        t.side == SELL) else f"Bought back the {indian(strike or 0)} {LEGS[t.right]} ({t.reason})"
    return f"{what} at ₹{t.price:,.2f}"


def _trades(session: Session, kept: PaperDay, now: datetime) -> list[Event]:
    out = []
    for at, some in groupby(kept.day.trades, key=lambda t: t.at):
        if now - at <= FRESH:
            lines = "\n".join(_did(t, kept.day.strike) for t in some)
            out.append(Event(f"trade:{session.id}:{at:%Y-%m-%d %H:%M}", "trade", INFO,
                             f"{session.name}, {at:%H:%M} IST",
                             f"{lines}\nDay so far: {signed_text(kept.day.net)} after charges.", at))
    return out


def _day(session: Session, kept: PaperDay, now: datetime) -> list[Event]:
    day = kept.day
    if not kept.over or day.state not in (TRADED, LEFT):
        return []
    key, title = f"day:{session.id}:{day.date}", f"{session.name}, {day_text(day.date, year=False)}"
    try:  # a result that comes days later is no news
        at = min(now, datetime.combine(day.date, trading_calendar.current().session(EXCHANGE, SEGMENT, day.date).close,
                                       INDIA))
    except RuleMissing:
        at = now
    if day.state == LEFT:
        return [Event(key, "day", INFO, title, f"Sold nothing: {day.reason}.", at)]
    ended = {DAY_STOP: " It reached its loss limit.", DAY_TARGET: " It reached its profit target."}.get(
        day.trades[-1].reason, "")
    doubt = f" This day does not count: {kept.left_out}." if kept.left_out else ""
    return [Event(key, "day", WARNING if ended and day.net < 0 else INFO, title,
                  f"Done: {signed_text(day.net)} after charges.{ended}{doubt}", at)]


def trouble(today: Today, seen: Seen | None, now: datetime) -> list[Event] | None:
    """What is wrong at this moment; the same trouble has the same key as long as it lasts. None: nobody can tell, or
    nobody waits for prices: no session, the market is closed, or every session's day is over."""
    now = now.astimezone(INDIA)
    if seen and seen.name.startswith("replay "):
        return None
    running = [(s, kept) for s, kept in today if (kept and kept.legs) or not s.stopped_at and not (kept and kept.over)]
    if not running or not market_is_open(now):
        return None
    sold = any(kept and kept.legs for _, kept in running)
    faults = [Event(f"fault:{s.id}", "trouble", WARNING, f"{s.name} cannot be worked out",
                    f"It is tried again every minute. Tell Claude: {s.fault}") for s, _ in running if s.fault]
    if not seen or now - seen.seen_at > SILENT:
        stops = " No stop is watched until it is back; then it makes up for the time in between." if sold else ""
        return [*faults, Event(GONE, "trouble", WARNING, "Paper trading has stopped",
                               f"The program on the server does not answer.{stops}")]
    behind = lag(seen.now, seen.until)
    if seen.until is None or behind and behind > STOPPED:
        last = f"The last ones are of {seen.until:%H:%M} IST." if seen.until else "None of today has come."
        stops = " No stop can be seen until they are back." if sold else ""
        return [*faults, Event("prices", "trouble", WARNING, "The prices have stopped",
                               f"{last}{stops} See whether Algo Lab is logged in and records.")]
    return faults


def _ready(found: Ready | None, now: datetime) -> list[Event]:
    """The evening before and the morning of a trading day; in the morning also that all is well."""
    if not found or not found.day:
        return []
    eve, title = now.date() == found.day - timedelta(days=1), day_text(found.day, year=False)
    when = "evening" if eve and now.time() >= EVENING else "morning" if (
        now.date() == found.day and now.time() >= MORNING) else ""
    if not when:
        return []
    key = f"ready:{found.day}:{when}:{'no' if found.todo else 'yes'}"  # in the morning it is told when that changes
    if found.todo:
        lines = "\n".join(f"• {' '.join(filter(None, (x.text, x.command, x.after)))}" for x in found.todo)
        return [Event(key, "ready", WARNING, f"Not ready for {title}", "\n".join(filter(None, (lines, found.note))))]
    if when == "evening":
        return []
    sells = ", ".join(f"{s.name} sells at {s.spec.entry_time:%H:%M}" for s in found.sells)
    return [Event(key, "ready", INFO, f"Ready for {title}",
                  "\n".join(filter(None, (f"{sells} IST." if sells else "Nothing is sold today.", found.note))))]


def look(store: Store | None, today: Today, seen: Seen | None, key: Key, now: datetime, ready: bool = True,
         late: Today = ()) -> list[Event]:
    """`today`: every session with its day, if it has one. `ready`: also whether the next trading day can come, which
    reads prices and so is not asked every few seconds. `late`: the trading day before, which may have ended late."""
    if seen and seen.name.startswith("replay "):
        return []  # a stored day is shown again: nothing of it happens
    now = now.astimezone(INDIA)
    out = []
    for session, kept in today:
        if kept:
            out += _trades(session, kept, now) + _day(session, kept, now)
    for session, kept in late:
        if kept:
            out += _day(session, kept, now)
    if not ready or not (now.time() >= EVENING or MORNING <= now.time() < NOON):
        return out
    try:
        return out + _ready(find(store, [s for s, _ in today], seen, key, now), now)
    except Exception as e:  # a bad price file must not keep the other messages back
        log.exception("the next trading day cannot be checked")
        return [*out, Event(f"unready:{now.date()}", "trouble", WARNING, "The next trading day cannot be checked",
                            f"The other messages still come. Tell Claude: {type(e).__name__}.")]
