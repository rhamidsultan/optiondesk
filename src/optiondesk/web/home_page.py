"""The start page: the market, what runs on paper and the last backtest, at a glance (#213)."""
from __future__ import annotations

import html
from datetime import date, datetime, timedelta

import psycopg

from optiondesk import calendar as trading_calendar
from optiondesk.backtest.results import figures
from optiondesk.backtest.runs import DONE, Runs, outdated
from optiondesk.paper.sessions import RUNNING, PaperDay, Sessions
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import INDIA, Bar, Instrument, Store
from optiondesk.rules import RuleMissing
from optiondesk.web import paper_page, runs_page
from optiondesk.web.parts import card
from optiondesk.web.rules_page import day_text
from optiondesk.web.straddle_page import Panel, points

INDICES = (("NIFTY", "NIFTY 50"), ("INDIAVIX", "India VIX"))
SPARK = (300, 64)
LOOK_BACK = 10  # stored days: one may have options but no index


def _market(store: Store | None, today: date | None, until: datetime | None = None) -> str:
    """The last index prices there are, today's or those of the last stored day, against the trading day before.
    `until`: what comes later on that day is not known yet (a stored day that is shown again)."""
    if not store:
        return ""

    def bars(name: str, day: date) -> list[Bar]:
        found = store.read(Instrument("index", name), day, day).bars
        return [b for b in found if b.known_at <= until] if until and until.astimezone(INDIA).date() == day else found

    stored = stored_days(store, "NIFTY")
    days = [today] if today and today not in stored else []
    days += [d for d in stored if not today or d <= today][-LOOK_BACK:]
    last = next((d for d in sorted(days, reverse=True) if bars("NIFTY", d)), None)
    if not last:
        return ""
    try:
        eve = trading_calendar.current().previous_trading_day("NSE", last)
    except RuleMissing:
        eve = None
    out = ""
    for name, title in INDICES:
        now, old = bars(name, last), bars(name, eve) if eve else []
        if not now:
            continue
        price, moved = now[-1].close, ""
        if old:
            pct = (price / old[-1].close - 1) * 100
            kind = "up" if pct > 0 else "down" if pct < 0 else ""
            sign = "+" if pct > 0 else "−" if pct < 0 else ""
            moved = f' <span class="{kind}"><small>{sign}{abs(pct):.2f}%</small></span>'
        out += f"<div><dt>{title}</dt><dd>{points(price)}{moved}</dd></div>"
    against = ". The change is since the trading day before." if "%" in out else "."
    return card(f'<dl class="market">{out}</dl><p class="small">{day_text(last)}, {_time(bars("NIFTY", last)[-1])}'
                f"{against}</p>")


def _time(bar: Bar) -> str:
    """How old the price is."""
    at = bar.known_at.astimezone(INDIA)
    try:
        over = at.time() >= trading_calendar.current().session("NSE", "CM", at.date()).close
    except RuleMissing:
        over = False
    return "at the close" if over else f"until {at:%H:%M} IST"


def _paper(store: Store | None, sessions: Sessions, clock: paper_page.Clock) -> tuple[str, date, str]:
    """(today's result and the running sessions, which day it is, what a screen reader is told)"""
    today, every = paper_page.today_of(sessions, clock), sessions.all()
    days: dict[int, PaperDay | None] = {s.id: sessions.day(s.id, today) for s in every}
    shown = [s for s in every if s.state == RUNNING or (d := days[s.id]) and d.legs]  # a stopped one may still hold
    link = '<a href="/paper">Paper trading ›</a>'
    word, line = paper_page.situation(sessions, clock)
    top = paper_page.total(every, days, today, least=1) + line
    if shown:
        cards = "".join(card(paper_page.session_card(store, s, days[s.id], today)) for s in shown)
        top += f'<div class="title"><h2>On paper</h2>{link}</div>{cards}'
    else:
        top += card("<p>Nothing runs on paper. Start a session, and see it trade the strategy on the prices of the day "
                    "without any order.</p>", "On paper", link)
    return top, today, paper_page.news(list(days.values()), word)


def _backtest(runs: Runs, prices: Store | None) -> str:
    link = '<a href="/runs">Backtests ›</a>'
    run = runs.last_done()
    if not run and any(r.state == DONE for r in runs.all()):
        return card('<p>Only comparisons so far. <a href="/runs">See them</a></p>', "Last backtest", link)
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
    old = "; the prices or the app changed since" if prices and outdated(run, prices) else ""
    wins = f", {f.win_rate:.0f}% won" if f.win_rate is not None else ""
    return card(f'<nav class="menu runs" aria-label="Last backtest"><a href="/runs?id={run.id}"><span>'
                f"{runs_page.span(run)}"
                f"<small>{runs_page.counted(f.traded, 'day', 'days')} traded{wins}{old}</small></span>"
                f"<strong>{runs_page.net(run)}</strong></a></nav>{line}", "Last backtest", link)


def body(prices: Store | None, live: Store | None, runs: Runs, sessions: Sessions, clock: paper_page.Clock) -> str:
    more = "".join(f'<a href="{path}">{text}</a>' for path, text in (
        ("/straddle", "Straddle chart"), ("/backtest", "Backtest of a day"), ("/data", "Price history"),
        ("/rules", "Market rules")))
    links = card(f'<nav class="menu" aria-label="Pages">{more}</nav>') + '<p id="message" role="alert"></p>'
    try:
        mark = paper_page.state(sessions, clock)["seen"]  # before anything is read, as on the paper page
        seen = sessions.feed()
        paper, today, news = _paper(live, sessions, clock)
        backtest = _backtest(runs, prices)
    except psycopg.errors.UndefinedTable:  # a new server: the programs that keep them make their tables at their start
        wait = card("<p>Paper trading and backtests are still starting. Load this page again in a minute.</p>")
        return f'<h1 class="unseen">optiondesk</h1>{_market(prices, None)}{wait}{links}'
    until = seen.until if seen else None
    return (f'<h1 class="unseen">optiondesk</h1>{paper_page.TOP}<div id="now" data-seen="{html.escape(mark)}" '
            f'data-news="{html.escape(news)}">{_market(live or prices, today, until)}{paper}</div>{backtest}{links}')
