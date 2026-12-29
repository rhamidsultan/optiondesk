"""How far the stored prices of each day can be trusted: complete, thin or missing (PBI F-11, #12; DATA-09).

    coverage(store, "NIFTY", first, last)       # one Day for each trading day, in order

It only reads the reports of the quality check (F-10): a day without one is missing, and so is a day whose prices
changed since its check, because an import was stopped or is still running. Three shares are looked at: of
the index's minutes, of the option prices near the money, and of the prices at the money itself, where a straddle is
sold. A day is complete when all three have at least `coverage_complete_pct` of the prices they should have, thin when
all have at least `coverage_thin_pct`. A day that would be complete is only thin when a price is wrong (WRONG) or
India VIX, which the straddle's day filter needs, is not complete. The exact share decides; what is shown is cut to
one decimal, so 98.96% never looks like 99%.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, timedelta
from fractions import Fraction
from pathlib import Path
from typing import Any

from optiondesk import calendar as trading_calendar
from optiondesk import rules, settings
from optiondesk.calendar import Calendar
from optiondesk.prices import importer
from optiondesk.prices.quality import Report, report_path
from optiondesk.prices.store import Store
from optiondesk.rules import Rules
from optiondesk.settings import Prices

COMPLETE, THIN, MISSING = "complete", "thin", "missing"
# Faults of prices that are there; "missing" is in the shares, and a price outside the session is not used by anything.
WRONG = frozenset({"flat", "not_positive", "high_low", "duplicate", "below_intrinsic", "parity", "index_apart",
                   "shifted", "spike", "expired"})
PARTS = ("spot", "options", "money")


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


def wrong(report: Report) -> int:
    """How many prices the check found wrong, the future left out: the straddle does not use it."""
    return sum(i["count"] for i in report["issues"] if i["label"] == "fault" and i["kind"] in WRONG
               and not i["instrument"].endswith(" futures"))


def classify(report: Report, chosen: Prices) -> tuple[str, list[str]]:
    if "coverage" not in report:
        return MISSING, ["not_known"]  # the hours of that day are not in the tables, so nothing can be expected
    shares = {name: share(report["coverage"][name]) for name in (*PARTS, "vix")}
    complete, thin = (Fraction(str(p)) for p in (chosen.coverage_complete_pct, chosen.coverage_thin_pct))
    lowest, faults = min(shares[name] for name in PARTS), wrong(report)
    state = COMPLETE if lowest >= complete else THIN if lowest >= thin else MISSING
    if state == COMPLETE and (faults or shares["vix"] < complete):
        state = THIN
    reasons = [f"{name}_pct={cut(value)}" for name, value in shares.items() if value < complete]
    return state, [*reasons, *([f"faults={faults}"] if faults else [])]


def unchecked(store: Store) -> frozenset[str]:
    """Days an import has touched and the check has not seen since."""
    return frozenset(importer.read_log(store).get("to_check", []))


WORDS = {"spot_pct": "only {}% of the index's minutes", "options_pct": "only {}% of the option prices",
         "money_pct": "only {}% of the prices at the money", "vix_pct": "only {}% of India VIX",
         "faults": "prices that look wrong: {}", "no_report": "they are not checked yet",
         "not_known": "the trading hours of the day are not known"}


def in_words(found: Day) -> list[str]:
    """The reasons as the pages say them."""
    out = []
    for reason in found.reasons:
        name, _, value = reason.partition("=")
        out.append(WORDS[name].format(value))
    return out


def one_day(store: Store, underlying: str, day: date, chosen: Prices | None = None,
            waiting: frozenset[str] | None = None) -> Day:
    """A report that is not there, is damaged, has the form of an older version or was made before the prices changed is
    no report."""
    if str(day) in (unchecked(store) if waiting is None else waiting):
        return Day(day, MISSING, ["no_report"])
    own = report_path(store, underlying, day)  # today's prices beside the history have reports of their own
    found = [_reported(root / own.relative_to(store.root), day, chosen) for root in store.roots]
    return next((d for d in found if d.state != MISSING), found[0])


def _reported(path: Path, day: date, chosen: Prices | None) -> Day:
    try:
        report: Report = json.loads(path.read_text())
        if report["date"] != str(day):
            raise ValueError(f"{day}: this is the report of {report['date']}")
        return Day(day, *classify(report, chosen or settings.prices()), report)
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        return Day(day, MISSING, ["no_report"])


def coverage(store: Store, underlying: str, first: date, last: date, *, table: Rules | None = None,
             days: Calendar | None = None, chosen: Prices | None = None) -> list[Day]:
    """Raises RuleMissing when the tables cannot say which days were open."""
    table, days = table or rules.current(), days or trading_calendar.current()
    out, day, waiting = [], first, unchecked(store)
    while day <= last:
        if days.is_trading(str(table.get("index_exchange", underlying, on=day)), day):
            out.append(one_day(store, underlying, day, chosen, waiting))
        day += timedelta(days=1)
    return out
