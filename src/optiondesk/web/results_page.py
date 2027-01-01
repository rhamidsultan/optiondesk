"""Paper sessions side by side over the days they share, each beside its own backtest (PBI #217, part of #97)."""
from __future__ import annotations

import html
import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import mean, stdev

from optiondesk.backtest.engine import LEFT, TRADED
from optiondesk.backtest.results import drawdown
from optiondesk.paper import runner
from optiondesk.paper.sessions import RUNNING, PaperDay, Session, Sessions
from optiondesk.prices.store import INDIA
from optiondesk.web import spec_view
from optiondesk.web.paper_page import is_number
from optiondesk.web.parts import blocks, card, whole
from optiondesk.web.rules_page import day_text
from optiondesk.web.runs_page import counted

HEAD = '<nav><a href="/paper">‹ Paper trading</a></nav><h1>Paper results</h1>'
FEW = 20  # days, about a month of trading: below it nothing is said about which one is better
SWINGS = 2  # a difference smaller than this many standard errors can be luck
MOST_LINKS = 5
NOTHING = "it has no finished day"
WEEKS = 6  # shown at once; the others fold


@dataclass(frozen=True)
class Line:
    """One session over the shared days, in paise."""
    session: Session
    name: str
    days: list[PaperDay]

    @property
    def net(self) -> int:
        return sum(d.day.net for d in self.days)

    @property
    def fall(self) -> int:
        total, running = 0, []
        for d in self.days:
            total += d.day.net
            running.append((d.day.date, total))
        return drawdown(running).amount

    @property
    def traded(self) -> int:
        return sum(d.day.state == TRADED for d in self.days)


def why_not(session: Session, kept: PaperDay) -> str:
    """Why a day that is over says nothing about the rules, or nothing."""
    if kept.feed.startswith("replay "):
        return "a stored day was shown again"
    if kept.left_out:
        return kept.left_out
    word, _, more = kept.compared.partition(" ")
    if word == runner.LEFT_ALONE:
        return f"the backtest leaves it out: {more}"
    if session.started_at.date() == kept.day.date and session.started_at.time() > session.spec.entry_time:
        return "it was started during the day"
    return kept.day.reason if kept.day.state == LEFT and not kept.day.filtered else ""


def _names(sessions: list[Session]) -> dict[int, str]:
    """Two of the same name are told apart by the day they were started, and then by their number."""
    out = {}
    for s in sessions:
        same = [x for x in sessions if x.name == s.name]
        since = f"{day_text(s.started_at.date(), year=False)[4:]}"
        more = ""
        if len(same) > 1:
            more = f" ({since})" if sum(x.started_at.date() == s.started_at.date() for x in same) == 1 else (
                f" ({since}, no. {s.id})")
        out[s.id] = html.escape(s.name) + more
    return out


def _days(line: Line, what: str, days: list[date]) -> str:
    """Links to what happened, the newest first; the older ones fold."""
    if not days:
        return ""
    links = [f'<a href="/paper?id={line.session.id}&amp;date={d}#result">{day_text(d, year=False)}</a>'
             for d in reversed(days)]
    newest, older = (f'<div class="days">{" ".join(some)}</div>' for some in (links[:MOST_LINKS], links[MOST_LINKS:]))
    fold = f"<details><summary>{len(links) - MOST_LINKS} more</summary>{older}</details>"
    return f"<p>{what}:</p>{newest}{fold if links[MOST_LINKS:] else ''}"


def _known(line: Line) -> list[tuple[PaperDay, int]]:
    """The days of which it is known what the backtest made."""
    return [(d, net) for d in line.days if (net := runner.backtest_net(d)) is not None]


def _gap(paise: int) -> str:
    """With its sign but no colour: whichever way, paper and backtest did not do the same."""
    return f"{'+' if paise > 0 else '−' if paise < 0 else ''}\u2060{whole(paise, False)}"


