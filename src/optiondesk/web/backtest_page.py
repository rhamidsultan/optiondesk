"""What the straddle did on one day, trade by trade (PBI B-15, #38; BT-12)."""
from __future__ import annotations

import html
from bisect import bisect_left, bisect_right
from datetime import date

from optiondesk import settings
from optiondesk.backtest.engine import TRADED, Backtest, Day, Move
from optiondesk.backtest.leg import REENTERED, STOPPED
from optiondesk.backtest.recheck import differences
from optiondesk.backtest.runs import Run, outdated
from optiondesk.backtest.session import BY_HAND, DAY_STOP, DAY_TARGET, ENTRY, LAST_PRICE, SELL, SQUARE_OFF, Trade
from optiondesk.contracts import order_sizes
from optiondesk.prices.coverage import THIN, one_day
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import Store
from optiondesk.prices.straddle import CannotDraw, pair
from optiondesk.reference import parse_date
from optiondesk.rules import RuleMissing
from optiondesk.spec import Spec
from optiondesk.web import spec_view
from optiondesk.web.parts import FILLED, card, hero
from optiondesk.web.prices_page import NAMES, NO_PRICES
from optiondesk.web.rules_page import day_text, number, rupees
from optiondesk.web.straddle_page import Mark, charts, points, signed, table

INDEX = "NIFTY"
START = '<nav><a href="/runs">‹ Backtests</a></nav><h1>Backtest of a day</h1>'
LEGS = {"CE": "call", "PE": "put"}


def _of(run: Run | None) -> str:
    """Keeps the settings of a stored run while going from day to day."""
    return f"&amp;run={run.id}" if run else ""


def _form(asked: date, stored: list[date], run: Run | None = None) -> str:
    before = bisect_left(stored, asked) - 1
    after = bisect_right(stored, asked)

    def step(place: int, text: str, label: str) -> str:
        if not 0 <= place < len(stored):
            return "<span></span>"
        day = stored[place]
        return (f'<a href="/backtest?date={day}{_of(run)}#result" aria-label="{label}, {day_text(day)}">'
                f"{text.format(day_text(day, year=False))}</a>")

    kept = f' data-run="{run.id}"' if run else ""
    return (f'<section class="card"><form id="pick" class="pick" novalidate{kept}><label for="day">Day</label>'
            f'<input id="day" type="date" required value="{asked}" min="{stored[0]}" max="{stored[-1]}">'
            '<button type="submit">Show</button></form>'
            '<p id="message" role="alert"></p><nav class="steps" aria-label="Days">'
            f'{step(before, "‹ {}", "Day before")}{step(after, "{} ›", "Next day")}</nav></section>')


def reason_of(t: Trade, spec: Spec) -> str:
    level = f"₹{t.level:.2f}" if t.level is not None else ""
    if t.reason == STOPPED:
        jumped = t.traded > (t.level or 0)
        return f"stop at {level}; " + (f"the minute began at ₹{t.traded:.2f}" if jumped else
                                       f"the minute's high was ₹{t.high:.2f}")
    if t.reason == REENTERED:
        since = f"{spec.reentry_drop_pct:g}% below its high" if spec.reentry_drop_pct else "back at its first price"
        return f"{since}, {level}"
    return {ENTRY: "", SQUARE_OFF: "exit time", DAY_STOP: "the day's loss limit, seen when the minute was "
                                                          "over", DAY_TARGET: "the day's profit target",
            LAST_PRICE: "no later price was there", BY_HAND: "you closed it"}[t.reason]


def _lines(day: Day) -> list[Trade | Move]:
    """Trades and moved stops in the order they happened; in one minute the trades come first."""
    return sorted([*day.trades, *day.moves], key=lambda line: line.at)


def trades_table(day: Day, spec: Spec) -> str:
    out = ""
    for line in _lines(day):
        leg = LEGS[line.right]
        if isinstance(line, Trade):
            again = " again" if line.reason == REENTERED else ""
            what, why = f"{'Sold' if line.side == SELL else 'Bought back'} the {leg}{again}", reason_of(line, spec)
        else:
            what, why = f"Stop of the {leg} moved", "to its sold price, because the other one stopped"
        note = "" if isinstance(line, Trade) else ' class="note"'
        out += f"<tr{note}><td>{line.at:%H:%M}</td><td>{what}{_small(why)}</td><td>{line.price:.2f}</td></tr>"
    head = "".join(f'<th scope="col">{name}</th>' for name in ("Time", "What", "₹"))
    return (f'<div class="wide"><table class="trades"><thead><tr>{head}</tr></thead><tbody>{out}</tbody></table>'
            "</div>")


