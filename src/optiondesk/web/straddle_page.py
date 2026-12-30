"""The price of a straddle through a day, as a chart (PBI F-20, #193).

The charts are drawn here as SVG and need no script; static/app.js adds the line that follows the finger. The page's
security policy allows no inline styles, so looks come from classes in static/app.css.
"""
from __future__ import annotations

import html
import json
import re
from bisect import bisect_left
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from urllib.parse import urlencode

from optiondesk import settings
from optiondesk.contracts import atm_strike_step
from optiondesk.prices.coverage import COMPLETE, in_words, one_day
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import BAR, Store
from optiondesk.prices.straddle import CannotDraw, MarketClosed, Minute, Pair, Trade, pair
from optiondesk.reference import parse_date
from optiondesk.rules import RuleMissing
from optiondesk.web.parts import card, hero
from optiondesk.web.prices_page import NAMES, NO_PRICES, spans
from optiondesk.web.rules_page import day_text, number, rupees

INDEX = "NIFTY"
START = '<h1>Straddle chart</h1>'
WIDTH, GUTTER = 350, 58  # the numbers of the scale stand in the gutter
PLOT = WIDTH - GUTTER
SERIES = (("both", "Both together"), ("call", "Call"), ("put", "Put"))
Point = tuple[float, float | None]


@dataclass(frozen=True)
class Asked:
    day: date
    at: time
    strike: int | None = None
    expiry: date | None = None

    def link(self, text: str, extra: str = "", **changes: object) -> str:
        values = {"date": self.day, "time": f"{self.at:%H:%M}", "strike": self.strike, "expiry": self.expiry} | changes
        query = urlencode({k: str(v) for k, v in values.items() if v is not None})
        return f'<a href="/straddle?{html.escape(query)}#result"{extra}>{text}</a>'


def money(value: float) -> str:
    return rupees(round(value * 100))


def points(value: float) -> str:
    """An index price."""
    return money(value)[1:]


def signed(paise: int) -> str:
    """With its sign, and never broken after it (a word joiner): a loss would read as a gain."""
    sign, kind = ("", "") if not paise else ("+\u2060", " up") if paise > 0 else ("−\u2060", " down")
    return f'<span class="whole{kind}">{sign}{rupees(abs(paise))}</span>'


# --- the drawing