def _beside(line: Line) -> str:
    """The session beside its backtest, in words."""
    known = _known(line)
    hand = [d.day.date for d in line.days if d.compared == runner.BY_HAND]
    told = {d.day.date for d, _ in known}
    waits = [d.day.date for d in line.days if d.day.date not in told and d.day.date not in hand]
    out = (_days(line, "Other trades than the backtest",
                 [d.day.date for d, _ in known if d.compared.startswith(runner.OTHER)])
           + _days(line, "Not compared yet", waits)
           + _days(line, "Not compared, you closed something by hand", hand))
    if not known:
        return out
    which = f"the {counted(len(known), 'day', 'days')} compared" if len(known) < len(line.days) else "these days"
    return (f"<p>On {which}: paper {whole(sum(d.day.net for d, _ in known))}, "
            f"backtest {whole(sum(net for _, net in known))}.</p>{out}") if known else out


def _calmest(lines: list[Line]) -> set[int]:
    """The sessions with the smallest fall, once that says something: after enough days, among those that traded, and
    with the same number of lots."""
    falls = {x.session.id: x.fall for x in lines if x.traded}
    if len(lines[0].days) < FEW or len({x.session.spec.lots for x in lines}) > 1 or len(set(falls.values())) < 2:
        return set()
    return {n for n, fall in falls.items() if fall == min(falls.values())}


def _table(lines: list[Line]) -> str:
    calmest = _calmest(lines)
    rows = []
    for x in lines:
        best, known = x.session.id in calmest, _known(x)
        figures = [("Deepest fall", whole(x.fall, False)), ("Result", whole(x.net)),
                   ("Worst day", whole(min(d.day.net for d in x.days))),
                   ("Days traded", f"{x.traded} of {len(x.days)}"),
                   ("Against backtest", _gap(sum(d.day.net - net for d, net in known)) if known else "–"),
                   ("Other trades", f"{sum(d.compared.startswith(runner.OTHER) for d in x.days)} of {len(known)}"
                    if known else "–")]
        mark = '<span class="chip on">smallest fall</span>' if best else ""
        stopped = "" if x.session.state == RUNNING else '<span class="chip">stopped</span>'
        rows.append((best, f'<a href="/paper?id={x.session.id}">{x.name}</a>{mark}{stopped}', figures,
                     f"{_beside(x)}<p>{spec_view.in_short(x.session.spec, 1)}</p>"))
    return blocks(rows, "named")


def _weeks(lines: list[Line], days: list[date]) -> str:
    starts = sorted({d - timedelta(days=d.weekday()) for d in days}, reverse=True)
    out = []
    for monday in starts:
        rows = ""
        for x in lines:
            mine = [d.day.net for d in x.days if d.day.date - timedelta(days=d.day.date.weekday()) == monday]
            rows += f"<div><dt>{x.name}</dt><dd>{whole(sum(mine))}</dd></div>"
        size = sum(d - timedelta(days=d.weekday()) == monday for d in days)
        out.append(f"<h3>Week of {day_text(monday, year=False)[4:]} <small>{counted(size, 'day', 'days')}</small>"
                   "</h3>"
                   f'<dl class="week">{rows}</dl>')
    text = "".join(out[:WEEKS])
    if out[WEEKS:]:
        text += f"<details><summary>Earlier weeks</summary>{''.join(out[WEEKS:])}</details>"
    return card(text, "Week by week")


def _sure(lines: list[Line], days: int) -> str:
    notes = []
    if days < FEW:
        notes.append(f"<strong>{counted(days, 'day', 'days')}: too few to choose by.</strong> One bad day can turn it "
                     f"round. Look again after {FEW} days, about a month.")
    elif len(lines) > 1:
        notes.append(_luck(max(lines, key=lambda x: x.net), min(lines, key=lambda x: x.net)) if len(lines) == 2 else
                     "The best of several is partly luck. Look at two at a time to see how far apart they are.")
        notes.append("Which one has the smallest fall can change with a single bad day.")
    if len({x.session.spec.lots for x in lines}) > 1:
        notes.append("They trade different numbers of lots: the falls and results cannot be compared directly.")
    notes += ["A small fall can also mean that the bad day has not come yet: compare it with the deepest fall of a "
              "long backtest of the same settings.",
              "Paper fills are at traded prices, a fixed amount worse. Real orders can be filled worse or not at all."]
    return card("<ul>" + "".join(f"<li>{n}</li>" for n in notes) + "</ul>", "How sure is this")


