"""Backtests over many days: ask for one, watch it, read what it came to (PBIs B-18, #41, and B-14, #37)."""
from __future__ import annotations

import html
import json
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, time
from typing import Any

from optiondesk.backtest.engine import TRADED, Day
from optiondesk.backtest.results import Figures, Group, figures
from optiondesk.backtest.runs import (
    DONE,
    FAILED,
    RUNNING,
    STOPPED,
    WAITING,
    CannotRun,
    Run,
    Runs,
    outdated,
    price_version,
)
from optiondesk.backtest.session import SELL
from optiondesk.prices.coverage import COMPLETE, MISSING, THIN, coverage
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import INDIA, Store
from optiondesk.reference import parse_date
from optiondesk.spec import FIELDS, STRATEGY, Spec, SpecError, load
from optiondesk.web.prices_page import NO_PRICES
from optiondesk.web.rules_page import day_text, number, rupees
from optiondesk.web.straddle_page import WIDTH, Panel, signed

INDEX = "NIFTY"
LIST = '<nav><a href="/">‹ Start</a></nav><h1>Backtests</h1>'
ONE = '<nav><a href="/runs">‹ Backtests</a></nav><h1>Backtest</h1>'
FIXED = ("underlying",)  # NIFTY only until it is live
CHANGED = "The prices or the app changed since this backtest was made."
STATES = {WAITING: "waits", RUNNING: "running", DONE: "done", FAILED: "failed", STOPPED: "stopped"}


