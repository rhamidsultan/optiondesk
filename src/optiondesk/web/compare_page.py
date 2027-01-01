"""Several values of one setting side by side, over the same days (PBI #215)."""
from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass
from datetime import date, time
from typing import Any

from optiondesk.backtest.engine import TRADED, Day
from optiondesk.backtest.results import figures
from optiondesk.backtest.runs import DONE, FAILED, RUNNING, WAITING, CannotRun, Run, Runs, outdated
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import Store
from optiondesk.spec import FIELDS, Spec
from optiondesk.web import spec_view
from optiondesk.web.parts import card, hero
from optiondesk.web.prices_page import NO_PRICES
from optiondesk.web.rules_page import day_text, number
from optiondesk.web.runs_page import CHANGED, INDEX, counted, days_form, find, prices_for, span, span_of, spec_of

HEAD = '<nav><a href="/runs">‹ Backtests</a></nav><h1>Compare</h1>'
FEWEST, MOST = 2, 6
SAME_DAYS = 0.9  # below this share of the days of another value, its smaller fall says less
FIRST = "leg_stop_pct"  # the setting the form starts with
CAN = tuple(name for name, f in FIELDS.items() if f.kind in (int, float, time) and name not in spec_view.FIXED)


@dataclass(frozen=True)
class Line:
    """What one value came to, in paise."""
    run: Run
    value: str
    net: int
    fall: int
    worst: int
    traded: int
    halves: tuple[int, int]


def _clock(text: str) -> str:
    """9:20, 09:20 and 09.20 alike. Nothing else: 09.20 read as a part of an hour would be 09:00."""
    found = re.fullmatch(r"(\d{1,2})[:.](\d{2})", text)
    if not found:
        raise ValueError(text)
    return f"{time(int(found[1]), int(found[2])):%H:%M}"


class ValuesWrong(CannotRun):
    """What is wrong stands in the field of the values, not elsewhere in the form."""


def _values(name: str, text: str) -> list[object]:
    """"30, 35 and 40" or "09:20 09:35" as the setting's own kind, each once, in the order given."""
    kind = FIELDS[name].kind
    if "rupees" in FIELDS[name].unit and re.search(r"\b\d{1,2},\d{3}\b", text):
        raise CannotRun("Write thousands without a comma: 1500, not 1,500. A comma stands between two values.")
    out: list[object] = []
    for part in re.split(r"[\s,;]+|\band\b", text.replace("₹", "").replace("%", "")):
        if not part:
            continue
        try:
            value: object = _clock(part) if kind is time else kind(part)
        except ValueError as e:
            example = "09:20, 09:35" if kind is time else "2, 3" if kind is int else "30, 35"
            raise CannotRun(f"“{part[:20]}” does not fit this setting. Write them like {example}.") from e
        if value not in out:
            out.append(value)
    if not FEWEST <= len(out) <= MOST:
        raise CannotRun(f"Give {FEWEST} to {MOST} different values, with a comma between them.")
    return out


# Where the usual example would clash with the usual value of another setting.
EXAMPLES = {"exit_time": "15:00, 15:15", "last_entry_time": "13:00, 14:00", "vix_max": "20, 25, 30"}


def _hint(name: str) -> str:
    """How many values, what they are counted in, and an example of them."""
    f = FIELDS[name]
    unit = "times in India" if f.kind is time else ("values, " if f.unit.startswith("per") else "values, in ") + f.unit
    usual = ("09:20, 09:35" if f.kind is time else "1, 2, 3" if f.kind is int else
             "2000, 4000, 6000" if "rupees" in f.unit and name != "stop_order_step" else
             "30, 35, 40" if name == FIRST else "0, 5, 10" if "; 0 = " in f.label else "5, 10, 15")
    example = EXAMPLES.get(name, usual)
    zero = f.label.partition("; 0 = ")[2]
    return html.escape(f"{FEWEST} to {MOST} {unit}, for example {example}" + (f"; 0 = {zero}" if zero else ""))


def _form(stored: list[date], like: Run | None) -> str:
    spec = like.spec if like else Spec()
    first, last = (like.first, like.last) if like else (stored[0], stored[-1])
    note = f'<p>The other settings and the days are those of <a href="/runs?id={like.id}">that backtest</a>.</p>' if (
        like) else ""
    groups = "".join(
        f'<optgroup label="{title}">' + "".join(
            f'<option value="{n}" data-hint="{_hint(n)}"{" selected" if n == FIRST else ""}>'
            f'{html.escape(spec_view.label(n))}</option>'
            for n in names if n in CAN) + "</optgroup>"
        for title, names in spec_view.GROUPS if set(names) & set(CAN))
    return (f'<section class="card"><h2 id="new">New comparison</h2>{note}<form id="ask" class="pick two" novalidate>'
            f'<div class="wide-cell"><label for="setting">Setting to try</label><select id="setting">{groups}</select>'
            '</div><div class="wide-cell"><label for="values">Values, with a comma between them '
            f'<small id="hint">{_hint(FIRST)}</small></label><input id="values" type="text" maxlength="100" '
            'autocomplete="off" aria-describedby="message" required><p id="message" role="alert"></p></div>'
            f"{days_form(stored, first, last)}"
            f'<details class="wide-cell"><summary>The other settings</summary>'
            '<p class="small">For the setting you try, only the values above are used.</p>'
            f"{spec_view.form(spec)}</details>"
            '<button type="submit">Compare</button></form></section>')


