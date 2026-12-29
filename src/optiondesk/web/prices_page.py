"""Which days have prices a backtest can trust (PBI F-11, #12): a month at a time, and one day in words."""
from __future__ import annotations

import html
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any

from optiondesk import calendar as trading_calendar
from optiondesk import settings
from optiondesk.prices import importer
from optiondesk.prices.coverage import COMPLETE, MISSING, THIN, Day, coverage, cut, share
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import INDIA, Store
from optiondesk.reference import parse_date
from optiondesk.rules import RuleMissing
from optiondesk.web.rules_page import day_text, number

INDEX, EXCHANGE = "NIFTY", "NSE"
UNKNOWN = "not known"
START = '<nav><a href="/">‹ Start</a></nav><h1>Price history</h1>'
NO_PRICES = ('<p class="status closed"><strong>No prices here yet.</strong> They are sent from the Mac: see “Prices” in '
             "docs/STAGING.md.</p>")
NAMES = {"zerodha": "Zerodha", "truedata": "TrueData", "from_1s": "1-second recordings"}
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
KINDS = {"missing": "no price", "outside_session": "a price outside trading hours", "flat": "stood still",
         "not_positive": "a price of zero or less", "high_low": "a high or low that cannot be",
         "duplicate": "the same minute twice", "below_intrinsic": "a price below what it was worth",
         "closed_day": "prices although the market was closed", "expired": "prices after the contract expired"}
SHOWN = 8  # faults listed for a day


