"""Which days have prices a backtest can trust (PBI F-11, #12): a month at a time, and one day in words."""
from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from typing import Any

from optiondesk import calendar as trading_calendar
from optiondesk import settings
from optiondesk.prices import importer
from optiondesk.prices.coverage import COMPLETE, MISSING, THIN, Day, coverage, cut, share
from optiondesk.prices.quality import basis, stored_days
from optiondesk.prices.store import INDIA, Store
from optiondesk.reference import parse_date
from optiondesk.rules import RuleMissing
from optiondesk.web.parts import card
from optiondesk.web.rules_page import day_text, number

INDEX, EXCHANGE = "NIFTY", "NSE"
UNKNOWN = "not known"
COMMAND = "bash ~/Trading/optiondesk/deploy/send-prices.command"
START = '<nav><a href="/more">‹ More</a></nav><h1>Price history</h1>'
NO_PRICES = ('<p class="status closed"><strong>No prices here yet.</strong> On the Mac, run '
             f"<code>{COMMAND}</code></p>")
NAMES = {"zerodha": "Zerodha", "truedata": "TrueData", "from_1s": "1-second recordings"}
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MARKS = {COMPLETE: "✓", THIN: "~", MISSING: "✕", UNKNOWN: "?"}
KINDS = {"parity": "a price that does not fit the other strikes",
         "spike": "a price far from the ones around it",
         "index_apart": "options and index do not fit each other", "shifted": "the options are a minute early or late",
         "missing": "no price", "outside_session": "a price outside trading hours", "flat": "stood still",
         "not_positive": "a price or a volume that cannot be", "high_low": "a high or low that cannot be",
         "duplicate": "the same minute twice", "below_intrinsic": "a price below what it was worth",
         "closed_day": "prices although the market was closed", "expired": "prices after the contract expired"}
SHOWN = 8  # faults listed for a day


