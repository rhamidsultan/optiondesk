"""Expiry dates from dated rules, moved for holidays (PBI F-04, #4; MKT-04).

    from optiondesk.expiries import expiries
    expiries("NIFTY", on=d)          # every weekly and monthly expiry in [d, d + 90 days], in date order

The weekday comes from the rule in force on the day the contract is due; the last such weekday of a month is the monthly
expiry, the others are weekly. An expiry due on a holiday moves to the trading day before it, and a holiday with a
Muhurat session is still a holiday.

These are the dates on which contracts did expire, or are due to by today's rules and holidays. A change announced later
is already in them: the June 2023 contract was due on 29 June until that became a holiday, and is 28 June here for any
earlier day too (`due` keeps the day by the rule). They are worked out, not read from the exchange, so a date here does
not say the contract was already listed on that day.
"""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from optiondesk import calendar as trading_calendar
from optiondesk import rules
from optiondesk.calendar import Calendar
from optiondesk.reference import TableError
from optiondesk.rules import RuleMissing, Rules

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday")
NONE = "none"  # the rule for an index without weekly contracts
WEEK = timedelta(days=7)
Day = date  # the class below has a field called date


@dataclass(frozen=True, order=True)
class Expiry:
    date: Day
    kind: str  # weekly or monthly
    due: Day  # the day by the rule, before moving for a holiday


def _falls_due(table: Rules, kind: str, index: str, day: date) -> bool:
    row = table.row(f"expiry_day_{kind}", index, on=day)
    if row.value not in (*DAYS, NONE):
        raise TableError(f"{row.where}: {row.value!r} is not one of {', '.join((*DAYS, NONE))}")
    return row.value != NONE and DAYS.index(str(row.value)) == day.weekday()


def _moved(days: Calendar, exchange: str, due: date) -> date:
    """`due`, or the nearest earlier day with a full or special session that is not a Muhurat session."""
    day = due
    while days.is_holiday(exchange, day) or not days.is_trading(exchange, day) or days.is_muhurat(exchange, day):
        day -= timedelta(days=1)
    return day


def _may_be_open(days: Calendar, exchange: str, day: date) -> bool:
    try:
        return days.is_trading(exchange, day) and not days.is_holiday(exchange, day)
    except RuleMissing:
        return day.weekday() < 5


def _one_monthly(table: Rules, index: str, day: date) -> None:
    """A weekday that changes in the last week of a month could give that month no monthly expiry, or two."""
    last = (day.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    week = [last - timedelta(days=n) for n in range(7)]
    try:
        if any(table.get("expiry_day_monthly", index, on=d) == NONE for d in week):
            return
        count = sum(_falls_due(table, "monthly", index, d) for d in week)
    except RuleMissing:
        return  # the rule starts or stops here; the days without one raise when they are asked for
    if count != 1:
        raise TableError(f"expiry_day_monthly/{index} changes in the last week of {day:%Y-%m}, "
                         f"which then has {count} monthly expiries")


def _due(table: Rules, index: str, day: date, end: date) -> Iterator[tuple[str, date]]:
    month = None
    while day <= end:
        if month != (day.year, day.month):
            month = day.year, day.month
            _one_monthly(table, index, day)
        if _falls_due(table, "monthly", index, day) and (day + WEEK).month != day.month:
            yield "monthly", day
        elif _falls_due(table, "weekly", index, day):
            yield "weekly", day
        day += timedelta(days=1)


def expiries(index: str, *, on: date, horizon_days: int = 90, table: Rules | None = None,
             days: Calendar | None = None) -> list[Expiry]:
    """Raises RuleMissing when the rule or the holiday list of any day needed is not in the tables."""
    if isinstance(on, datetime) or not isinstance(on, date):
        raise TypeError("on= must be a date without a time")
    if horizon_days < 0:
        raise ValueError("horizon_days cannot be negative")
    table, days = table or rules.current(), days or trading_calendar.current()
    exchange = str(table.get("index_exchange", index, on=on))
    end = on + timedelta(days=horizon_days)
    days.is_trading(exchange, end)  # refuses a period that runs past the last holiday list
    found: dict[date, Expiry] = {}
    for kind, due in _due(table, index, on, end + WEEK):  # one due just after the end can move back into the period
        try:
            day = _moved(days, exchange, due)
        except RuleMissing:
            between = (end + timedelta(days=n) for n in range(1, (due - end).days))
            if any(_may_be_open(days, exchange, d) for d in between):
                continue  # next year's list is not out; the expiry would have to skip every working day in between
            raise
        if on <= day <= end:
            other = found.setdefault(day, Expiry(day, kind, due))
            if other.due != due:
                raise TableError(f"{index}: the contracts due on {other.due} and {due} both expire on {day}")
    return sorted(found.values())
