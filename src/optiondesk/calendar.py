"""Trading days and session times by date (PBI F-03, #3; MKT-03, MKT-11).

    from optiondesk import calendar
    calendar.is_trading("NSE", d)
    calendar.session("NSE", "FO", d).windows      # ((09:15, 15:40),); two windows on a split session

A year without a holiday list, or a session whose times are not in the tables, raises RuleMissing: "not known" is never
taken for "open". CM times are those of the stocks in NIFTY (all have F&O): from 3 Aug 2026 they stop at 15:15 and go
into the closing auction, so the index is frozen from then. The F&O pre-open is for futures only and is not in
the tables.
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


class NotTradingDay(ValueError):
    """The market is closed that day, so there is no session to describe."""


@dataclass(frozen=True)
class Session:
    kind: str  # regular, budget, muhurat or other
    windows: tuple[Window, ...]
    pre_open: time | None = None  # start of the pre-open
    auction: Window | None = None  # closing auction
    index_frozen_from: time | None = None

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
        self._years: set[tuple[str, int]] = set()
        for r in _table(folder / "years.csv", ("exchange", "year", "first_day", "last_day", "source"),
                        ("first_day", "last_day")):
            year = r["first_day"].year
            if (r["first_day"], r["last_day"]) != (date(year, 1, 1), date(year, 12, 31)) or r["year"] != str(year):
                raise TableError(f"years.csv: {r['exchange']} {r['year']}: a holiday list covers one whole year")
            self._years.add((r["exchange"], year))
        self._holidays: set[tuple[str, date]] = set()
        for r in _table(folder / "holidays.csv", ("exchange", "date", "name", "source"), ("date",)):
            day = (r["exchange"], r["date"])
            self._known(*day, "holidays.csv")
            if day in self._holidays:
                raise TableError(f"holidays.csv: {day[0]} {day[1]} is there twice")
            if day[1].weekday() >= 5:
                raise TableError(f"holidays.csv: {day[0]} {day[1]} is a weekend day, closed anyway")
            self._holidays.add(day)
        self._kind: dict[tuple[str, date], str] = {}
        self._windows: dict[tuple[str, date, str], list[Window]] = defaultdict(list)
        for r in _table(folder / "special_sessions.csv",
                        ("exchange", "date", "kind", "segment", "open", "close", "source"), ("date",)):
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
        if kind != "mock" and day.weekday() < 5 and (exchange, day) not in self._holidays:
            raise TableError(f"{where}: an ordinary trading day; changed times belong in rules/sessions.csv")
        try:
            window = (rules.PARSERS["time"](r["open"]), rules.PARSERS["time"](r["close"]))
        except ValueError as e:
            raise TableError(f"{where}: {e}") from e
        start, end = window
        assert isinstance(start, time) and isinstance(end, time)
        windows = self._windows[exchange, day, segment]
        if start >= end or windows and start <= windows[-1][1]:
            raise TableError(f"{where}: a session must end after it starts, and follow the one before")
        windows.append((start, end))

    def is_trading(self, exchange: str, day: date) -> bool:
        if isinstance(day, datetime) or not isinstance(day, date):
            raise TypeError("the day must be a date without a time")
        if (exchange, day.year) not in self._years:
            raise RuleMissing("holiday_list", exchange, day)
        kind = self._kind.get((exchange, day))
        if kind in OPEN_KINDS:
            return True
        return kind != "mock" and day.weekday() < 5 and (exchange, day) not in self._holidays

    def session(self, exchange: str, segment: str, day: date) -> Session:
        if segment not in SEGMENTS:
            raise ValueError(f"segment must be one of {', '.join(SEGMENTS)}, not {segment!r}")
        if not self.is_trading(exchange, day):
            raise NotTradingDay(f"{exchange} is closed on {day}")
        key = f"{exchange}|{segment}"
        kind = self._kind.get((exchange, day))
        if kind:
            windows = self._windows.get((exchange, day, segment))
            if not windows:
                raise RuleMissing("special_session", key, day)
            return Session(kind, tuple(windows))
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
        return Session("regular", ((at("session_open"), at("session_close")),), maybe("session_pre_open"), auction,
                       auction[0] if auction else None)

    def previous_trading_day(self, exchange: str, day: date) -> date:
        """The last trading day before `day`."""
        day -= timedelta(days=1)
        while not self.is_trading(exchange, day):
            day -= timedelta(days=1)
        return day

    def square_off(self, broker: str, segment: str, day: date) -> rules.Rule:
        """The broker's own intraday square-off that day: `.value` is the time, `.source` where it comes from."""
        return self._times().row("square_off", f"{broker}|{segment}", on=day)


@lru_cache(maxsize=1)
def current() -> Calendar:
    return Calendar(DATA / "calendar", rules.current)


def is_trading(exchange: str, day: date) -> bool:
    return current().is_trading(exchange, day)


def session(exchange: str, segment: str, day: date) -> Session:
    return current().session(exchange, segment, day)


def previous_trading_day(exchange: str, day: date) -> date:
    return current().previous_trading_day(exchange, day)


def square_off(broker: str, segment: str, day: date) -> rules.Rule:
    return current().square_off(broker, segment, day)