def shown(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return f"{value:%H:%M}" if isinstance(value, time) else f"{value:g}" if isinstance(value, float) else str(value)


def _span(run: Run) -> str:
    return f"{day_text(run.first)[4:]} to {day_text(run.last)[4:]}"


def _changed(spec: Spec) -> list[str]:
    """The settings that are not the usual ones, in words."""
    usual = Spec()
    return [f"{f.label}: {shown(getattr(spec, name))} (usually {shown(getattr(usual, name))})"
            for name, f in FIELDS.items() if getattr(spec, name) != getattr(usual, name)]


# --- the list, and asking for a run

def _input(name: str, value: object) -> str:
    f, extra = FIELDS[name], f'id="{name}" data-setting="{name}"'
    if f.kind is bool:
        options = "".join(f"<option{' selected' if shown(value) == o else ''}>{o}</option>" for o in ("yes", "no"))
        return f'<select {extra} data-kind="bool">{options}</select>'
    if f.kind is time:
        return f'<input {extra} data-kind="time" type="time" required value="{shown(value)}">'
    return (f'<input {extra} data-kind="number" type="number" inputmode="decimal" step="any" required '
            f'value="{shown(value)}">')


def _form(stored: list[date]) -> str:
    spec = Spec()
    plain = ("name", "yes or no", "HH:MM, India time")
    fields = "".join(
        f'<div><label for="{name}">{f.label}{"" if f.unit in plain else f" <small>{f.unit}</small>"}</label>'
        f"{_input(name, getattr(spec, name))}</div>" for name, f in FIELDS.items() if name not in FIXED)
    limits = f'min="{stored[0]}" max="{stored[-1]}" required'
    return (f'<h2>New backtest</h2><form id="ask" class="pick two" novalidate><div><label for="from">From</label>'
            f'<input id="from" type="date" {limits} value="{stored[0]}"></div><div><label for="to">To</label>'
            f'<input id="to" type="date" {limits} value="{stored[-1]}"></div>'
            f'<details class="wide-cell"><summary>Settings</summary><div class="settings">{fields}</div></details>'
            '<button type="submit">Start</button></form><p id="message" role="alert"></p>')


def _line(run: Run) -> str:
    state = STATES[run.state]
    if run.state == RUNNING:
        state = f"day {number(run.days_done)} of {number(run.days_all or 0)}"
    result = signed(run.net) if run.state == DONE else state
    changes = len(_changed(run.spec))
    what = "the usual settings" if not changes else f"{changes} setting{'s' if changes != 1 else ''} changed"
    return (f'<a href="/runs?id={run.id}"><span>{_span(run)}<small>{what}, asked {_moment(run.asked_at)}</small></span>'
            f"<strong>{result}</strong></a>")


def _moment(at: datetime) -> str:
    local = at.astimezone(INDIA)
    return f"{day_text(local.date(), year=False)}, {local:%H:%M}"


def _list(store: Store | None, runs: Runs) -> str:
    stored = stored_days(store, INDEX) if store else []
    if not stored:
        return LIST + NO_PRICES
    every = runs.all()
    lines = "".join(map(_line, every))
    done = f'<h2>Asked for</h2><nav class="menu runs" aria-label="Backtests">{lines}</nav>' if every else ""
    return (f'{LIST}<p>What the straddle would have made over many days. No order is placed. One day in detail: '
            f'<a href="/backtest">Backtest of a day</a></p>{_form(stored)}{done}')


# --- one run

def _progress(run: Run, ahead: int) -> str:
    if run.state == WAITING:
        text = f"{_counted(ahead, 'other comes', 'others come')} first." if ahead else "It starts in a moment."
        return (f'<p class="status" id="progress" data-run="{run.id}" data-state="{run.state}">Waiting. {text}</p>'
                f"{_stop()}")
    if run.state == RUNNING:
        total = run.days_all or 0
        return (f'<p class="status" id="progress" data-run="{run.id}" data-state="{run.state}">Day '
                f'<span id="done">{number(run.days_done)}</span> of {number(total)}'
                f'<progress id="bar" max="{total}" value="{run.days_done}" aria-label="Days done"></progress></p>'
                f"{_stop()}")
    if run.state == FAILED:
        return f'<p class="warn"><strong>It stopped with a fault:</strong> {html.escape(run.note)}</p>'
    if run.state == STOPPED:
        return f'<p class="status"><strong>You stopped it</strong> after {_counted(run.days_done, 'day', 'days')}.</p>'
    return ""


def _stop() -> str:
    return '<button id="stop" type="button" class="quiet">Stop it</button>'


def _numbers(f: Figures) -> str:
    def small(text: str) -> str:
        return f"<small>{text}</small>"

    before = f"{signed(f.gross)} before {rupees(f.charges)} of charges at Zerodha"
    left = f"{number(f.filtered)} left alone by a day filter, {number(f.unusable)} for want of prices or rules"
    rows = [("Result", signed(f.net) + small(before)),
            ("Slippage in it", rupees(f.slippage) + small("assumed: orders fill worse than the traded price")),
            ("Days", f"{number(f.traded)} traded{small(left)}")]
    if f.traded and f.best and f.worst and f.win_rate is not None:
        since = "the start" if f.drawdown.top is None else day_text(f.drawdown.top)
        fall = (rupees(f.drawdown.amount) + small(f"from {since} to {day_text(f.drawdown.bottom)}")
                if f.drawdown.bottom else "none")
        rows += [("Days won", f"{f.win_rate:.0f}%{small(f'{number(f.won)} of {number(f.traded)}')}"),
                 ("Average day", signed(f.average) + small(f"won days {signed(f.average_win)}, lost days "
                                                           f"{signed(f.average_loss)}")),
                 ("Deepest fall", fall),
                 ("Best day", signed(f.best[1]) + small(day_text(f.best[0]))),
                 ("Worst day", signed(f.worst[1]) + small(day_text(f.worst[0]))),
                 ("Stops", number(f.stops)),
                 ("Sold again", _counted(f.reentries, "time", "times") + small(f"these made {signed(f.reentered)}"))]
        if f.sortino is not None and f.calmar is not None:
            rows.append(("Sortino, Calmar", f"{f.sortino:.2f}, {f.calmar:.2f}"
                                            f"{small('a year set against its losing days and its deepest fall')}"))
    return '<dl class="rows">' + "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in rows) + "</dl>"


def _chart(f: Figures) -> str:
    if len(f.running) < 2:
        return ""
    points = [(datetime.combine(d, time(0)), total / 100) for d, total in f.running]
    values = [v for _, v in points]
    low, high = min(0.0, *values), max(0.0, *values)
    room = max(high - low, 1) * 0.06
    panel = Panel(points[0][0], points[-1][0], low - room, high + room, 230, 10)
    zero = panel.y(0)
    line = "L".join(f"{panel.x(at)},{panel.y(v)}" for at, v in points)
    body = (panel.frame(False) + f'<line class="limit" x1="0" x2="{panel.x(points[-1][0])}" y1="{zero}" y2="{zero}"/>'
            f'<path class="line both" d="M{line}"/><text x="0" y="250">{_short(f.running[0][0])}</text>'
            f'<text x="{panel.x(points[-1][0])}" y="250" text-anchor="end">{_short(f.running[-1][0])}</text>')
    nets = [f.running[0][1]] + [b - a for (_, a), (_, b) in zip(f.running, f.running[1:], strict=False)]
    data = [[day_text(d), total / 100, net / 100, panel.x(at)]
            for (d, total), net, (at, _) in zip(f.running, nets, points, strict=True)]
    return ('<h2>The total, day by day</h2><figure id="chart" data-kind="total" tabindex="0" role="group" '
            f'aria-label="The total after each day; use the left and right arrow keys" data-width="{WIDTH}" '
            f'data-points="{html.escape(json.dumps(data, separators=(",", ":")))}"><p id="readout" class="readout" '
            'role="status">Touch the chart, or use the arrow keys, to see a day.</p>'
            f'<svg viewBox="0 0 {WIDTH} 256" role="img" aria-label="Running total in rupees">{body}'
            f'<line class="cross" x1="0" x2="0" y1="10" y2="230"/></svg></figure>')


def _counted(count: int, one: str, more: str) -> str:
    return f"{number(count)} {one if count == 1 else more}"


def _short(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def _groups(title: str, found: dict[str, Group], name: Callable[[str], str] = str) -> str:
    rows = "".join(f'<tr><th scope="row">{name(k)}</th><td>{number(g.days)}</td><td>{signed(g.net)}</td></tr>'
                   for k, g in found.items())
    return (f'<h3>{title}</h3><table class="sums"><thead><tr><th scope="col"></th><th scope="col">Days</th>'
            f'<th scope="col">Result</th></tr></thead><tbody>{rows}</tbody></table>')


def _month(text: str) -> str:
    return f"{date.fromisoformat(text + '-01'):%b %Y}"


def _tables(f: Figures) -> str:
    more = (_groups("By weekday", f.by_weekday)
            + _groups("By days to the expiry", f.by_expiry, lambda n: "expiry day" if n == "0" else n)
            + _groups("By times sold again", f.by_reentries))
    if len(f.by_event) > 1:
        more += _groups("With an event that day", f.by_event)
    years = _groups("By year", f.by_year) if len(f.by_year) > 1 else ""
    return f"{years}{_groups('By month', f.by_month, _month)}<details><summary>Other groups</summary>{more}</details>"


def _days(run: Run, days: list[Day]) -> str:
    rows = ""
    for d in reversed(days):
        what = f'<td colspan="2"><small>{html.escape(d.reason)}</small></td>'
        if d.state == TRADED:
            sold = sum(t.side == SELL for t in d.trades)
            what = f"<td>{_counted(sold, 'sale', 'sales')}</td><td>{signed(d.net)}</td>"
        rows += (f'<tr><td><a href="/backtest?date={d.date}&amp;run={run.id}#result">{day_text(d.date, year=False)}</a>'
                 f"</td>{what}</tr>")
    count = _counted(len(days), "day", "days")
    return f'<details><summary>All {count}</summary><table class="trades">{rows}</table></details>'


def _doubts(run: Run, f: Figures, store: Store | None) -> str:
    sure = f"A second calculation of a sample of days: {html.escape(run.note)} agree."
    out = [sure if ";" not in run.note else f"<strong>{sure} Do not trust this result.</strong>",
           f"On {number(f.guesses)} of {number(f.traded)} days the order of prices inside a minute decided something. "
           "That order is a guess, taken so that it does not flatter the result.",
           "Orders fill at traded prices, a fixed amount worse. Real bids and asks are not used yet; they cost more.",
           "The backtest has not been compared with real days yet. Do not decide with it alone."]
    if f.narrow:
        out.append(f"{_counted(f.narrow, 'day is', 'days are')} priced from TrueData alone. Its highs reach less far, "
                   "so some stops may be missed there.")
    if store:
        found = Counter(d.state for d in coverage(store, INDEX, run.first, run.last))
        out.append(f"Prices: {_counted(found[COMPLETE], 'day is', 'days are')} complete, {number(found[THIN])} thin, "
                   f"{number(found[MISSING])} not there. A thin day is used if its own two options have their prices.")
    return "<h2>How sure is this</h2><ul>" + "".join(f"<li>{line}</li>" for line in out) + "</ul>"


def _one(runs: Runs, run: Run, store: Store | None) -> str:
    changed = _changed(run.spec)
    what = ("<p>With the usual settings.</p>" if not changed else
            "<p>Changed settings:</p><ul>" + "".join(f"<li>{c}</li>" for c in changed) + "</ul>")
    head = f'<h2 class="day" id="result">{_span(run)}{f": {signed(run.net)}" if run.state == DONE else ""}</h2>{what}'
    out = f"{ONE}{head}{_progress(run, runs.ahead(run.id))}"
    if run.state == DONE and store and outdated(run, store):
        out += f'<p class="status">{CHANGED} A new backtest may come out differently.</p>'
    days = runs.days(run.id) if run.state in (DONE, STOPPED, FAILED) else []
    if days:
        f = figures(days)
        part = "" if run.state == DONE else "<p><strong>Only the days that were done:</strong></p>"
        sure = _doubts(run, f, store) if run.state == DONE else ""
        out += f"{part}{_numbers(f)}{_chart(f)}{sure}{_tables(f)}{_days(run, days)}"
    if run.state not in (WAITING, RUNNING):
        out += '<button id="delete" type="button" class="quiet">Delete this backtest</button>'
    out += f'<p id="message" role="alert" data-run="{run.id}"></p>'
    if run.ended_at and run.started_at:
        seconds = round((run.ended_at - run.started_at).total_seconds())
        out += (f'<p class="small under">Asked {_moment(run.asked_at)} IST, took {seconds // 60} min {seconds % 60} s, '
                f"version {html.escape(run.version)}.</p>")
    return out


def body(store: Store | None, runs: Runs, asked: str | None) -> tuple[int, str]:
    """(status code, the page's content) for `/runs` and `/runs?id=<asked>`."""
    if asked is None:
        return 200, _list(store, runs)
    run = find(runs, asked)
    if not run:
        return 404, (f'{ONE}<p class="status closed"><strong>There is no such backtest.</strong> It may have been '
                     "deleted.</p>")
    return 200, _one(runs, run, store)


# --- what the page asks of the server

def find(runs: Runs, asked: str) -> Run | None:
    return runs.get(int(asked)) if asked.isascii() and asked.isdigit() and len(asked) < 16 else None


def ask(store: Store | None, runs: Runs, data: dict[str, Any], version: str, commit: str) -> int:
    """Raises CannotRun with what to say."""
    stored = stored_days(store, INDEX) if store else []
    if not store or not stored:
        raise CannotRun("There are no prices here yet.")
    try:
        first, last = parse_date(data["from"]), parse_date(data["to"])
    except ValueError as e:
        raise CannotRun("Choose both days first.") from e
    if first < stored[0] or last > stored[-1]:
        raise CannotRun(f"The stored prices go from {day_text(stored[0])} to {day_text(stored[-1])}.")
    chosen = data.get("settings", {})
    if not isinstance(chosen, dict) or set(chosen) & {*FIXED, "strategy"}:
        raise CannotRun("These are not settings.")
    try:
        spec = load(json.dumps({"strategy": STRATEGY} | chosen))
    except SpecError as e:
        raise CannotRun(_in_words(str(e))) from e
    return runs.ask(spec, first, last, prices=price_version(store), version=version, commit=commit)


def _in_words(message: str) -> str:
    """The spec's message with the page's label in place of the setting's name."""
    for name, f in sorted(FIELDS.items(), key=lambda item: -len(item[0])):
        message = message.replace(name, f"“{f.label}”")
    return message[0].upper() + message[1:] + "."


def state(runs: Runs, asked: str) -> dict[str, Any] | None:
    run = find(runs, asked)
    return {"state": run.state, "done": run.days_done, "all": run.days_all} if run else None


def stop(runs: Runs, asked: str) -> bool:
    run = find(runs, asked)
    return bool(run and runs.stop(run.id))


def delete(runs: Runs, asked: str) -> bool:
    run = find(runs, asked)
    return bool(run and run.state not in (WAITING, RUNNING) and runs.delete(run.id))