def _month(day: date, by: int) -> date:
    months = day.year * 12 + day.month - 1 + by
    return date(months // 12, months % 12 + 1, 1)


def _shown(day: Day) -> tuple[str, str]:
    """(state, mark) as the month shows them; the mark is the lower of the two shares, cut to one decimal."""
    if day.report is None:
        return MISSING, "none"
    if "coverage" not in day.report:
        return UNKNOWN, "?"
    lowest = min(share(day.report["coverage"][k]) for k in ("spot", "options"))
    return day.state, "✓" if day.state == COMPLETE else f"{cut(lowest)}%"


def _cell(day: date, found: Day | None, chosen: date, stored: tuple[date, date]) -> str:
    if not stored[0] <= day <= stored[1]:
        return f'<td><span class="d closed">{day.day}</span></td>'
    if found is None:
        return f'<td><span class="d closed">{day.day}<small aria-label="closed">–</small></span></td>'
    state, mark = _shown(found)
    said = f"{day_text(day)}, {state}{f', {mark}' if mark.endswith('%') else ''}"
    here = ' aria-current="date"' if day == chosen else ""
    return (f'<td><a class="d {state.split()[-1]}" href="/data?date={day}" aria-label="{said}"{here}>{day.day}'
            f"<small>{mark}</small></a></td>")


def _grid(first: date, days: list[Day], chosen: date, stored: tuple[date, date]) -> str:
    found = {d.date: d for d in days}
    shown = 7 if any(d.weekday() >= 5 for d in found) else 5  # a Saturday or Sunday only in a month that traded on one
    end, day, rows = _month(first, 1), first - timedelta(days=first.weekday()), []
    while day < end:
        week = [day + timedelta(days=n) for n in range(shown)]
        if any(d.month == first.month for d in week):
            rows.append("<tr>" + "".join(_cell(d, found.get(d), chosen, stored) if d.month == first.month
                                         else "<td></td>" for d in week) + "</tr>")
        day += timedelta(days=7)
    head = "".join(f'<th scope="col">{w}</th>' for w in WEEKDAYS[:shown])
    return f'<table class="month"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


def _summary(days: list[Day]) -> str:
    count = Counter(_shown(d)[0] for d in days)
    parts = [f"{number(count[s])} {s}" for s in (COMPLETE, THIN, MISSING, UNKNOWN) if count[s]]
    return (f'<p>NIFTY, its options and India VIX, minute by minute, {day_text(days[0].date)} to '
            f'{day_text(days[-1].date)}.</p><p class="status"><strong>{number(len(days))} trading days:</strong> '
            f'{", ".join(parts)}.</p>')


def _legend() -> str:
    s = settings.prices()
    rows = ((COMPLETE, "✓", f"Complete: at least {s.coverage_complete_pct:g}% of the prices are there"),
            (THIN, "%", f"Thin: at least {s.coverage_thin_pct:g}%"), (MISSING, "%", "Missing: less than that"))
    lines = "".join(f'<dt><span class="d {state}" aria-hidden="true">{mark}</span></dt><dd>{text}</dd>'
                    for state, mark, text in rows)
    return (f'<dl class="legend">{lines}</dl><p class="small">Counted each minute: the index, and the calls and puts '
            f"of the nearest expiry, from {s.dq_strikes} strikes below the money to {s.dq_strikes} above.</p>")


def spans(ranges: list[list[str]]) -> str:
    return ", ".join(a if a == b else f'<span class="whole">{a}–{b}</span>' for a, b in ranges)


def _there(part: dict[str, Any], what: str) -> str:
    whole = part["present"] == part["expected"]
    return f"{'All' if whole else f'{cut(share(part))}% of'} {number(part['expected'])} {what}"


def _sources(part: dict[str, Any]) -> str:
    return ", ".join(NAMES.get(s, html.escape(s)) for s in part["sources"]) or "none"


def _faults(report: dict[str, Any]) -> str:
    """The day's faults in words; the options that lack minutes are counted together."""
    lines, options = [], [0, 0]
    for issue in report["issues"]:
        if issue["label"] != "fault":
            continue
        count, name = issue["count"], html.escape(issue["instrument"].replace("INDIAVIX", "India VIX"))
        if issue["kind"] == "missing" and issue["instrument"].endswith((" CE", " PE")):
            options[0] += 1
            options[1] += count
            continue
        times = f"{number(count)} minute{'s' if count != 1 else ''}"
        lines.append(f"<li>{name}: {KINDS.get(issue['kind'], html.escape(issue['kind']))}, {times}, first at "
                     f"{html.escape(issue['example'][11:])}</li>")
    if options[0]:
        lines.insert(0, f"<li>Options near the money: {options[0]} contracts lack a price, {number(options[1])} "
                        "minutes in all</li>")
    if not lines:
        return ""
    more = f"<li>and {len(lines) - SHOWN} more</li>" if len(lines) > SHOWN else ""
    return f'<h3>What is wrong</h3><ul>{"".join(lines[:SHOWN])}{more}</ul>'


def _detail(day: date, found: Day | None) -> str:
    title = f'<h2 class="day" id="day">{day_text(day)}'
    if found is None:
        holiday = trading_calendar.current().holiday(EXCHANGE, day)
        return f"{title}: closed</h2><p>NSE was closed: {html.escape(holiday.name) if holiday else 'weekend'}.</p>"
    if found.report is None:
        return f"{title}: missing</h2><p>No prices of this day were ever brought in.</p>"
    report = found.report
    if "coverage" not in report:
        return (f"{title}: not known</h2><p>The trading hours of this day are not in the market rules, so the app "
                "cannot say which prices it should have.</p>")
    spot, options = report["coverage"]["spot"], report["coverage"]["options"]
    expiry = parse_date(report["expiry"])
    rows = [("Index", _there(spot, "minutes")), ("Options", _there(options, "prices"))]
    if spot["empty"]:
        rows.append(("No index price", spans(spot["empty"])))
    if options["empty"]:
        rows.append(("No option price", spans(options["empty"])))
    rows += [("Nearest expiry", "this day" if expiry == day else day_text(expiry)),
             ("Index from", _sources(spot)), ("Options from", _sources(options))]
    body = "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in rows)
    return f'{title}: {found.state}</h2><dl class="rows">{body}</dl>{_faults(report)}'


def _imported(store: Store) -> str:
    last = importer.read_log(store).get("last_change")
    if not last:
        return ""
    at = datetime.fromisoformat(last["at"]).astimezone(INDIA)
    return f'<p class="small under">Prices last brought in and checked on {day_text(at.date())}, {at:%H:%M} IST.</p>'


def body(store: Store | None, asked: str | None) -> tuple[int, str]:
    """(status code, the page's content) for `/data?date=<asked>`; without a date it is the last stored day."""
    stored = stored_days(store, INDEX) if store else []
    if not store or not stored:
        return 200, START + NO_PRICES
    try:
        chosen = stored[-1] if asked is None else parse_date(asked)
    except ValueError:
        return 400, (f'{START}<p class="status closed"><strong>That is not a day.</strong></p>'
                     '<p><a href="/data">Show the last day</a></p>')
    days = coverage(store, INDEX, stored[0], stored[-1])
    if not stored[0] <= chosen <= stored[-1]:
        return 200, (f'{START}{_summary(days)}<p class="status closed"><strong>No prices of {day_text(chosen)}.'
                     '</strong></p><p><a href="/data">Show the last day</a></p>')
    first = chosen.replace(day=1)
    in_month = [d for d in days if d.date.year == first.year and d.date.month == first.month]

    def step(by: int, text: str, label: str) -> str:
        month = _month(first, by)
        there = [d.date for d in days if (d.date.year, d.date.month) == (month.year, month.month)]
        if not there:
            return "<span></span>"
        return f'<a href="/data?date={there[-1]}" aria-label="{label}, {month:%B %Y}">{text.format(month)}</a>'

    nav = (f'<nav class="steps" aria-label="Months">{step(-1, "‹ {:%b %Y}", "Month before")}'
           f'{step(1, "{:%b %Y} ›", "Next month")}</nav>')
    parts = [START, _summary(days), f"<h2>{first:%B %Y}</h2>", nav,
             _grid(first, in_month, chosen, (stored[0], stored[-1])), _legend(),
             _detail(chosen, next((d for d in in_month if d.date == chosen), None)), _imported(store)]
    return 200, "".join(parts)


def as_json(store: Store | None, query: dict[str, str]) -> tuple[int, dict[str, Any]]:
    """GET /api/data/coverage?from=&to=&underlying="""
    values: dict[str, date] = {}
    for name in ("from", "to"):
        try:
            values[name] = parse_date(query.get(name, ""))
        except ValueError:
            return 400, {"error": f"{name} must be a day like 2026-01-31", "parameter": name}
    underlying = query.get("underlying", "")
    if not underlying:
        return 400, {"error": "underlying is missing", "parameter": "underlying"}
    if values["from"] > values["to"]:
        return 400, {"error": "from is after to", "parameter": "from"}
    if store is None:
        return 503, {"error": "no prices here"}
    try:
        days = coverage(store, underlying, values["from"], values["to"])
    except RuleMissing as e:
        return 422, {"error": "rule_missing", "rule": e.name, "key": e.key, "date": str(e.on)}
    return 200, {"underlying": underlying, "days": [d.as_json() for d in days]}