def _luck(best: Line, worst: Line) -> str:
    """Day by day, because both met the same market."""
    apart = [a.day.net - b.day.net for a, b in zip(best.days, worst.days, strict=True)]
    a_day, swing = mean(apart), stdev(apart)
    if not sum(apart):
        return "They made the same in total."
    said = (f"{best.name} made {whole(round(a_day), False)} a day more than {worst.name}, and that difference swings "
            f"by about {whole(round(swing), False)} from day to day")
    if a_day * math.sqrt(len(apart)) < SWINGS * swing:
        return f"{said}: <strong>it can still be luck.</strong>"
    return f"{said}. That is more than luck usually makes, but it is no promise for other months."


def _left_out(chosen: list[Session], names: dict[int, str], kept: dict[int, dict[date, PaperDay]],
              days: list[date]) -> str:
    """Days that count for none of them, and why."""
    rows = []
    for day in reversed(days):
        whys = [(s, why) for s in chosen
                if (why := why_not(s, kept[s.id][day]) if day in kept[s.id] else NOTHING)]
        if whys:
            made = ", ".join(f"{names[s.id]} {whole(kept[s.id][day].day.net)}" for s in chosen
                             if day in kept[s.id] and kept[s.id][day].day.trades)
            said = "; ".join(f"{names[s.id]}: {html.escape(why)}" for s, why in whys)
            if len(whys) == len(chosen) and len({why for _, why in whys}) == 1:
                said = html.escape(whys[0][1])
            rows.append(f"<li><strong>{day_text(day)}</strong>: {said}.{f' It had made: {made}.' if made else ''}</li>")
    head = '<span id="left">Days left out</span>'
    if not rows:
        return ""
    fold = (f"<details><summary>{len(rows) - MOST_LINKS} more</summary><ul>{''.join(rows[MOST_LINKS:])}</ul></details>"
            if len(rows) > MOST_LINKS else "")
    return card(f"<p>They count for none of the sessions here.</p><ul>{''.join(rows[:MOST_LINKS])}</ul>{fold}", head)


def _choice(every: list[Session], chosen: list[Session], names: dict[int, str]) -> str:
    """Each name adds its session or takes it away; the last one stays."""
    if len(every) < 2:
        return ""
    here, out = {s.id for s in chosen}, ""
    for s in every:
        wanted = here ^ {s.id} or here
        query = "&amp;".join(f"s={n}" for n in sorted(wanted))
        on = s.id in here
        out += (f'<a href="/results?{query}"{" aria-current=\"true\"" if on else ""}>{"✓ " if on else ""}{names[s.id]}'
                f'<span class="unseen">{", shown" if on else ", not shown"}</span></a>')
    return f'<nav class="choose" aria-label="Sessions to show">{out}</nav>'


def _lacking(chosen: list[Session], kept: dict[int, dict[date, PaperDay]], known: set[date], today: date
             ) -> list[date]:
    """Past days on which each of them ran from its entry time on, and not every one has a finished day. `known`: every
    day of which at least one has something, finished or not."""
    def ran(s: Session, day: date) -> bool:
        return (s.started_at <= datetime.combine(day, s.spec.entry_time, INDIA)
                and (s.stopped_at is None or day <= s.stopped_at.date()))

    return [d for d in known if d < today and all(ran(s, d) for s in chosen)
            and any(d not in kept[s.id] for s in chosen)]


