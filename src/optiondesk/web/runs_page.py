"""Backtests over many days: ask for one, watch it, read what it came to (PBIs B-18, #41, and B-14, #37)."""
from __future__ import annotations

import html
import json
from collections import Counter
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from typing import Any

from optiondesk.backtest.engine import TRADED, Backtest, Day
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
)
from optiondesk.backtest.session import SELL
from optiondesk.prices.coverage import COMPLETE, MISSING, THIN, coverage
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import INDIA, Store
from optiondesk.prices.version import price_version
from optiondesk.reference import parse_date
from optiondesk.rules import RuleMissing
from optiondesk.spec import STRATEGY, Spec, SpecError, load
from optiondesk.web import spec_view
from optiondesk.web.parts import card, hero, tiles
from optiondesk.web.prices_page import NO_PRICES
from optiondesk.web.rules_page import day_text, number, rupees
from optiondesk.web.straddle_page import WIDTH, Panel, signed

INDEX = "NIFTY"
FEW_DAYS = 60  # with fewer the yearly figures are mostly luck
LIST = '<h1>Backtests</h1>'
ONE = '<nav><a href="/runs">‹ Backtests</a></nav><h1>Backtest</h1>'
CHANGED = "The prices or the app changed since this backtest was made."
STATES = {WAITING: "waits", RUNNING: "running", DONE: "done", FAILED: "failed", STOPPED: "stopped"}


def span(run: Run) -> str:
    return f"{day_text(run.first)[4:]} to {day_text(run.last)[4:]}"


# --- the list, and asking for a run

def days_form(stored: list[date], first: date, last: date) -> str:
    """The two days of a backtest, and the spans of one tap."""
    limits = f'min="{stored[0]}" max="{stored[-1]}" required'
    spans = "".join(f'<button type="button" data-from="{day}" data-to="{stored[-1]}">{text}</button>'
                    for text, day in _starts(stored[-1], stored[0]))
    return (f'<div class="spans wide-cell" role="group" aria-label="How far back">{spans}</div>'
            '<div><label for="from">From</label>'
            f'<input id="from" type="date" {limits} value="{first}"></div><div><label for="to">To</label>'
            f'<input id="to" type="date" {limits} value="{last}"></div>')


def _form(stored: list[date], like: Run | None) -> str:
    spec = like.spec if like else Spec()
    first, last = (like.first, like.last) if like else (stored[0], stored[-1])
    note = f'<p>As in <a href="/runs?id={like.id}">that backtest</a>.</p>' if like else ""
    return (f'<section class="card"><h2 id="new">New backtest</h2>{note}<form id="ask" class="pick two" novalidate>'
            f'{days_form(stored, first, last)}'
            f'<details class="wide-cell"><summary>Settings</summary>{spec_view.form(spec)}</details>'
            '<button type="submit">Start backtest</button></form><p id="message" role="alert"></p></section>')