def ticks(low: float, high: float) -> list[float]:
    """Three to five round numbers from `low` to `high`."""
    span = max(high - low, 0.01)
    size = 10.0 ** (len(str(int(span))) - 1) if span >= 1 else 0.1
    step = next(s for m in (0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10) if span / (s := m * size) <= 4)
    first = -(-low // step)
    return [round((first + n) * step, 4) for n in range(6) if (first + n) * step <= high + 1e-9]


def _plain(value: float) -> str:
    return number(round(value)) if value == round(value) else str(value)


class Panel:
    """One chart: minutes from left to right, prices from bottom to top."""

    def __init__(self, first: datetime, last: datetime, low: float, high: float, height: int, top: int,
                 plot: int = PLOT) -> None:
        self.first, self.length, self.plot = first, (last - first).total_seconds(), plot
        self.low, self.high, self.height, self.top = low, high, height, top

    def x(self, at: datetime) -> float:
        return round((at - self.first).total_seconds() / self.length * self.plot, 1)

    def y(self, value: float) -> float:
        return round(self.top + (self.high - value) / (self.high - self.low) * (self.height - self.top), 1)

    def line(self, minutes: list[Minute], value: Callable[[Minute], float | None], name: str) -> str:
        """A path with a gap wherever a price is missing; a lone price between two gaps is a dot."""
        parts, run = [], []
        for m in [*minutes, None]:
            price = value(m) if m else None
            if m and price is not None:
                run.append(f"{self.x(m.at)},{self.y(price)}")
            elif run:
                parts.append("M" + "L".join(run if len(run) > 1 else run * 2))
                run = []
        return f'<path class="line {name}" d="{"".join(parts)}"/>' if parts else ""

    def frame(self, hours: bool, label: Callable[[float], str] | None = None) -> str:
        out = []
        for t in ticks(self.low, self.high):
            y, text = self.y(t), (label or _plain)(t)
            out.append(f'<line class="grid" x1="0" x2="{self.plot}" y1="{y}" y2="{y}"/>'
                       f'<text x="{WIDTH}" y="{y + 5}" text-anchor="end">{text}</text>')
        if hours:
            for h in (10, 12, 14):
                at = self.first.replace(hour=h, minute=0)
                if 0 <= (at - self.first).total_seconds() <= self.length:
                    out.append(f'<text x="{self.x(at)}" y="{self.height + 20}" text-anchor="middle">{h}:00</text>')
        return "".join(out)

    def mark(self, trade_at: datetime) -> str:
        x = self.x(trade_at)
        return f'<line class="mark" x1="{x}" x2="{x}" y1="{self.top - 4}" y2="{self.height}"/>'


def _svg(panel: Panel, body: str, title: str, below: int) -> str:
    return (f'<svg viewBox="0 0 {WIDTH} {panel.height + below}" role="img" aria-label="{title}" data-top="{panel.top}" '
            f'data-bottom="{panel.height}">{body}<line class="cross" x1="0" x2="0" y1="{panel.top}" '
            f'y2="{panel.height}"/></svg>')


@dataclass(frozen=True)
class Mark:
    """A sale or a purchase of one of the two options."""
    at: datetime
    name: str  # call or put
    price: float
    sold: bool


def charts(p: Pair, marks: Sequence[Mark] | None = None) -> str:
    """The day's prices; with `marks` those sales and purchases, otherwise the pair sold and bought back whole."""
    minutes = p.minutes
    first, last = minutes[0].at - BAR, minutes[-1].at
    prices = [v for m in minutes for v in (m.both, m.call, m.put) if v is not None]
    whole = p if marks is None and p.sold else None
    traded = [t.at for t in (whole.sold, whole.bought) if t] if whole else []
    options = Panel(first, last, 0, max(prices) * 1.04, 230, 26)
    body = options.frame(False, lambda t: f"₹{_plain(t)}") + "".join(map(options.mark, traded))
    body += options.line(minutes, lambda m: m.call, "call") + options.line(minutes, lambda m: m.put, "put")
    body += options.line(minutes, lambda m: m.both, "both")
    for trade in (whole.sold, whole.bought) if whole else ():
        if trade:
            body += f'<circle class="dot" cx="{options.x(trade.at)}" cy="{options.y(trade.both)}" r="5"/>'
    drawn: list[tuple[float, float]] = []
    for m in marks or ():
        x, y = options.x(m.at), options.y(m.price)
        while any(abs(x - a) < 10 and abs(y - b) < 10 for a, b in drawn):  # beside a mark it would cover
            x = round(x + 10, 1)
        drawn.append((x, y))
        body += f'<circle class="dot {m.name} {"sold" if m.sold else "bought"}" cx="{x}" cy="{y}" r="5"/>'
    x, end = options.x(p.entry), options.x(p.exit)
    if whole:
        body += f'<text x="{max(x, 0)}" y="15" text-anchor="{"start" if x < PLOT - 60 else "end"}">sold</text>'
    if whole and whole.bought and end - x > 110:
        body += f'<text x="{end}" y="15" text-anchor="end">bought back</text>'
    known = [m.index for m in minutes if m.index is not None]
    out = _svg(options, body, f"Price of the {number(p.strike)} call and put, and both together", 4)
    if known:
        low, high = min(*known, p.strike), max(*known, p.strike)
        room = max(high - low, 1) * 0.08
        index = Panel(first, last, low - room, high + room, 130, 10)
        y = index.y(p.strike)
        body = (index.frame(True) + f'<line class="limit" x1="0" x2="{PLOT - 8}" y1="{y}" y2="{y}"/>'
                + "".join(map(index.mark, traded)) + index.line(minutes, lambda m: m.index, "index"))
        still = f". NIFTY stands still from {p.frozen:%H:%M}, in the closing auction" if p.frozen else ""
        out += ('<p class="legend-line"><span class="key index"></span>NIFTY <span class="key limit"></span>'
                f"strike {number(p.strike)}{still}</p>"
                + _svg(index, body, "NIFTY through the day, with the strike", 26))
    data = [[f"{m.at:%H:%M}", m.both, m.call, m.put, m.index, options.x(m.at)] for m in minutes]
    keys = " ".join(f'<span class="key {name}"></span>{text}' for name, text in SERIES)
    if marks:
        keys += ('</p><p class="legend-line"><span class="ring sold"></span>sold <span class="ring"></span>bought back'
                 "<small>The marks stand at the traded price; the list includes slippage. The prices you touch are "
                 "those at the end of a minute.</small>")
    return (f'<figure id="chart" tabindex="0" role="group" aria-label="Prices through the day; use the left and right '
            f'arrow keys" data-width="{WIDTH}" '
            f'data-points="{html.escape(json.dumps(data, separators=(",", ":")))}">'
            f'<p class="legend-line">{keys}</p><p id="readout" class="readout" role="status">Touch the chart, or use '
            f"the arrow keys, to see the prices at a time.</p>{out}</figure>")


# --- words and numbers

def _trade(trade: Trade | None, seen: str = "") -> str:
    if not trade:
        return "no price at that time"
    return f"{money(trade.both)}<small>call {trade.call:.2f}, put {trade.put:.2f}{seen}</small>"


def _result(p: Pair) -> str:
    old = f" at {p.index_at:%H:%M}" if p.index_at and p.index_at != p.entry else ""
    left = p.exit > p.entry
    rows = [(f"If sold at {p.entry:%H:%M}", _trade(p.sold, f", NIFTY {points(p.index)}{old}" if p.index else "")),
            (f"If bought back at {p.exit:%H:%M}" if left else "If bought back",
             _trade(p.bought) if left else "no minute was left that day")]
    if not p.sold:
        rows.pop()
    gross, costs = p.gross, p.charges()
    if gross is not None and costs is not None:
        word = "lost" if gross < costs else "made"
        rows.append((f"One lot of {p.lot} would have {word}", f"{signed(gross - costs)}<small>{signed(gross)} "
                     f"before {rupees(costs)} of charges at Zerodha</small>"))
    found = p.extremes()
    if found:
        holes = f"<small>{number(p.unseen)} minutes have no price</small>" if p.unseen else ""
        rows += [(name, f"{money(m.both or 0)} at {m.at:%H:%M}{holes}")
                 for name, m in (("Lowest in between", found[0]), ("Highest in between", found[1]))]
    lines = "".join(f"<dt>{a}</dt><dd>{b}</dd>" for a, b in rows)
    usual = settings.straddle().exit_time
    late = f" From {usual:%H:%M} on it is bought back in the last minute." if left and p.exit.time() != usual else ""
    return (f'<dl class="rows">{lines}</dl><p class="small under"><strong>No order was placed.</strong> Prices are the '
            "first traded ones of the minute; a real order fills at the bid or the ask, a little worse. The strategy's "
            "stops, re-entries, last entry time and day filters are not used here. Lowest and highest are counted at "
            f"the end of each minute.{late} All times are India's (IST).</p>")


def table(p: Pair) -> str:
    def cell(value: float | None) -> str:
        return "–" if value is None else points(value)

    rows = "".join(f'<tr><th scope="row">{m.at:%H:%M}</th><td>{cell(m.both)}</td><td>{cell(m.call)}</td>'
                   f"<td>{cell(m.put)}</td><td>{cell(m.index)}</td></tr>" for m in p.minutes if m.at.minute % 15 == 0)
    head = "".join(f'<th scope="col">{name}</th>' for name in ("Time", "Both", "Call", "Put", "NIFTY"))
    return ('<details><summary>Prices every 15 minutes</summary><div class="wide" tabindex="0" role="group" '
            'aria-label="Prices every 15 minutes"><table class="prices">'
            f"<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div></details>")


def _choices(asked: Asked, p: Pair, step: int) -> str:
    def strike(value: int, text: str) -> str:
        return asked.link(text, f' aria-label="Strike {number(value)}"', strike=value)

    # only ‹ and › choose a strike; otherwise it follows the money at every time and expiry
    middle = ("<span>at the money</span>" if p.strike == p.money else "<span></span>" if p.money is None
              else asked.link(f"at the money: {number(p.money)}", strike=None))
    lower, higher = (p.strike - 1) // step * step, (p.strike // step + 1) * step
    out = (f'<nav class="steps" aria-label="Strikes">{strike(lower, f"‹ {number(lower)}")}{middle}'
           f'{strike(higher, f"{number(higher)} ›")}</nav>')
    links = [asked.link(f"{day_text(e, year=False)}", ' aria-current="true"' if e == p.expiry else "", expiry=e)
             for e in p.expiries]
    return f'{out}<nav class="steps choice" aria-label="Expiries"><span>Expiry</span>{"".join(links)}</nav>'


def _day_note(store: Store, day: date) -> str:
    found = one_day(store, INDEX, day)
    if found.state == COMPLETE:
        return ""
    why = in_words(found)
    gaps = found.report["coverage"]["options"]["empty"] if found.report and "coverage" in found.report else []
    if gaps:
        why.append(f"no option price {spans(gaps)}")
    return (f'<p class="status"><strong>The prices of this day are {found.state}</strong>'
            f'{": " + "; ".join(why)}. <a href="/data?date={day}#day">See the day</a></p>')


def _form(asked: Asked, stored: list[date]) -> str:
    place = bisect_left(stored, asked.day)
    before = stored[place - 1] if place > 0 else None
    after = next((d for d in stored[place:] if d > asked.day), None)

    def step(day: date | None, text: str, label: str) -> str:
        if not day:
            return "<span></span>"
        return asked.link(text.format(day_text(day, year=False)), f' aria-label="{label}, {day_text(day)}"', date=day,
                          strike=None, expiry=None)

    kept = "".join(f' data-{k}="{v}"' for k, v in (("strike", asked.strike), ("expiry", asked.expiry)) if v)
    return ('<section class="card">'
            f'<form id="pick" class="pick two" novalidate{kept}><div><label for="day">Day</label>'
            f'<input id="day" type="date" required value="{asked.day}" min="{stored[0]}" max="{stored[-1]}"></div>'
            '<div><label for="time">Sold at (IST)</label>'
            f'<input id="time" type="time" required value="{asked.at:%H:%M}"></div>'
            '<button type="submit">Show</button></form>'
            '<p id="message" role="alert"></p><nav class="steps" aria-label="Days">'
            f'{step(before, "‹ {}", "Day before")}{step(after, "{} ›", "Next day")}</nav></section>')


def _no_chart(day: date) -> str:
    return f'<p class="status closed" id="result"><strong>No chart of {day_text(day)}.</strong>'


def _read(query: Mapping[str, str], last: date) -> Asked:
    """Raises ValueError with what to say."""
    try:
        day = parse_date(query["date"]) if "date" in query else last
        expiry = parse_date(query["expiry"]) if "expiry" in query else None
    except ValueError as e:
        raise ValueError("That is not a day.") from e
    text = query.get("time", f"{settings.straddle().entry_time:%H:%M}")
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", text):
        raise ValueError("That is not a time.")
    strike = query.get("strike")
    if strike is not None and not re.fullmatch(r"[1-9]\d{2,5}", strike):
        raise ValueError("That is not a strike.")
    return Asked(day, time.fromisoformat(text), int(strike) if strike else None, expiry)


def body(store: Store | None, query: Mapping[str, str]) -> tuple[int, str]:
    """(status code, the page's content) for `/straddle?date=&time=&strike=&expiry=`; each may be left out."""
    stored = stored_days(store, INDEX) if store else []
    if not store or not stored:
        return 200, START + NO_PRICES
    try:
        asked = _read(query, stored[-1])
    except ValueError as e:
        return 400, (f'{START}{_form(Asked(stored[-1], settings.straddle().entry_time), stored)}'
                     f'<p class="status closed"><strong>{e}</strong> Choose above.</p>')
    top = START + _form(asked, stored)
    absent = f"Its prices are not here. Stored are {day_text(stored[0])} to {day_text(stored[-1])}."
    try:
        p = pair(store, INDEX, asked.day, asked.at, settings.straddle().exit_time, expiry=asked.expiry,
                 strike=asked.strike)
        step = atm_strike_step(INDEX, on=asked.day)
    except CannotDraw as e:
        why = absent if asked.day not in stored and not isinstance(e, MarketClosed) else e
        return 200, f"{top}{_no_chart(asked.day)} {why}</p>"
    except RuleMissing:
        return 200, f"{top}{_no_chart(asked.day)} The market rules of that day are not known.</p>"
    if asked.day not in stored:
        return 200, f"{top}{_no_chart(asked.day)} {absent}</p>"
    expires = "this day" if p.expiry == p.day else day_text(p.expiry)
    title = hero(f"{number(p.strike)} straddle, {day_text(p.day)}", more=f"<small>Expires {expires}.</small>")
    head, choices = f"{title}{_day_note(store, p.day)}", _choices(asked, p, step)
    if not any(m.call is not None or m.put is not None for m in p.minutes):
        return 200, (f"{top}{head}{card(choices)}"
                     '<p class="status closed"><strong>No prices of this strike and expiry are stored.'
                     "</strong></p>")
    named = ", ".join(f"{NAMES.get(s, html.escape(s))} ({number(n)} minutes)" for s, n in p.sources.most_common())
    return 200, (f"{top}{head}{card(choices + charts(p))}{card(_result(p))}{table(p)}"
                 f'<p class="small under">Option prices from {named}, call and put counted apart.</p>')
