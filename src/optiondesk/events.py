"""Days with a scheduled event that moves the market (PBI F-16, #48; MKT-08).

    events.on(date(2026, 12, 4))   # [Event("rbi_policy", "RBI policy decision", ...)]

The table has the RBI's policy decisions, Union Budgets and results of general elections: known before the day, unlike
the halts in calendar/market_events.csv. It says from when to when it is complete; outside that time `on` raises, so
that a day nobody looked at is never taken for a quiet one.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from optiondesk.reference import TableError, load_table

DATA = Path(__file__).parent / "reference_data" / "events"
KINDS = ("rbi_policy", "budget", "election")


class NotCovered(LookupError):
    """The event calendar does not reach that day."""


@dataclass(frozen=True)
class Event:
    kind: str
    title: str
    source: str


class Events:
    def __init__(self, folder: Path) -> None:
        known = load_table(folder / "known.csv", ("first_day", "last_day"))
        if len(known) != 1 or known[0]["first_day"] > known[0]["last_day"]:
            raise TableError("known.csv: it needs one line, from a first to a last day")
        self.first, self.last = known[0]["first_day"], known[0]["last_day"]
        self._days: dict[date, list[Event]] = {}
        for r in load_table(folder / "scheduled.csv", ("date",)):
            event, found = Event(r["kind"], r["title"], r["source"]), self._days.setdefault(r["date"], [])
            if event.kind not in KINDS or not event.title or r["exchange"] != "ALL":
                raise TableError(f"scheduled.csv: {r['date']}: the kind must be one of {', '.join(KINDS)}, for ALL, "
                                 "with a title")
            if not self.first <= r["date"] <= self.last or event.kind in {e.kind for e in found}:
                raise TableError(f"scheduled.csv: {r['date']}: twice, or outside the days known.csv names")
            found.append(event)

    def on(self, day: date) -> list[Event]:
        if not self.first <= day <= self.last:
            raise NotCovered(f"the event calendar goes from {self.first} to {self.last}, not to {day}")
        return list(self._days.get(day, []))


@lru_cache(maxsize=1)
def current() -> Events:
    return Events(DATA)


def on(day: date) -> list[Event]:
    return current().on(day)