def _small(text: str) -> str:
    return f"<small>{text}</small>" if text else ""


def _money(day: Day, spec: Spec) -> str:
    orders = len(day.trades) * len(order_sizes(INDEX, day.quantity, day.quantity // spec.lots, on=day.date))
    before = f"{signed(day.gross)} before {rupees(day.charges)} of charges at Zerodha for {orders} orders"
    return (f'<dl class="rows"><dt>Result</dt><dd>{signed(day.net)}{_small(before)}</dd><dt>Slippage in it</dt>'
            f"<dd>{rupees(day.slippage)}{_small('assumed: orders fill worse than the traded price')}</dd></dl>")


def as_csv(store: Store | None, asked: str | None, spec: Spec | None = None) -> str | None:
    """The lines of the day's page, trades with their charges; None when there is no such day."""
    try:
        chosen = parse_date(asked or "")
        found = list(Backtest(store, spec or Spec()).run(chosen, chosen)) if store else []
    except (ValueError, RuleMissing):
        return None
    if not found:
        return None
    head = "date time strike right expiry side units price market_price level reason charges prices_from"
    out = [tuple(head.split())]
    for day in found:
        for t in _lines(day):
            contract = (str(day.date), f"{t.at:%H:%M}", str(day.strike), t.right, str(day.expiry))
            if isinstance(t, Trade):
                out.append((*contract, t.side, str(day.quantity), f"{t.price:.2f}", f"{t.traded:.2f}",
                            "" if t.level is None else f"{t.level:.2f}", t.reason, f"{t.charges / 100:.2f}", t.source))
            else:
                out.append((*contract, "", "", f"{t.price:.2f}", "", "", t.kind, "", ""))
    return "".join(",".join(line) + "\n" for line in out)


def _morning(day: Day) -> str:
    seen = []
    if day.vix is not None:
        seen.append(f"India VIX {day.vix:.2f}")
    if day.gap is not None:
        seen.append(f"NIFTY opened {abs(day.gap):.2f}% {'above' if day.gap >= 0 else 'below'} the close before")
    return "; ".join([*seen, *day.events])


def _doubts(store: Store, day: Day, spec: Spec) -> str:
    """What the result rests on, and what in it is a guess."""
    out = []
    _, found = differences(store, spec, settings.fills(), [day])
    out.append("A second calculation makes the same trades." if not found else
               "<strong>A second calculation makes other trades. Do not trust this result.</strong>")
    ordinary = [t for t in day.trades if t.reason not in (STOPPED, REENTERED)]
    quoted = sum(t.quoted for t in ordinary)
    if quoted:
        out.append(f"{quoted} of {len(ordinary)} sales and purchases that are not a stop or a re-entry filled at the bid or "
                   "ask that was recorded at that moment.")
    if quoted < len(day.trades):
        out.append(FILLED)
    if any(t.reason == STOPPED and t.high and t.level and t.high > t.traded for t in day.trades):
        out.append("A stop inside a minute is bought at its own level, however far the price ran in that minute.")
    out.append("The backtest has not been compared with real days yet. Do not decide with it alone.")
    names = [NAMES.get(s, s) for s in day.sources]
    out.append(f"Prices from {' and '.join(names)}.")
    if "truedata" in day.sources:
        out.append("TrueData's highs reach less far than Zerodha's, so a stop may have been missed.")
    if len(day.sources) > 1:
        out.append("The day mixes prices of several sources; the file of the trades names each one's.")
    if one_day(store, INDEX, day.date).state == THIN:
        out.append("The prices of this day are thin, but not those of the two options it sold, up to their close.")
    if day.both_crossed:
        out.append(f"In {_minutes(day.both_crossed)} both options reached a level; which came first is a guess.")
    if day.only_touched:
        out.append(f"{day.only_touched} of the sales happened inside a minute that ended above its level.")
    out.append("The exchange's daily price limits are not stored: an option that reached one could not be bought back.")
    if day.waited:
        out.append(f"Orders waited {_minutes(day.waited)} for a price.")
    if day.unseen:
        out.append(f"In {_minutes(day.unseen)} an option it had sold had no price, so its stop could not be seen.")
    return "<h2>How sure is this</h2><ul>" + "".join(f"<li>{line}</li>" for line in out) + "</ul>"


def _minutes(n: int) -> str:
    return f"{number(n)} minute{'s' if n != 1 else ''}"


def _whose(run: Run | None) -> str:
    return "the settings of that backtest" if run else "optiondesk's usual settings, not those of your Algo Lab session"


def body(store: Store | None, asked: str | None, run: Run | None = None, spec: Spec | None = None) -> tuple[int, str]:
    """(status code, the page's content) for `/backtest?date=<asked>`; without a date it is the last stored day. With a
    stored run the day has that run's settings."""
    stored = stored_days(store, INDEX) if store else []
    if not store or not stored:
        return 200, START + NO_PRICES
    try:
        chosen = parse_date(asked) if asked is not None else stored[-1]
    except ValueError:
        return 400, (f'{START}{_form(stored[-1], stored, run)}<p class="status closed"><strong>That is not a day.'
                     "</strong> Choose above.</p>")
    spec = run.spec if run else spec or Spec()
    top = START + _form(chosen, stored, run)
    if run:
        top += f'<p><a href="/runs?id={run.id}">‹ The backtest this day belongs to</a></p>'
        if outdated(run, store):
            top += ('<p class="status">The prices or the app changed since that backtest was made, so this day may '
                    "differ from its line there.</p>")

    def nothing(why: str, more: str = "") -> tuple[int, str]:
        return 200, (f'{top}{hero(f"Backtest, {day_text(chosen)}: {"nothing sold" if more else "none"}")}'
                     f'<p class="status closed">{why}</p>{more}{spec_view.listed(spec)}')

    if not stored[0] <= chosen <= stored[-1]:
        return nothing(f"Its prices are not here. Stored are {day_text(stored[0])} to {day_text(stored[-1])}.")
    try:
        found = list(Backtest(store, spec).run(chosen, chosen))
    except RuleMissing:
        return nothing("The market rules of that day are not known.")
    if not found:
        return nothing("The market was closed that day.")
    day = found[0]
    seen = _morning(day)
    if day.state != TRADED:
        return nothing(f"<strong>The strategy left this day alone:</strong> {html.escape(day.reason)}."
                       f"{_small('' if day.filtered else seen)}",
                       f'<p><a href="/straddle?date={chosen}#result">See the prices of a straddle that day</a></p>')
    assert day.expiry and day.strike and day.index is not None
    marks = [Mark(t.at, LEGS[t.right], float(t.traded), t.side == SELL) for t in day.trades]
    try:
        p = pair(store, INDEX, chosen, spec.entry_time, spec.exit_time, expiry=day.expiry, strike=day.strike)
        drawn, minutes = f'{charts(p, marks)}<p class="small">All times are India\'s (IST).</p>', table(p)
    except CannotDraw as e:  # an expiry further away than the chart knows
        minutes = ""
        drawn = f'<p class="status closed"><strong>No chart of these options.</strong> {html.escape(str(e))}</p>'
    expires = "this day" if day.expiry == chosen else day_text(day.expiry)
    lots = f"{spec.lots} lot{'s' if spec.lots != 1 else ''} of {day.quantity // spec.lots}"
    return 200, (f'{top}{hero(f"Backtest, {day_text(chosen)}", signed(day.net))}'
                 "<p><strong>No order was placed.</strong> This is "
                 f"what the strategy would have done with {_whose(run)}.</p>"
                 f"<p>{number(day.strike)} straddle, {lots}, expires {expires}. NIFTY stood at "
                 f"{points(float(day.index))} at {spec.entry_time:%H:%M}.{_small(seen)}</p>"
                 f"{card(trades_table(day, spec), 'What it did')}{card(_money(day, spec))}"
                 f'<p><a href="/backtest.csv?date={chosen}{_of(run)}" download="backtest-{chosen}.csv">Trades as a file'
                 "</a></p>"
                 f"{card(drawn)}{card(_doubts(store, day, spec))}{minutes}{spec_view.listed(spec)}")