def _starts(last: date, first: date) -> list[tuple[str, date]]:
    """What one tap chooses: a span that ends with the last stored day."""
    def back(months: int) -> date:
        month = last.year * 12 + last.month - 1 - months
        year, month = divmod(month, 12)
        end = (date(year + month // 11, (month + 1) % 12 + 1, 1) - timedelta(days=1)).day
        return date(year, month + 1, min(last.day, end)) + timedelta(days=1)

    shorter = [("1 month", back(1)), ("3 months", back(3)), ("6 months", back(6)), ("1 year", back(12))]
    return [*((text, day) for text, day in shorter if day > first), ("All", first)]


def _line(run: Run) -> str:
    state = STATES[run.state]
    if run.state == RUNNING:
        state = f"day {number(run.days_done)} of {number(run.days_all or 0)}"
    result = net(run) if run.state == DONE else state
    return (f'<a href="/runs?id={run.id}"><span>{span(run)}<small>{spec_view.in_short(run.spec)}</small>'
            f"<small>Asked {_moment(run.asked_at)}</small></span>"
            f"<strong>{result}</strong></a>")


def _series_line(tried: list[Run]) -> str:
    one = tried[0]
    values = ", ".join(spec_view.with_unit(one.varied, getattr(r.spec, one.varied)) for r in tried)
    ended, done = sum(r.state not in (WAITING, RUNNING) for r in tried), sum(r.state == DONE for r in tried)
    if ended < len(tried):
        state = f"{ended} of {len(tried)} done"
    elif done == len(tried) == 1:  # the others were deleted one by one
        state = "done"
    elif done < 2:
        state = STATES[FAILED if any(r.state == FAILED for r in tried) else STOPPED]
    else:
        state = "compared" if done == len(tried) else f"{done} of {len(tried)} compared"
    return (f'<a href="/compare?id={one.series}"><span>{span(one)}'
            f"<small>{spec_view.label(one.varied)}: {values}</small>"
            f"<small>Asked {_moment(one.asked_at)}</small></span>"
            f"<strong>{state}</strong></a>")


def net(run: Run) -> str:
    """The result of a finished backtest, for a list."""
    return signed(run.net) + ('<small class="down">do not trust</small>' if run.second[1] else "")


def _moment(at: datetime) -> str:
    local = at.astimezone(INDIA)
    return f"{day_text(local.date(), year=False)}, {local:%H:%M} IST"


def _list(store: Store | None, runs: Runs, like: Run | None) -> str:
    stored = stored_days(store, INDEX) if store else []
    if not stored:
        return LIST + NO_PRICES
    every, told = runs.all(), set[int]()
    lines = ""
    for run in every:
        if not run.series:
            lines += _line(run)
        elif run.series not in told:  # those that were asked for together stand as one
            told.add(run.series)
            lines += _series_line(runs.series(run.series))
    done = card(f'<nav class="menu runs" aria-label="Backtests">{lines}</nav>', "Asked for") if every else ""
    return (f'{LIST}<p>What the straddle would have made over many days. No order is placed. One day in detail: '
            f'<a href="/backtest">Backtest of a day</a></p>'
            f'<p><a href="/compare">Compare several values of a setting</a></p>{_form(stored, like)}{done}')


# --- one run

def _progress(run: Run, ahead: int) -> str:
    if run.state == WAITING:
        text = f"{counted(ahead, 'other comes', 'others come')} first." if ahead else "It starts in a moment."
        return (f'<p class="status" id="progress" data-run="{run.id}" data-state="{run.state}">Waiting. {text}</p>'
                f"{_stop()}")
    if run.state == RUNNING:
        total = run.days_all or 0
        return (f'<p class="status" id="progress" data-run="{run.id}" data-state="{run.state}">Day '
                f'<span id="done">{number(run.days_done)}</span> of {number(total)}'
                f'<progress id="bar" max="{total}" value="{run.days_done}" aria-label="Days done"></progress></p>'
                f"{_stop()}")
    if run.state == FAILED:
        return ('<p class="warn"><strong>This backtest could not be finished.</strong> Start it again. If it fails '
                f'again, tell Claude what it says here:<small>{html.escape(run.note)}</small></p>')
    if run.state == STOPPED:
        return f'<p class="status"><strong>You stopped it</strong> after {counted(run.days_done, 'day', 'days')}.</p>'
    return ""


def _stop() -> str:
    return ('<button id="stop" type="button" class="quiet">Stop this backtest</button>'
            '<p class="small">It cannot go on afterwards; the days that are done stay.</p>')


def _numbers(f: Figures, finished: bool) -> str:
    def small(text: str) -> str:
        return f"<small>{text}</small>"

    left = f"{number(f.filtered)} left alone by a day filter, {number(f.unusable)} for want of prices or rules"
    rows = [] if finished else [("Result", signed(f.net))]  # of a finished one it stands on top
    rows += [("Before charges", signed(f.gross) + small(f"then {rupees(f.charges)} of charges at Zerodha")),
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
                 ("Sold again", counted(f.reentries, "time", "times") + small(f"these made {signed(f.reentered)}"))]
        if f.traded < FEW_DAYS:
            rows.append(("Sortino, Calmar", "not yet" + small(f"they say nothing before {FEW_DAYS} traded days")))
        elif f.sortino is not None and f.calmar is not None:
            rows.append(("Sortino, Calmar", f"{f.sortino:.2f}, {f.calmar:.2f}"
                                            f"{small('a year set against its losing days and its deepest fall')}"))
    return tiles(rows)


def _chart(f: Figures) -> str:
    if len(f.running) < 2:
        return ""
    points = [(datetime.combine(d, time(0)), total / 100) for d, total in f.running]
    values = [v for _, v in points]
    low, high = min(0.0, *values), max(0.0, *values)
    room = max(high - low, 1) * 0.06
    panel = Panel(points[0][0], points[-1][0], low - room, high + room, 230, 10, WIDTH - 70)
    zero = panel.y(0)
    line = "L".join(f"{panel.x(at)},{panel.y(v)}" for at, v in points)
    body = (panel.frame(False, _short_rupees)
            + f'<line class="limit" x1="0" x2="{panel.x(points[-1][0])}" y1="{zero}" y2="{zero}"/>'
            f'<path class="area" d="M{panel.x(points[0][0])},{zero}L{line}L{panel.x(points[-1][0])},{zero}Z"/>'
            f'<path class="line both" d="M{line}"/><text x="0" y="250">{_short(f.running[0][0])}</text>'
            f'<text x="{panel.x(points[-1][0])}" y="250" text-anchor="end">{_short(f.running[-1][0])}</text>')
    each = [f.running[0][1]] + [b - a for (_, a), (_, b) in zip(f.running, f.running[1:], strict=False)]
    data = [[day_text(d), total / 100, made / 100, panel.x(at)]
            for (d, total), made, (at, _) in zip(f.running, each, points, strict=True)]
    return card('<figure id="chart" data-kind="total" tabindex="0" role="group" '
            f'aria-label="The total after each day; use the left and right arrow keys" data-width="{WIDTH}" '
            f'data-points="{html.escape(json.dumps(data, separators=(",", ":")))}"><p id="readout" class="readout" '
            'role="status">Touch the chart, or use the arrow keys, to see a day.</p>'
            f'<svg viewBox="0 0 {WIDTH} 256" role="img" aria-label="Running total in rupees">{body}'
            f'<line class="cross" x1="0" x2="0" y1="10" y2="230"/></svg></figure>', "The total, day by day")


def _short_rupees(value: float) -> str:
    """For the axis: −₹50,000, −₹7.5 lakh, ₹1.2 crore."""
    size, sign = abs(value), "−" if value < 0 else ""
    for unit, name in ((1e7, "crore"), (1e5, "lakh")):
        if size >= unit:
            return f"{sign}₹{size / unit:g} {name}"
    return f"{sign}₹{number(round(size))}" if size == round(size) else f"{sign}₹{size:g}"


def counted(count: int, one: str, more: str) -> str:
    return f"{number(count)} {one if count == 1 else more}"


def _short(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def _groups(title: str, found: dict[str, Group], name: Callable[[str], str] = str) -> str:
    rows = "".join(f'<tr><th scope="row">{name(k)}</th><td>{number(g.days)}</td><td>{signed(g.net)}</td></tr>'
                   for k, g in found.items())
    return (f'<h3>{title}</h3><div class="wide"><table class="sums">'
            '<thead><tr><th scope="col"></th><th scope="col">Days</th>'
            f'<th scope="col">Result</th></tr></thead><tbody>{rows}</tbody></table></div>')


def _month(text: str) -> str:
    return f"{date.fromisoformat(text + '-01'):%b %Y}"


def _tables(f: Figures) -> str:
    more = (_groups("By weekday", f.by_weekday)
            + _groups("By days to the expiry", f.by_expiry, lambda n: "expiry day" if n == "0" else n)
            + _groups("By times sold again", f.by_reentries))
    if len(f.by_event) > 1:
        more += _groups("With an event that day", f.by_event)
    years = _groups("By year", f.by_year) if len(f.by_year) > 1 else ""
    months = _groups("By month", f.by_month, _month)
    return (f"{card(_months(f))}<details><summary>The result by year, month, weekday, expiry and more</summary>"
            f"{years}{months}{more}</details>")


def _months(f: Figures) -> str:
    """A field for each month, year by year; the third of them that moved most stand out."""
    sizes = sorted((abs(g.net) for g in f.by_month.values()), reverse=True)
    much = sizes[len(sizes) // 3] if len(sizes) > 2 else 0
    out, year = "", ""
    for month, g in f.by_month.items():
        if month[:4] != year:
            out += "</ul>" if year else ""
            year = month[:4]
            whole = f.by_year.get(year)
            out += f'<h3>{year}{f": {signed(whole.net)}" if whole else ""}</h3><ul class="months">'
        kind = ("up" if g.net > 0 else "down" if g.net < 0 else "") + (" much" if much and abs(g.net) > much else "")
        out += f'<li class="{kind}"><span>{date.fromisoformat(month + "-01"):%b}</span>{_thousands(g.net)}</li>'
    return f"<h2>Month by month</h2>{out}</ul>" if out else ""


def _thousands(paise: int) -> str:
    """+15.6k: thousands of rupees, for a small field; the exact amounts stand in the tables."""
    if not paise:
        return "0"
    size = round(abs(paise) / 100)
    text = f"{size:.0f}" if size < 1000 else f"{size / 1000:.1f}k" if size < 99_950 else f"{size / 1e5:.1f}L"
    return ("+" if paise > 0 else "−") + "\u2060" + text


def _days(run: Run, days: list[Day]) -> str:
    rows = ""
    for d in reversed(days):
        what = f'<td colspan="2"><small>{html.escape(d.reason)}</small></td>'
        if d.state == TRADED:
            sold = sum(t.side == SELL for t in d.trades)
            what = f"<td>{counted(sold, 'sale', 'sales')}</td><td>{signed(d.net)}</td>"
        rows += (f'<tr><td><a href="/backtest?date={d.date}&amp;run={run.id}#result">{day_text(d.date, year=False)}</a>'
                 f"</td>{what}</tr>")
    count = counted(len(days), "day", "days")
    return (f'<details><summary>All {count}</summary>'
            f'<div class="wide"><table class="trades">{rows}</table></div></details>')


def _doubts(run: Run, f: Figures, store: Store | None) -> str:
    second = "A second calculation was not made, because the backtest did not reach its end."
    if run.state == DONE:
        looked, different = run.second
        second = f"A second calculation agrees on {number(looked - len(different))} of {number(looked)} days looked at."
    out = [second,
           f"On {number(f.guesses)} of {number(f.traded)} days the order of prices inside a minute decided something. "
           "That order is a guess, taken so that it does not flatter the result.",
           "Orders fill at traded prices, a fixed amount worse. Real bids and asks are not used yet; they cost more.",
           "The backtest has not been compared with real days yet. Do not decide with it alone."]
    if f.narrow:
        out.append(f"{counted(f.narrow, 'day is', 'days are')} priced from TrueData alone. Its highs reach less far, "
                   "so some stops may be missed there.")
    if store:
        found = Counter(d.state for d in coverage(store, INDEX, run.first, run.last))
        out.append(f"Prices: {counted(found[COMPLETE], 'day is', 'days are')} complete, {number(found[THIN])} thin, "
                   f"{number(found[MISSING])} not there. A thin day is used if its own two options have their prices.")
    return "<h2>How sure is this</h2><ul>" + "".join(f"<li>{line}</li>" for line in out) + "</ul>"


def _disputed(run: Run) -> str:
    if run.state != DONE or not run.second[1]:
        return ""
    looked, different = run.second
    which = ", ".join(_short(d) for d in different[:5]) + (" and more" if len(different) > 5 else "")
    return (f'<p class="warn"><strong>Do not trust this result.</strong> A second calculation comes to something else '
            f"on {number(len(different))} of {counted(looked, 'day', 'days')}: {which}. Tell Claude.</p>")


def _one(runs: Runs, run: Run, store: Store | None) -> str:
    changed = spec_view.changed(run.spec)
    what = ("<p>With the usual settings.</p>" if not changed else
            f"<details><summary>{counted(len(changed), 'setting', 'settings')} changed</summary><ul>"
            + "".join(f"<li>{c}</li>" for c in changed) + "</ul></details>")
    head = (hero(span(run), signed(run.net) if run.state == DONE else "")
            + f"<p><strong>No order was placed.</strong> This is what the strategy would have done.</p>{what}")
    if run.series:
        head += '<p>One of several values that were tried. '
        head += f'<a href="/compare?id={run.series}">See them side by side</a></p>'
    out = f"{ONE}{head}{_disputed(run)}{_progress(run, runs.ahead(run.id))}"
    if run.state == DONE and store and outdated(run, store):
        out += f'<p class="status">{CHANGED} A new backtest may come out differently.</p>'
    days = runs.days(run.id) if run.state in (DONE, STOPPED, FAILED) else []
    if days:
        f = figures(days)
        part = "" if run.state == DONE else "<p><strong>Only the days that were done:</strong></p>"
        out += f"{part}{_chart(f)}{_numbers(f, run.state == DONE)}{card(_doubts(run, f, store))}"
        out += f"{_tables(f)}{_days(run, days)}"
    if run.state == DONE:
        link = f'<p><a class="button" href="/paper?run={run.id}#new">Trade these settings on paper</a></p>'
        out += (link if run.spec.day_stop else
                "<p>These settings are for research only: they have no day loss limit, which paper and live need.</p>")
    if run.state not in (WAITING, RUNNING):
        out += f'<p><a href="/runs?like={run.id}#new">Another backtest from these settings</a></p>'
        out += f'<p><a href="/compare?like={run.id}#new">Try other values of a setting, side by side</a></p>'
        out += '<button id="delete" type="button" class="danger">Delete this backtest</button>'
    out += f'<p id="message" role="alert" data-run="{run.id}"></p>'
    if run.ended_at and run.started_at:
        seconds = round((run.ended_at - run.started_at).total_seconds())
        out += (f'<p class="small under">Asked {_moment(run.asked_at)}, took {seconds // 60} min {seconds % 60} s, '
                f"version {html.escape(run.version)}.</p>")
    return out


def body(store: Store | None, runs: Runs, asked: str | None, like: str = "") -> tuple[int, str]:
    """(status code, the page's content) for `/runs` (filled in as the run `like`) and `/runs?id=<asked>`."""
    if asked is None:
        return 200, _list(store, runs, find(runs, like))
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
    first, last = span_of(store, data)
    spec = spec_of(data.get("settings", {}))
    return runs.ask(spec, first, last, prices=prices_for(store, spec, first, last), version=version, commit=commit)


def span_of(store: Store | None, data: dict[str, Any]) -> tuple[date, date]:
    stored = stored_days(store, INDEX) if store else []
    if not store or not stored:
        raise CannotRun("There are no prices here yet.")
    try:
        first, last = parse_date(data["from"]), parse_date(data["to"])
    except ValueError as e:
        raise CannotRun("Choose both days first.") from e
    if first > last:
        raise CannotRun("The first day must not be after the last day.")
    if first < stored[0] or last > stored[-1]:
        raise CannotRun(f"The stored prices go from {day_text(stored[0])} to {day_text(stored[-1])}.")
    return first, last


def spec_of(chosen: Any) -> Spec:
    if not isinstance(chosen, dict) or set(chosen) & {*spec_view.FIXED, "strategy"}:
        raise CannotRun("These are not settings.")
    try:
        return load(json.dumps({"strategy": STRATEGY} | chosen))
    except SpecError as e:
        raise CannotRun(spec_view.in_words(str(e))) from e


def prices_for(store: Store | None, spec: Spec, first: date, last: date) -> str:
    """Names the prices a run of these days is made with; refused if the market was closed on all of them."""
    assert store
    try:
        if not Backtest(store, spec).trading_days(first, last):
            raise CannotRun("The market was closed on all of these days.")
    except RuleMissing as e:
        raise CannotRun("The market's calendar does not reach these days yet.") from e
    return price_version(store)


def state(runs: Runs, asked: str) -> dict[str, Any] | None:
    run = find(runs, asked)
    return {"state": run.state, "done": run.days_done, "all": run.days_all} if run else None


def stop(runs: Runs, asked: str) -> bool:
    run = find(runs, asked)
    return bool(run and runs.stop(run.id))


def delete(runs: Runs, asked: str) -> bool:
    run = find(runs, asked)
    return bool(run and run.state not in (WAITING, RUNNING) and runs.delete(run.id))