def _cut(chosen: list[Session], names: dict[int, str], kept: dict[int, dict[date, PaperDay]]) -> str:
    """One that started later or stopped earlier shortens the time of all."""
    if len(chosen) < 2:
        return ""
    begun = {s.id: s.started_at.date() + timedelta(days=s.started_at.time() > s.spec.entry_time) for s in chosen}
    first = max(begun.values())  # the first day it could have from the entry time on
    last = min((s.stopped_at.date() for s in chosen if s.stopped_at), default=None)
    late = " and ".join(names[s.id] for s in chosen if begun[s.id] == first)
    early = " and ".join(names[s.id] for s in chosen if s.stopped_at and s.stopped_at.date() == last)
    days, said = {d for s in chosen for d in kept[s.id]}, []
    if last and last < first:  # no day in common; on the very day of the start "Days left out" tells more
        apart = min(s.stopped_at for s in chosen if s.stopped_at) < max(s.started_at for s in chosen)
        return f"<p>{early} stopped before {late} started.</p>" if apart else ""
    if any(d < first for d in days):
        started = max(s.started_at for s in chosen if begun[s.id] == first)
        after = " after the entry time" if started.date() < first else ""
        said.append(f"Earlier days are not counted: {late} started on {day_text(started.date())}{after}.")
    if last and any(d > last for d in days):
        said.append(f"Later days are not counted: {early} stopped on {day_text(last)}.")
    return f"<p>{' '.join(said)} Tap a name above to take it away.</p>" if said else ""


def body(sessions: Sessions, asked: list[str], today: date) -> tuple[int, str]:
    """(status code, the page's content) for `/results` and `/results?s=<n>&s=<m>`."""
    found = {s: sessions.days(s.id) for s in sessions.all()}
    kept = {s: {d.day.date: d for d in days if d.over} for s, days in found.items()}
    every = sorted((s for s, days in kept.items() if days), key=lambda s: s.id)
    if not every:
        return 200, (f"{HEAD}<p>There is no finished day yet. Start a session on "
                     '<a href="/paper#new">Paper trading</a>; its first day shows here in the evening.</p>')
    names = _names(every)
    wanted = {int(n) for n in asked if is_number(n)}
    if asked and not wanted & {s.id for s in every}:
        return 404, (f'{HEAD}<p class="status closed"><strong>There is no such session with a finished day.</strong> '
                     '<a href="/results">Show those that run</a></p>')
    chosen = [s for s in every if s.id in wanted] or [s for s in every if s.state == RUNNING] or every
    by_id = {s.id: kept[s] for s in chosen}
    shared = sorted(set.intersection(*(set(by_id[s.id]) for s in chosen)))
    good = [d for d in shared if not any(why_not(s, by_id[s.id][d]) for s in chosen)]
    out = f"{HEAD}{_choice(every, chosen, names)}"
    known = {d.day.date for s in chosen for d in found[s]}
    bad = sorted({d for d in shared if d not in good} | set(_lacking(chosen, by_id, known, today)))
    left, cut = _left_out(chosen, names, by_id, bad), _cut(chosen, names, by_id)
    if not good:
        what = ("There is no day on which all of these ran and that counts. Tap a name above to take it away."
                if len(chosen) > 1 else "It has no finished day that counts.")
        return 200, f'{out}<p class="status">{what}</p>{cut}{left}'
    lines = [Line(s, names[s.id], [by_id[s.id][d] for d in good]) for s in chosen]
    span = day_text(good[0]) if len(good) == 1 else f"{day_text(good[0])} to {day_text(good[-1])}"
    which = "that all of them had" if len(chosen) > 1 else "that counts" if len(good) == 1 else "that count"
    gone = f' <a href="#left">{counted(len(bad), "day", "days")} left out</a>' if bad else ""
    top = (f"<p><strong>No order was placed.</strong> {counted(len(good), 'finished day', 'finished days')} {which}, "
           f"{span}, in whole rupees after charges."
           f"{' <strong>Too few days to choose by.</strong>' if len(good) < FEW else ''}"
           f"{gone}</p>{cut}")
    return 200, out + top + card(_table(lines), "Side by side" if len(lines) > 1 else "So far") + _sure(
        lines, len(good)) + _weeks(lines, good) + left
