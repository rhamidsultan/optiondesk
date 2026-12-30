"""The start page: the market, what runs on paper and the last backtest, at a glance (#213)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

import psycopg

from optiondesk import calendar as trading_calendar
from optiondesk.backtest.engine import OPEN, TRADED
from optiondesk.backtest.results import figures
from optiondesk.backtest.runs import DONE, Runs
from optiondesk.paper.sessions import RUNNING, PaperDay, Sessions
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import Instrument, Store
from optiondesk.rules import RuleMissing
from optiondesk.web import paper_page, runs_page
from optiondesk.web.parts import card, hero
from optiondesk.web.rules_page import day_text, number
from optiondesk.web.straddle_page import Panel, points, signed

INDICES = (("NIFTY", "NIFTY 50"), ("INDIAVIX", "India VIX"))
SPARK = (300, 64)


def _market(store: Store | None, day: date | None) -> str:
    """The last prices of `day`, or of the last day that has some, against the last price of the day before."""
    stored = stored_days(store, "NIFTY") if store else []
    if not store or not stored:
        return ""
    last = day if day and day > stored[-1] else stored[-1]
    try:
        eve = trading_calendar.current().previous_trading_day("NSE", last)
    except RuleMissing:
        eve = None
    out, at = "", None
    for name, title in INDICES:
        bars = store.read(Instrument("index", name), last, last).bars
        if not bars:
            continue
        price, moved = bars[-1].close, ""
        at = at or bars[-1].start
        old = store.read(Instrument("index", name), eve, eve).bars if eve else []
        if old:
            pct = (price / old[-1].close - 1) * 100
            kind = "up" if pct > 0 else "down" if pct < 0 else ""
            sign = "+" if pct > 0 else "−" if pct < 0 else ""
            moved = f' <span class="{kind}"><small>{sign}{abs(pct):.2f}%</small></span>'
        out += f"<div><dt>{title}</dt><dd>{points(price)}{moved}</dd></div>"
    if not at:
        return ""
    return card(f'<dl class="market">{out}</dl><p class="small">{day_text(last)}, against the trading day before</p>')


def _paper(store: Store | None, sessions: Sessions, clock: paper_page.Clock) -> tuple[str, date]:
    today, every = paper_page.today_of(sessions, clock), sessions.all()
    days: dict[int, PaperDay | None] = {s.id: sessions.day(s.id, today) for s in every}
    running = [s for s in every if s.state == RUNNING]
    traded = [d for d in days.values() if d and d.day.state in (OPEN, TRADED) and paper_page.counts(d)]
    link = '<a href="/paper">Paper trading ›</a>'
    if not running:
        return card("<p>Nothing runs on paper. Start a session, and see it trade the strategy on the prices of the day "
                    "without any order.</p>", "On paper", link), today
    top = hero(f"Paper result, {day_text(today, year=False)}", signed(sum(d.day.net for d in traded))) if traded else ""
    note = paper_page.situation(sessions, clock)
    cards = "".join(card(paper_page.session_card(store, s, days[s.id], today)) for s in running)
    return f'{top}{note}<div class="title"><h2>On paper</h2>{link}</div>{cards}', today


def _backtest(runs: Runs) -> str:
    link = '<a href="/runs">Backtests ›</a>'
    run = next((r for r in runs.all() if r.state == DONE), None)
    if not run:
        return card("<p>None yet. Ask for one, and see what the straddle would have made.</p>", "Last backtest", link)
    f = figures(runs.days(run.id))
    line = ""
    if len(f.running) > 1:
        at = [datetime.combine(d, datetime.min.time()) for d, _ in f.running]
        values = [v / 100 for _, v in f.running]
        width, height = SPARK
        low, high = min(0.0, *values), max(0.0, *values)
        panel = Panel(at[0] - timedelta(hours=1), at[-1], low, max(high, low + 1), height - 3, 3, width)
        way = "L".join(f"{panel.x(a)},{panel.y(v)}" for a, v in zip(at, values, strict=True))
        line = (f'<svg class="spark" viewBox="0 0 {width} {height}" preserveAspectRatio="none" role="img" '
                f'aria-label="Its running total"><path class="area" d="M0,{panel.y(0)}L{way}L{width},{panel.y(0)}Z"/>'
                f'<path class="line both" d="M{way}"/></svg>')
    wins = f", {f.win_rate:.0f}% won" if f.win_rate is not None else ""
    return card(f'<nav class="menu runs" aria-label="Last backtest"><a href="/runs?id={run.id}"><span>'
                f"{runs_page.span(run)}<small>{number(f.traded)} days traded{wins}</small></span>"
                f"<strong>{signed(run.net)}</strong></a></nav>{line}", "Last backtest", link)


def body(prices: Store | None, live: Store | None, runs: Runs, sessions: Sessions, clock: paper_page.Clock) -> str:
    try:
        paper, today = _paper(live, sessions, clock)
        backtest = _backtest(runs)
    except psycopg.errors.UndefinedTable:  # a new server: the programs that keep them make their tables at their start
        paper, today, backtest = card("<p>Paper trading and backtests are still starting. Load this page again in a "
                                      "minute.</p>"), clock().date(), ""
    more = "".join(f'<a href="{path}">{text}</a>' for path, text in (
        ("/straddle", "Straddle chart"), ("/backtest", "Backtest of a day"), ("/data", "Price history"),
        ("/rules", "Market rules")))
    return (f'<h1 class="unseen">optiondesk</h1>{_market(live or prices, today)}{paper}{backtest}'
            f'{card(f"<nav class=\"menu\" aria-label=\"Pages\">{more}</nav>")}<p id="message" role="alert"></p>')
