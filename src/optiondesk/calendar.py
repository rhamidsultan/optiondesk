"""Trading days and session times by date (PBI F-03, #3; MKT-03, MKT-11).

    from optiondesk import calendar
    calendar.is_trading("NSE", d)
    calendar.session("NSE", "FO", d).windows      # ((09:15, 15:45),) today; two windows on a split session
    calendar.contract_close("NSE", expiry, d)     # when an index contract stops that day: earlier on its expiry day

A year without a holiday list, or a session whose times are not in the tables, raises RuleMissing: "not known" is never
taken for "open". CM times are those of the stocks in NIFTY (all have F&O): from 3 Aug 2026 they stop before the
closing auction (at 15:15, from 7 Dec 2026 at 15:30), and the index is frozen from then. An index contract stops earlier
than the others on the day it expires: `close_expiring`, 15:30 from 7 Dec 2026. The F&O pre-open is for futures only and
is not in the tables.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

from optiondesk import rules
from optiondesk.reference import DATA, TableError, load_table
from optiondesk.rules import RuleMissing, Rules

SEGMENTS = ("CM", "FO")
OPEN_KINDS = ("budget", "muhurat", "other")
KINDS = (*OPEN_KINDS, "mock")
Window = tuple[time, time]


@dataclass(frozen=True)
class Holiday:
    name: str
    source: str


class NotTradingDay(ValueError):
    """The market is closed that day, so there is no session to describe."""


@dataclass(frozen=True)
class Session:
    kind: str  # regular, budget, muhurat or other
    windows: tuple[Window, ...]
    pre_open: time | None = None  # start of the pre-open; None = not in the tables, not "there is none"
    auction: Window | None = None  # closing auction
    index_frozen_from: time | None = None
    close_expiring: time | None = None  # F&O: when index contracts that expire this day stop; None = not in the tables

    @property
    def open(self) -> time:
        return self.windows[0][0]

    @property
    def close(self) -> time:
        return self.windows[-1][1]


def _table(path: Path, columns: tuple[str, ...], dates: tuple[str, ...]) -> list[dict[str, Any]]:
    out = load_table(path, dates)
    if out and set(out[0]) != set(columns):
        raise TableError(f"{path.name}:1: the columns must be {', '.join(columns)}")
    return out


class Calendar:
    def __init__(self, folder: Path, times: Callable[[], Rules]) -> None:
        self._times = times
        self._years: dict[tuple[str, int], str] = {}  # -> source
        for r in _table(folder / "years.csv", ("exchange", "year", "first_day", "last_day", "source"),
                        ("first_day", "last_day")):
            year = r["first_day"].year
            if (r["first_day"], r["last_day"]) != (date(year, 1, 1), date(year, 12, 31)) or r["year"] != str(year):
                raise TableError(f"years.csv: {r['exchange']} {r['year']}: a holiday list covers one whole year")
            self._years[r["exchange"], year] = r["source"]
        self._holidays: dict[tuple[str, date], Holiday] = {}
        for r in _table(folder / "holidays.csv", ("exchange", "date", "name", "source"), ("date",)):
            day = (r["exchange"], r["date"])
            self._known(*day, "holidays.csv")
            if day in self._holidays:
                raise TableError(f"holidays.csv: {day[0]} {day[1]} is there twice")
            if day[1].weekday() >= 5:
                raise TableError(f"holidays.csv: {day[0]} {day[1]} is a weekend day, closed anyway")
            self._holidays[day] = Holiday(r["name"], r["source"])
        for exchange, year in sorted(set(self._years) - {(e, d.year) for e, d in self._holidays}):
            raise TableError(f"holidays.csv: {exchange} {year} is in years.csv but has no holidays")  # all days open?
        self._kind: dict[tuple[str, date], str] = {}
        self._windows: dict[tuple[str, date, str], list[Window]] = defaultdict(list)
        self._pre_open: dict[tuple[str, date, str], time] = {}
        self._special_source: dict[tuple[str, date, str], str] = {}
        for r in _table(folder / "special_sessions.csv",
                        ("exchange", "date", "kind", "segment", "pre_open", "open", "close", "source"), ("date",)):
            self._special(r)

    def _known(self, exchange: str, day: date, table: str) -> None:
        if (exchange, day.year) not in self._years:
            raise TableError(f"{table}: {exchange} {day}: years.csv has no holiday list for that year")

    def _special(self, r: dict[str, Any]) -> None:
        exchange, day, kind, segment = r["exchange"], r["date"], r["kind"], r["segment"]
        where = f"special_sessions.csv: {exchange} {day} {segment}"
        self._known(exchange, day, "special_sessions.csv")
        if kind not in KINDS or segment not in SEGMENTS:
            raise TableError(f"{where}: kind must be one of {', '.join(KINDS)}, segment one of {', '.join(SEGMENTS)}")
        if self._kind.setdefault((exchange, day), kind) != kind:
            raise TableError(f"{where}: two kinds for one day")
        if day.weekday() < 5 and (exchange, day) not in self._holidays:
            raise TableError(f"{where}: an ordinary trading day; changed times belong in rules/sessions.csv")
        try:
            window = (rules.PARSERS["time"](r["open"]), rules.PARSERS["time"](r["close"]))
            pre_open = rules.PARSERS["time"](r["pre_open"]) if r["pre_open"] else None
        except ValueError as e:
            raise TableError(f"{where}: {e}") from e
        start, end = window
        assert isinstance(start, time) and isinstance(end, time)
        windows = self._windows[exchange, day, segment]
        if start >= end or windows and start <= windows[-1][1]:
            raise TableError(f"{where}: a session must end after it starts, and follow the one before")
        if isinstance(pre_open, time):
            if windows or pre_open >= start:
                raise TableError(f"{where}: the pre-open belongs before the first session of the day")
            self._pre_open[exchange, day, segment] = pre_open
        windows.append((start, end))
        self._special_source[exchange, day, segment] = r["source"]

    def is_trading(self, exchange: str, day: date) -> bool:
        if isinstance(day, datetime) or not isinstance(day, date):
            raise TypeError("the day must be a date without a time")
        if (exchange, day.year) not in self._years:
            raise RuleMissing("holiday_list", exchange, day)
        kind = self._kind.get((exchange, day))
        if kind in OPEN_KINDS:
            return True
        return kind != "mock" and day.weekday() < 5 and (exchange, day) not in self._holidays

    def is_holiday(self, exchange: str, day: date) -> bool:
        """On the holiday list, even if a Muhurat session is held: an expiry due that day moves (F-04)."""
        self.is_trading(exchange, day)  # refuses a day it cannot know about
        return (exchange, day) in self._holidays

    def holiday(self, exchange: str, day: date) -> Holiday | None:
        self.is_trading(exchange, day)
        return self._holidays.get((exchange, day))

    def covered(self, exchange: str) -> tuple[date, date]:
        """The first and last day with a holiday list; the years between them must all be there."""
        years = sorted(y for e, y in self._years if e == exchange)
        if not years or years[-1] - years[0] != len(years) - 1:
            raise TableError(f"years.csv: the years of {exchange} are missing or have a gap")
        return date(years[0], 1, 1), date(years[-1], 12, 31)

    def list_source(self, exchange: str, day: date) -> str:
        """Where the holiday list of that year comes from."""
        self.is_trading(exchange, day)
        return self._years[exchange, day.year]

    def session_source(self, exchange: str, segment: str, day: date) -> str:
        """Where the times of `session` come from."""
        self.session(exchange, segment, day)
        special = self._special_source.get((exchange, day, segment))
        return special or self._times().row("session_close", f"{exchange}|{segment}", on=day).source

    def is_muhurat(self, exchange: str, day: date) -> bool:
        """An hour of Diwali trading, on a holiday or a weekend; no contract expires in it."""
        self.is_trading(exchange, day)
        return self._kind.get((exchange, day)) == "muhurat"

    def session(self, exchange: str, segment: str, day: date) -> Session:
        if segment not in SEGMENTS:
            raise ValueError(f"segment must be one of {', '.join(SEGMENTS)}, not {segment!r}")
        if not self.is_trading(exchange, day):
            raise NotTradingDay(f"{exchange} is closed on {day}")
        key = f"{exchange}|{segment}"
        kind = self._kind.get((exchange, day))
        table = self._times()

        def at(name: str) -> time:
            value = table.get(name, key, on=day)
            assert isinstance(value, time)
            return value

        def maybe(name: str) -> time | None:
            try:
                return at(name)
            except RuleMissing:
                return None

        start, end = maybe("session_auction_open"), maybe("session_auction_close")
        if (start is None) != (end is None):
            raise RuleMissing("session_auction_open" if start is None else "session_auction_close", key, day)
        auction = (start, end) if start and end else None
        if kind:
            windows = self._windows.get((exchange, day, segment))
            if not windows or auction:  # special days have no column for an auction, so its times are not known
                raise RuleMissing("special_session", key, day)
            return Session(kind, tuple(windows), self._pre_open.get((exchange, day, segment)))
        times = [maybe("session_pre_open"), at("session_open"), at("session_close"), start, end]
        in_order = [t for t in times if t is not None]
        if in_order != sorted(in_order) or times[1] == times[2] or auction and start == end:
            raise TableError(f"sessions of {key} on {day} are out of order: {', '.join(map(str, in_order))}")
        expiring = maybe("session_close_expiring")
        if expiring and not at("session_open") < expiring <= at("session_close"):
            raise TableError(f"session_close_expiring of {key} on {day} is {expiring}, outside the session")
        return Session("regular", ((at("session_open"), at("session_close")),), times[0], auction,
                       auction[0] if auction else None, expiring)

    def contract_close(self, exchange: str, expiry: date, day: date) -> time:
        """When the index contract expiring on `expiry` stops trading on `day`. Anything that prices, fills or records a
        contract asks this, not the F&O close: since 7 Dec 2026 a contract stops 15 minutes earlier on its last day."""
        if day > expiry:
            raise ValueError(f"on {day} the contract expiring {expiry} no longer exists")
        session = self.session(exchange, "FO", day)
        if day < expiry or session.kind != "regular":
            return session.close
        if session.close_expiring is None:
            raise RuleMissing("session_close_expiring", f"{exchange}|FO", day)
        return session.close_expiring

    def previous_trading_day(self, exchange: str, day: date) -> date:
        """The last trading day before `day`."""
        day -= timedelta(days=1)
        while not self.is_trading(exchange, day):
            day -= timedelta(days=1)
        return day

    def next_trading_day(self, exchange: str, day: date) -> date:
        """The first trading day after `day`."""
        day += timedelta(days=1)
        while not self.is_trading(exchange, day):
            day += timedelta(days=1)
        return day

    def square_off(self, broker: str, segment: str, day: date, exchange: str = "NSE") -> rules.Rule:
        """The broker's own intraday square-off that day: `.value` is the time, `.source` where it comes from.

        Published for ordinary hours, so a Muhurat or split day raises.
        """
        if not self.is_trading(exchange, day):
            raise NotTradingDay(f"{exchange} is closed on {day}")
        if self._kind.get((exchange, day), "budget") != "budget":
            raise RuleMissing("square_off", f"{broker}|{segment}", day)
        return self._times().row("square_off", f"{broker}|{segment}", on=day)


@lru_cache(maxsize=1)
def current() -> Calendar:
    return Calendar(DATA / "calendar", rules.current)


def is_trading(exchange: str, day: date) -> bool:
    return current().is_trading(exchange, day)


def is_holiday(exchange: str, day: date) -> bool:
    return current().is_holiday(exchange, day)


def session(exchange: str, segment: str, day: date) -> Session:
    return current().session(exchange, segment, day)


def contract_close(exchange: str, expiry: date, day: date) -> time:
    return current().contract_close(exchange, expiry, day)


def previous_trading_day(exchange: str, day: date) -> date:
    return current().previous_trading_day(exchange, day)


def square_off(broker: str, segment: str, day: date) -> rules.Rule:
    return current().square_off(broker, segment, day)
