"""How far the stored prices of each day can be trusted: complete, thin or missing (PBI F-11, #12; DATA-09).

    coverage(store, "NIFTY", first, last)       # one Day for each trading day, in order

It only reads the reports of the quality check (F-10): a day without one is missing. A day is complete when both the
index and the options have at least `coverage_complete_pct` of the prices they should have, thin when both have at least
`coverage_thin_pct`. The exact share decides; what is shown is cut to one decimal, so 98.96% never looks like 99%.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from typing import Any

from optiondesk import calendar as trading_calendar
from optiondesk import rules, settings
from optiondesk.calendar import Calendar
from optiondesk.prices.quality import Report, report_path
from optiondesk.prices.store import Store
from optiondesk.rules import Rules
from optiondesk.settings import Prices

COMPLETE, THIN, MISSING = "complete", "thin", "missing"


@dataclass(frozen=True)
class Day:
    date: date
    state: str
    reasons: list[str] = field(default_factory=list)
    report: Report | None = None

    def as_json(self) -> dict[str, Any]:
        return {"date": str(self.date), "state": self.state, "reasons": self.reasons}


def share(part: dict[str, Any]) -> Fraction:
    """Percent of the expected prices that are there; when none could be expected, none are."""
    return Fraction(100 * part["present"], part["expected"]) if part["expected"] else Fraction(0)


def cut(percent: Fraction) -> str:
    """One decimal, rounded down."""
    tenths = percent.numerator * 10 // percent.denominator
    return f"{tenths // 10}.{tenths % 10}"


def classify(report: Report, chosen: Prices) -> tuple[str, list[str]]:
    if "coverage" not in report:
        return MISSING, ["not_known"]  # the hours of that day are not in the tables, so nothing can be expected
    parts = {"spot_pct": share(report["coverage"]["spot"]), "options_pct": share(report["coverage"]["options"])}
    complete, thin = Fraction(chosen.coverage_complete_pct), Fraction(chosen.coverage_thin_pct)
    state = next((s for s, need in ((COMPLETE, complete), (THIN, thin)) if min(parts.values()) >= need), MISSING)
    return state, [f"{name}={cut(value)}" for name, value in parts.items() if value < complete]


def one_day(store: Store, underlying: str, day: date, chosen: Prices | None = None) -> Day:
    try:
        report: Report = json.loads(report_path(store, underlying, day).read_text())
    except FileNotFoundError:
        return Day(day, MISSING, ["no_report"])
    return Day(day, *classify(report, chosen or settings.prices()), report)


def coverage(store: Store, underlying: str, first: date, last: date, *, table: Rules | None = None,
             days: Calendar | None = None, chosen: Prices | None = None) -> list[Day]:
    """Raises RuleMissing when the tables cannot say which days were open."""
    table, days = table or rules.current(), days or trading_calendar.current()
    out, day = [], first
    while day <= last:
        if days.is_trading(str(table.get("index_exchange", underlying, on=day)), day):
            out.append(one_day(store, underlying, day, chosen))
        day += timedelta(days=1)
    return out