def _line(run: Run, days: list[Day], middle: date) -> Line:
    f = figures(days)
    traded = [d for d in days if d.state == TRADED]
    early = sum(d.net for d in traded if d.date < middle)
    return Line(run, spec_view.with_unit(run.varied, getattr(run.spec, run.varied)), f.net, f.drawdown.amount,
                f.worst[1] if f.worst else 0, f.traded, (early, sum(d.net for d in traded) - early))


def _whole(paise: int, sign: bool = True) -> str:
    """Whole rupees, so that the columns fit on a phone; the exact amount stands in the value's own backtest."""
    size = number(round(abs(paise) / 100))
    if not sign or size == "0":
        return f"₹{size}"
    return f'<span class="whole {"up" if paise > 0 else "down"}">{"+" if paise > 0 else "−"}\u2060₹{size}</span>'


def _table(lines: list[Line], calmest: set[int], middle: date) -> str:
    """A block for each value, its figures always in the same places: nothing to swipe on a phone."""
    def block(x: Line) -> str:
        best = x.run.id in calmest
        doubt = ' <span class="chip doubt">do not trust</span>' if x.run.second[1] else ""
        mark = ' <span class="chip on">smallest fall</span>' if best else ""
        figures_ = (("Deepest fall", _whole(x.fall, False)), ("Result", _whole(x.net)), ("Worst day", _whole(x.worst)),
                    (f"Before {day_text(middle)[4:-5]}", _whole(x.halves[0])), ("From then on", _whole(x.halves[1])),
                    ("Days traded", str(x.traded)))
        cells = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in figures_)
        return (f'<li{" class=\"best\"" if best else ""}><p><a href="/runs?id={x.run.id}">{x.value}</a>'
                f"{mark}{doubt}</p>"
                f"<dl>{cells}</dl></li>")

    return f'<ul class="tried">{"".join(map(block, lines))}</ul>'


def _calmest(lines: list[Line], ended: bool) -> tuple[set[int], str]:
    """(the runs with the smallest fall, what to know about that). None while they run, of a doubtful result, or when
    they were not made alike."""
    some = [x for x in lines if x.traded and not x.run.second[1]]
    if len({(x.run.prices, x.run.version, x.run.commit) for x in lines}) > 1:
        return set(), ("<strong>Not quite alike:</strong> prices came in or the app changed between two of them. "
                       "Compare again before you choose.")
    if not ended or len(some) < 2:
        return set(), ""
    least = min(x.fall for x in some)
    if all(x.fall == least for x in some):
        return set(), "All of them fell equally far."
    few, many = min(some, key=lambda x: x.traded), max(some, key=lambda x: x.traded)
    why = ""
    if few.traded < many.traded * SAME_DAYS:
        why = (f"{few.value} traded on {counted(few.traded, 'day', 'days')}, {many.value} on {many.traded}: with fewer "
               "days the fall is smaller by itself.")
    return {x.run.id for x in some if x.fall == least}, why


def _doubts(tried: list[Run], lines: list[Line], store: Store | None) -> str:
    notes = ["The best of several values is partly luck. A value is worth more when its neighbours came out much the "
             "same, and when it made money in both halves of the days."]
    lost = [x.value for x in lines if min(x.halves) < 0]
    if lines and not any(x.traded for x in lines):
        notes.append("None of them traded on these days.")
    elif lost:
        notes.append(f"Lost money in at least one half: {', '.join(lost)}.")
    elif lines:
        notes.append("None of them lost money in one of the halves.")
    if store and any(outdated(r, store) for r in tried if r.state == DONE):
        notes.append(CHANGED.replace("this backtest was", "these backtests were"))
    notes.append("Try the value you choose on paper before anything else: those are days it was not chosen on.")
    return "<ul>" + "".join(f"<li>{n}</li>" for n in notes) + "</ul>"