def _month(day: date, by: int) -> date:
    months = day.year * 12 + day.month - 1 + by
    return date(months // 12, months % 12 + 1, 1)


def _shown(day: Day) -> str:
    """The state as the page shows it: a day whose hours are not known is not simply missing."""
    return UNKNOWN if day.report is not None and "coverage" not in day.report else day.state


def _link(day: date, text: str, attributes: str) -> str:
    return f'<a href="/data?date={day}#day"{attributes}>{text}</a>'


def _cell(day: date, found: Day | None, chosen: date, stored: tuple[date, date]) -> str:
    if not stored[0] <= day <= stored[1]:
        return f'<td><span class="d closed">{day.day}</span></td>'
    if found is None:
        return f'<td><span class="d closed">{day.day}<small aria-label="closed">–</small></span></td>'
    state = _shown(found)
    here = ' aria-current="date"' if day == chosen else ""
    kind = f' class="d {state.split()[-1]}" aria-label="{day_text(day)}, {state}"{here}'
    return f'<td>{_link(day, f"{day.day}<small>{MARKS[state]}</small>", kind)}</td>'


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


def _dates(found: list[date]) -> str:
    """"22, 23, 26 Oct 2026": the month and the year once for the days of a month."""
    return " ".join(_link(d, f"{d.day}," if (after.year, after.month) == (d.year, d.month) else f"{d.day} {d:%b %Y}",
                          f' aria-label="{day_text(d)}"')
                    for d, after in zip(found, [*found[1:], date.max], strict=True))


def _summary(days: list[Day], today: date) -> str:
    states = {s: [d.date for d in days if _shown(d) == s] for s in (COMPLETE, THIN, MISSING, UNKNOWN)}
    parts = [f"{number(len(found))} {s}" for s, found in states.items() if found]
    out = (f'<p>NIFTY, its options and India VIX, minute by minute, {day_text(days[0].date)} to '
           f'{day_text(days[-1].date)}.</p><p class="status"><strong>{number(len(days))} trading days:</strong> '
           f'{", ".join(parts)}.</p>')
    for state in (MISSING, UNKNOWN):
        found = states[state]
        if found:
            more = f", the last {SHOWN} of {len(found)}" if len(found) > SHOWN else ""
            out += f'<p class="days">{state.capitalize()}{more}: {_dates(found[-SHOWN:])}</p>'
    days_open = trading_calendar.current()
    waiting, day = 0, days[-1].date + timedelta(days=1)
    try:
        while day < today:
            waiting += days_open.is_trading(EXCHANGE, day)
            day += timedelta(days=1)
    except RuleMissing:
        pass  # after the last holiday list nobody can count
    if waiting:
        out += (f'<p class="warn"><strong>{number(waiting)} trading day{"s" if waiting != 1 else ""} since then '
                f"{'are' if waiting != 1 else 'is'} not here yet.</strong> On the Mac, run <code>{COMMAND}</code></p>")
    return out


def _legend() -> str:
    s = settings.prices()
    rows = ((COMPLETE, f"Complete: a backtest can use it. At least {s.coverage_complete_pct:g}% of the prices are "
                       "there, and none looks wrong"),
            (THIN, f"Thin: use it with care. At least {s.coverage_thin_pct:g}% are there, or a price looks wrong"),
            (MISSING, "Missing: a backtest must leave it out"),
            (UNKNOWN, "Not known: its trading hours are not in the market rules, so leave it out"))
    lines = "".join(f'<dt><span class="d {state.split()[-1]}" aria-hidden="true">{MARKS[state]}</span></dt>'
                    f"<dd>{text}</dd>" for state, text in rows)
    return (f'<dl class="legend">{lines}</dl><p class="small">Counted each minute: the index, and the calls and puts '
            f"of the nearest expiry, from {s.dq_strikes} strikes below the money to {s.dq_strikes} above. – is a "
            "closed day; days without a mark are not stored.</p>")


def spans(ranges: list[list[str]]) -> str:
    return ", ".join(a if a == b else f'<span class="whole">{a}–{b}</span>' for a, b in ranges)


def _there(part: dict[str, Any], what: str) -> str:
    if not part["expected"]:
        return "none could be expected: there is no index price"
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
        times = f"{number(count)} time{'s' if count != 1 else ''}"
        note = " (not counted)" if name.endswith(" futures") or issue["kind"] == "outside_session" else ""
        lines.append(f"<li>{name}: {KINDS.get(issue['kind'], html.escape(issue['kind']))}, {times}, first at "
                     f"{html.escape(issue['example'][11:])}{note}</li>")
    if options[0]:
        lines.append(f"<li>Options near the money: {number(options[1])} prices missing, in {options[0]} contracts</li>")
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
        return f"{title}: missing</h2><p>Its prices are not here, or not checked yet.</p>"
    report = found.report
    if "coverage" not in report:
        return (f"{title}: not known</h2><p>The trading hours of this day are not in the market rules, so the app "
                "cannot say which prices it should have.</p>")
    spot, options = report["coverage"]["spot"], report["coverage"]["options"]
    expiry = parse_date(report["expiry"])
    rows = [("Index", _there(spot, "minutes")), ("Options", _there(options, "prices")),
            ("At the money", _there(report["coverage"]["money"], "prices")),
            ("India VIX", _there(report["coverage"]["vix"], "minutes"))]
    if spot["empty"]:
        rows.append(("No index price", spans(spot["empty"])))
    if options["empty"]:
        rows.append(("No option price", spans(options["empty"])))
    rows += [("Nearest expiry", "this day" if expiry == day else day_text(expiry)),
             ("Index from", _sources(spot)), ("Options from", _sources(options))]
    body = "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in rows)
    return f'{title}: {found.state}</h2><dl class="rows">{body}</dl>{_faults(report)}'


def _imported(store: Store, days: list[Day]) -> str:
    last = importer.read_log(store).get("last_change")
    if not last:
        return ""
    old = any(d.report and d.report.get("basis") != basis() for d in days)
    note = f" An older version of the check was used. On the Mac, run <code>{COMMAND}</code>" if old else ""
    at = datetime.fromisoformat(last["at"]).astimezone(INDIA)
    return (f'<p class="small under">Prices last brought in and checked on {day_text(at.date())}, {at:%H:%M} IST.'
            f"{note}</p>")


def body(store: Store | None, asked: str | None, today: date) -> tuple[int, str]:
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
    if not days:  # only prices of a closed day
        return 200, START + NO_PRICES
    if not stored[0] <= chosen <= stored[-1]:
        return 200, (f'{START}{_summary(days, today)}<p class="status closed"><strong>No prices of {day_text(chosen)}.'
                     '</strong></p><p><a href="/data">Show the last day</a></p>')
    first = chosen.replace(day=1)
    in_month = [d for d in days if d.date.year == first.year and d.date.month == first.month]

    def step(by: int, text: str) -> str:
        month = _month(first, by)
        there = [d.date for d in days if (d.date.year, d.date.month) == (month.year, month.month)]
        if not there:
            return "<span></span>"
        return f'<a href="/data?date={there[-1]}">{text.format(month)}</a>'

    nav = f'<nav class="steps" aria-label="Months">{step(-1, "‹ {:%B %Y}")}{step(1, "{:%B %Y} ›")}</nav>'
    parts = [START, _summary(days, today),
             card(nav + _grid(first, in_month, chosen, (stored[0], stored[-1])), f"{first:%B %Y}"),
             card(_detail(chosen, next((d for d in in_month if d.date == chosen), None))),
             _legend(), _imported(store, days)]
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
