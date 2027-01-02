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
HEARD = timedelta(minutes=5)  # the program that sends the prices asks once a minute
CHECKED = timedelta(hours=1)  # after the close the day is checked within this time
SEND = "bash ~/Trading/optiondesk/deploy/send-prices.command"
FORWARD = "bash ~/Trading/optiondesk/deploy/forward-prices.command"
Key = tuple[datetime, datetime | None] | None  # (made, last used) of the key that today's prices come with


def _run(command: str, when: str = "") -> str:
    """Ends with the command, which stands on a line of its own."""
    return f"{when or 'To bring them in, '}open Terminal on the Mac and run:<code>{command}</code>"


def _day(now: datetime, entry: time) -> date | None:
    """Which day to get ready for; None while the market is open and the entry time is over."""
    calendar, today = trading_calendar.current(), now.date()
    if calendar.is_trading(EXCHANGE, today):
        if now.time() < entry:
            return today
        if now.time() < calendar.session(EXCHANGE, SEGMENT, today).close:
            return None
    return calendar.next_trading_day(EXCHANGE, today)


def _closes(store: Store | None, specs: Sequence[Spec], day: date, now: datetime) -> str:
    """The closing prices that the day filters compare with."""
    if not store:
        return "There are no stored prices on this server."
    lacking = sorted({name for spec in specs for name in Backtest(store, spec).lacks(day)})
    if not lacking:
        return ""
    calendar = trading_calendar.current()
    before = calendar.previous_trading_day(EXCHANGE, day)
    what = f"The closing prices of {day_text(before, year=False)} are missing: {' and '.join(lacking)}."
    ended = datetime.combine(before, calendar.session(EXCHANGE, SEGMENT, before).close, INDIA)
    if now < ended + CHECKED:
        return f"{what} They are checked within an hour after the close; look again then."
    return f"{what} Without them nothing is sold on {day_text(day, year=False)}. {_run(SEND)}"


def _prices(key: Key, now: datetime) -> str:
    if not key:
        return f"The live prices are not switched on. {_run(FORWARD, 'While the market is closed, ')}"
    made, used = key
    if used and now - used <= HEARD:
        return ""
    last = f"last came {_ago(now - used)}" if used else f"never came since they were switched on {_ago(now - made)}"
    return (f"The live prices {last}. While they are connected they are heard every minute, also at night. "
            f"{_run(FORWARD, 'To connect them again, while the market is closed, ')}")


def _ago(passed: timedelta) -> str:
    minutes = int(passed.total_seconds() // 60)
    count, unit = (minutes, "minute") if minutes < 120 else (minutes // 60, "hour") if minutes < 2880 else (
        minutes // 1440, "day")
    return f"{count} {unit}{'' if count == 1 else 's'} ago"


def _events(running: Sequence[Session], day: date) -> str:
    skipping = " and ".join(html.escape(s.name) for s in running if s.spec.skip_events)
    if not skipping:
        return ""
    try:
        found = events.on(day)
    except events.NotCovered:
        return f"The list of event days ends before. {skipping} will sell nothing. Tell Claude."
    if not found:
        return ""
    return f"It is a day of {' and '.join(e.title for e in found)}: {skipping} will sell nothing, as set."


def body(store: Store | None, every: Sequence[Session], seen: Seen | None, key: Key, now: datetime) -> str:
    if seen and seen.name.startswith("replay "):
        return ""
    now, running = now.astimezone(INDIA), [s for s in every if not s.stopped_at]
    try:
        day = _day(now, min((s.spec.entry_time for s in running), default=Spec().entry_time))
        if not day:
            return ""
        missing = [_closes(store, [s.spec for s in running] or [Spec()], day, now), _prices(key, now),
                   "" if running else "No session runs. Start one below, before "
                                      f"{Spec().entry_time:%H:%M} IST on that day."]
        known = _events(running, day)
    except RuleMissing:
        return card("<p>The calendar of trading days ends. Tell Claude.</p>", "The next trading day")
    todo, title = [line for line in missing if line], day_text(day, year=False)
    notes = f"<p>{known}</p>" if known else ""
    if not todo:
        who = ", ".join(f"{html.escape(s.name)} sells at {s.spec.entry_time:%H:%M}" for s in running)
        return card(f"<p><strong>Everything is there.</strong> {who} IST, if its day filters allow it.</p>{notes}",
                    f"Ready for {title}")
    return card(f"<ul>{''.join(f'<li>{line}</li>' for line in todo)}</ul>{notes}", f"Not ready for {title} yet")