def _one(runs: Runs, tried: list[Run], store: Store | None) -> str:
    one = tried[0]
    ended = [r for r in tried if r.state not in (WAITING, RUNNING)]
    title = hero(html.escape(spec_view.label(one.varied)), more=f"<small>{span(one)}</small>")
    out = f"{HEAD}{title}"
    if len(ended) < len(tried):
        out += (f'<p class="status" id="progress" data-run="{one.series}" data-state="{_mark(tried)}">{len(ended)} of '
                f"{counted(len(tried), 'value', 'values')} done. Each takes a minute or so; you can leave this page."
                f'<progress id="bar" max="{len(tried)}" value="{len(ended)}" aria-label="Values done"></progress></p>'
                '<button id="stop" type="button" class="quiet">Stop the rest</button>'
                '<p id="message" role="alert"></p>')
    done = [r for r in tried if r.state == DONE]
    lines: list[Line] = []
    if done:
        days = {r.id: runs.days(r.id) for r in done}
        every = [d.date for d in days[done[0].id]]
        middle = every[len(every) // 2] if every else one.first
        lines = [_line(r, days[r.id], middle) for r in done]
        calmest, why = _calmest(lines, len(ended) == len(tried))
        note = ('<p class="small under">In whole rupees, after charges and assumed slippage. '
                f"The second half starts on {day_text(middle)}. Tap a value for its own backtest.</p>")
        out += card(_table(lines, calmest, middle) + (f"<p>{why}</p>" if why else "") + note, "Side by side")
    for r in tried:
        if r.state not in (DONE, WAITING, RUNNING):
            value = spec_view.with_unit(r.varied, getattr(r.spec, r.varied))
            end = f"could not be finished: {html.escape(r.note)}" if r.state == FAILED else "was stopped"
            out += f'<p class="status">{value} {end}</p>'
    out += card(_doubts(tried, lines, store), "How sure is this") if lines else ""
    usual = [f for f in spec_view.changed(one.spec) if not f.startswith(spec_view.label(one.varied))]
    changed = "".join(f"<li>{c}</li>" for c in usual)
    out += (f"<details><summary>The other settings</summary><ul>{changed}</ul></details>"
            if usual else "<p>All other settings are the usual ones.</p>")
    out += f'<p><a href="/compare?like={one.id}">Try other values</a></p>'
    if len(ended) == len(tried):
        out += '<button id="delete" type="button" class="danger">Delete this comparison</button>'
        out += f'<p id="message" role="alert" data-run="{one.series}"></p>'
    return out


def _mark(tried: list[Run]) -> str:
    """Changes when one of them ends, so the page is loaded again."""
    return f"{sum(r.state not in (WAITING, RUNNING) for r in tried)} ended"


def body(store: Store | None, runs: Runs, asked: str | None, like: str = "") -> tuple[int, str]:
    """(status code, the page's content) for `/compare` (filled in as the run `like`) and `/compare?id=<asked>`."""
    if asked is not None:
        tried = _series(runs, asked)
        if not tried:
            return 404, (f'{HEAD}<p class="status closed"><strong>There is no such comparison.</strong> It may have '
                         "been deleted.</p>")
        return 200, _one(runs, tried, store)
    stored = stored_days(store, INDEX) if store else []
    if not stored:
        return 200, HEAD + NO_PRICES
    return 200, (f"{HEAD}<p>Try several values of one setting over the same days, and see which one has the "
                 "smallest fall. "
                 f"No order is placed.</p>{_form(stored, find(runs, like))}")


def _series(runs: Runs, asked: str) -> list[Run]:
    return runs.series(int(asked)) if asked.isascii() and asked.isdigit() and len(asked) < 16 else []


# --- what the page asks of the server

def ask(store: Store | None, runs: Runs, data: dict[str, Any], version: str, commit: str) -> int:
    """Raises CannotRun with what to say."""
    name = data["setting"]
    if name not in CAN:
        raise CannotRun("Choose a setting first.")
    first, last = span_of(store, data)
    chosen = data.get("settings", {})
    base = spec_of(chosen)
    specs: list[Spec] = []
    try:
        values = _values(name, data["values"])
    except CannotRun as e:
        raise ValuesWrong(str(e)) from e
    for value in values:
        known = {k: f"{v:%H:%M}" if isinstance(v, time) else v for k, v in asdict(base).items()
                 if k not in spec_view.FIXED}
        try:
            specs.append(spec_of(known | {name: value}))
        except CannotRun as e:
            raise ValuesWrong(str(e)) from e
    prices = prices_for(store, specs[0], first, last)
    return runs.ask_several(specs, name, first, last, prices=prices, version=version, commit=commit)


def state(runs: Runs, asked: str) -> dict[str, Any] | None:
    tried = _series(runs, asked)
    return {"state": _mark(tried)} if tried else None


def stop(runs: Runs, asked: str) -> bool:
    return bool(_series(runs, asked)) and runs.stop_series(int(asked))


def delete(runs: Runs, asked: str) -> bool:
    return bool(_series(runs, asked)) and runs.delete_series(int(asked))
