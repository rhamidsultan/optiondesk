"""What paper trading still lacks for the next trading day, and what to do about it (PBI #224, part of #105).

Shown before the entry time of a trading day, after its close, and on days without trading.
"""
from __future__ import annotations

import html
from collections.abc import Sequence
from datetime import date, datetime, time, timedelta

from optiondesk import calendar as trading_calendar
from optiondesk import events
from optiondesk.backtest.engine import Backtest
from optiondesk.paper.sessions import Seen, Session
from optiondesk.prices.store import INDIA, Store
from optiondesk.rules import RuleMissing
from optiondesk.spec import Spec
from optiondesk.web.parts import card
from optiondesk.web.rules_page import day_text

EXCHANGE, SEGMENT = "NSE", "FO"
HEARD = timedelta(minutes=10)  # the program that sends the prices asks once a minute
GONE = timedelta(seconds=30)  # the runner looks twice a second
FIRST = timedelta(minutes=3)  # after the opening the first minute has come
CHECKED = timedelta(hours=1)  # after the close the day is checked within this time
SEND = "bash ~/Trading/optiondesk/deploy/send-prices.command"
FORWARD = "bash ~/Trading/optiondesk/deploy/forward-prices.command"
Key = tuple[datetime, datetime | None] | None  # (made, last used) of the key that today's prices come with


def _run(command: str, when: str) -> str:
    """Ends with the command, which stands on a line of its own."""
    return f"{when} open Terminal on the Mac and run:<code>{command}</code>"


def _names(some: Sequence[Session]) -> str:
    return " and ".join(html.escape(s.name) for s in some)


def _day(now: datetime, entry: time) -> date | None:
    """Which day to get ready for; None while the market is open and the entry time is over."""
    calendar, today = trading_calendar.current(), now.date()
    if calendar.is_trading(EXCHANGE, today):
        if now.time() < entry:
            return today
        if now.time() < calendar.session(EXCHANGE, SEGMENT, today).close:
            return None
    return calendar.next_trading_day(EXCHANGE, today)


def _runner(running: Sequence[Session], seen: Seen | None, now: datetime) -> list[str]:
    """What would stop the sessions whatever the prices are."""
    out = [] if seen and now - seen.seen_at <= GONE else ["Paper trading is not running on the server. Tell Claude."]
    return out + [f"{html.escape(s.name)} cannot be worked out now. Tell Claude." for s in running if s.fault]


def _closes(store: Store | None, running: Sequence[Session], day: date, now: datetime) -> str:
    """The closing prices that the day filters compare with."""
    if not store:
        return "There are no stored prices on this server."
    lacking = {s.id: Backtest(store, s.spec).lacks(day) for s in running}
    names = sorted({name for found in lacking.values() for name in found} if running else
                   Backtest(store, Spec()).lacks(day))
    if not names:
        return ""
    calendar = trading_calendar.current()
    before = calendar.previous_trading_day(EXCHANGE, day)
    what = f"The closing prices of {day_text(before, year=False)} are missing: {' and '.join(names)}."
    ended = datetime.combine(before, calendar.session(EXCHANGE, SEGMENT, before).close, INDIA)
    if now < ended + CHECKED:
        return f"{what} They are checked within an hour after the close; look again then."
    stops = [s for s in running if lacking[s.id]]
    who = f"{_names(stops)} will sell nothing" if stops else "a session with the usual settings sells nothing"
    return (f"{what} Without them {who} on {day_text(day, year=False)}. {_run(SEND, 'To bring them in,')}"
            "If they are still missing afterwards, tell Claude.")


def _prices(key: Key, seen: Seen | None, day: date, now: datetime) -> str:
    """Whether today's prices will come, and from the first minutes of the market on whether they do."""
    opened = day == now.date() and now.time() >= trading_calendar.current().session(EXCHANGE, SEGMENT, day).open
    if key and key[1] and now - key[1] <= HEARD:
        first = datetime.combine(day, trading_calendar.current().session(EXCHANGE, SEGMENT, day).open, INDIA)
        if opened and now >= first + FIRST and seen and seen.until is None:
            return ("The connection is there, but no price of today has come. See whether Algo Lab is logged in to "
                    "Zerodha and records.")
        return ""
    if not key:
        when = "After the close," if opened else "While the market is closed,"
        return f"The live prices are not switched on. {_run(FORWARD, when)}"
    made, used = key
    last = f"last came {_ago(now - used)}" if used else f"never came since they were switched on {_ago(now - made)}"
    if opened:
        return (f"The live prices {last}. The program keeps trying, and when it is back it sends what was missed today. "
                f"{_run(FORWARD, 'If it stays away, after the close')}")
    return (f"The live prices {last}. While they are connected they are heard every minute, also at night. "
            f"{_run(FORWARD, 'To connect them again while the market is closed,')}")


def _ago(passed: timedelta) -> str:
    minutes = int(passed.total_seconds() // 60)
    count, unit = (minutes, "minute") if minutes < 120 else (minutes // 60, "hour") if minutes < 2880 else (
        minutes // 1440, "day")
    return f"{count} {unit}{'' if count == 1 else 's'} ago"


def _event(day: date) -> str | None:
    """What is scheduled on the day; None when the list of event days ends before it."""
    try:
        return " and ".join(e.title for e in events.on(day))
    except events.NotCovered:
        return None


def body(store: Store | None, every: Sequence[Session], seen: Seen | None, key: Key, now: datetime) -> str:
    if seen and seen.name.startswith("replay "):
        return ""
    now, running = now.astimezone(INDIA), sorted((s for s in every if not s.stopped_at),
                                                 key=lambda s: (s.spec.entry_time, s.id))
    try:
        day = _day(now, running[0].spec.entry_time if running else Spec().entry_time)
        if not day:
            return ""
        title, event = day_text(day, year=False), _event(day)
        skipping = [s for s in running if s.spec.skip_events]
        idle = skipping if event else []
        sells = [s for s in running if s not in idle]
        todo = [*_runner(running, seen, now), _closes(store, sells, day, now) if sells or not running else "",
                _prices(key, seen, day, now)]
    except RuleMissing:
        return card("<p>The calendar of trading days ends. Tell Claude.</p>", "The next trading day")
    if event is None and skipping:
        todo.append(f"The list of event days ends before {title}: {_names(skipping)} will sell nothing. Tell Claude.")
    if not running:
        todo.append(f"No session runs. Start one below, before {Spec().entry_time:%H:%M} IST on that day.")
    note = f"<p>Event day, {event}: {_names(idle)} will sell nothing, as set.</p>" if idle else ""
    todo = [line for line in todo if line]
    if todo:
        return card(f"<ul>{''.join(f'<li>{line}</li>' for line in todo)}</ul>{note}", f"Not ready for {title} yet")
    if not sells:
        return card(note, f"Nothing is sold on {title}")
    who = ", ".join(f"{html.escape(s.name)} sells at {s.spec.entry_time:%H:%M}" for s in sells)
    return card(f"<p><strong>Everything is there.</strong> {who} IST, if the day filters allow it. The day's prices "
                f"start at {trading_calendar.current().session(EXCHANGE, SEGMENT, day).open:%H:%M}.</p>{note}",
                f"Ready for {title}")
