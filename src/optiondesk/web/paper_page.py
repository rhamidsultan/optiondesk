"""Paper sessions on the phone: start one, see what it holds and made, close or stop it (PBI P-03, #90; P-21, #110).

What changes during the day is inside `#now`; static/app.js fetches it again whenever `state` says something else.
"""
from __future__ import annotations

import html
import json
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from typing import Any

from optiondesk import events, settings
from optiondesk.backtest.cycle import RIGHTS
from optiondesk.backtest.engine import BEFORE, LEFT, OPEN, TRADED, Backtest, ByHand
from optiondesk.backtest.runs import Runs
from optiondesk.paper import runner
from optiondesk.paper.feed import Feed, Live, Replay, lag
from optiondesk.paper.sessions import PaperDay, Refused, Seen, Session, Sessions
from optiondesk.prices.store import INDIA, Store
from optiondesk.rules import RuleMissing
from optiondesk.spec import STRATEGY, Spec, SpecError, check_for_trading, load
from optiondesk.web import parted, ready, spec_view
from optiondesk.web.backtest_page import LEGS, trades_table
from optiondesk.web.parts import card, hero, rail
from optiondesk.web.rules_page import day_text, number, rupees
from optiondesk.web.straddle_page import signed

Clock = Callable[[], datetime]
TOP = '<p id="lost" class="warn" role="alert" hidden></p><p id="news" class="unseen" role="status"></p>'
HEAD = f'<h1>Paper trading</h1>{TOP}'
ONE = '<nav><a href="/paper">‹ Paper trading</a></nav>'
TAG = '<span class="tag">PAPER</span>'
QUIET = timedelta(minutes=2)  # prices this far behind have stopped
GONE = timedelta(seconds=30)  # the runner looks twice a second
SOON = timedelta(days=30)  # before the calendar of events ends
USUAL_NAME = "Straddle"
MISSING_CLOSES = "The closing prices of the trading day before are not here or not checked: {}."


# --- the time and the prices

def the_feed(store: Store | None, seen: Seen | None, clock: Clock) -> Feed | None:
    """The runner's own feed, to know what time it is in the market when the owner taps a button."""
    if not store or not seen:
        return None
    if seen.name.startswith("replay "):
        return Replay(seen.name.removeprefix("replay "), seen.began_at, clock)
    return Live(store.root, clock)


def _situation(seen: Seen | None, clock: Clock, holds: bool) -> tuple[str, str]:
    """(one word, one line) about the prices; a warning when they should be there and are not. `holds`: something is
    sold right now."""
    if not seen or clock() - seen.seen_at > GONE:
        return "gone", ('<p class="warn"><strong>Paper trading is not running on the server.</strong> What you see is '
                        'old. '
                        "Nothing is worked out until it is back; then it makes up for the time in between.</p>")
    if seen.until is None:
        return "none", ('<p class="status"><strong>There are no prices of today.</strong> Sessions wait. While the '
                        'market '
                        "is open that means the live prices are not connected.</p>")
    what = f"Prices until {seen.until:%H:%M} IST, {day_text(seen.until.date(), year=False)}."
    if seen.name.startswith("replay "):
        return "replay", (f'<p class="status"><strong>A stored day is shown again.</strong> {what} Nothing of it '
                          f'happens '
                          "today.</p>")
    behind = lag(seen.now, seen.until)
    if behind and behind > QUIET and (holds or seen.now.time() < settings.straddle().exit_time):
        return "stopped", (f'<p class="warn"><strong>The prices have stopped.</strong> {what} No stop can be seen '
                           f'until '
                           "they are back.</p>")
    return "fine", f'<p class="small">{what}</p>'


def state(sessions: Sessions, clock: Clock) -> dict[str, str]:
    """Another value whenever a page has something new to show, also when the prices stop coming."""
    seen = sessions.feed()
    holds = any(d.legs for d in sessions.unfinished())
    minute = f"{seen.until:%Y-%m-%d %H:%M}" if seen and seen.until else ""
    return {"seen": f"{_situation(seen, clock, holds)[0]} {minute} {sessions.signature()}"}


def _calendar_ends(today: date) -> str:
    last = events.current().last
    if last - today > SOON:
        return ""
    return (f'<p class="warn"><strong>The list of event days ends on {day_text(last)}.</strong> After that a session '
            f'that '
            "skips event days sells nothing. Tell Claude.</p>")


def _lacking(store: Store | None, session: Session, today: date) -> str:
    """Before the entry: what its day filters will miss, while there is still time to bring it in."""
    if not store:
        return ""
    try:
        test = Backtest(store, session.spec)
        lacks = test.lacks(today) if test.trading_days(today, today) else []
    except RuleMissing:
        return ""
    return MISSING_CLOSES.format(" and ".join(lacks)) + " Without them it sells nothing today." if lacks else ""


# --- the list

def counts(kept: PaperDay) -> bool:
    """Whether a traded day belongs in a total: not when its prices were in doubt, or when a stored day was shown."""
    return not (kept.left_out or kept.compared.startswith(runner.LEFT_ALONE) or _again(kept))


def _again(kept: PaperDay) -> bool:
    return kept.feed.startswith("replay ")


def _today(kept: PaperDay | None, session: Session) -> tuple[str, str]:
    """(in words, the amount) of a session's day."""
    if session.fault:
        return "could not be worked out", ""
    if kept is None:
        return ("stopped" if session.stopped_at else f"sells at {session.spec.entry_time:%H:%M}"), ""
    day = kept.day
    if day.state == BEFORE:
        return f"sells at {session.spec.entry_time:%H:%M}", ""
    if day.state == LEFT:
        return f"sold nothing: {html.escape(day.reason)}", ""
    held = " and ".join(LEGS[leg.right] for leg in kept.legs)
    holds = f"has sold the {number(day.strike or 0)} {held}" if held else "holds nothing now"
    words = holds if day.state == OPEN else "done for the day"
    if held and session.stopped_at:
        words = f"stopping: closes the {number(day.strike or 0)} {held} at the next minute's price"
    return words + ("" if counts(kept) else "; does not count"), f"{signed(day.net)}<small>after charges</small>"


def session_card(store: Store | None, session: Session, kept: PaperDay | None, today: date) -> str:
    words, amount = _today(kept, session)
    waits = not session.stopped_at and (kept is None or kept.day.state == BEFORE)
    lacks = _lacking(store, session, today) if waits else ""
    legs = rails(kept) if kept and kept.day.state == OPEN and not session.fault else ""
    return (f'<nav class="menu runs" aria-label="{html.escape(session.name)}"><a href="/paper?id={session.id}"><span>'
            f'{TAG} {html.escape(session.name)}<span class="does">{words}</span>'
            f"<small>{lacks or spec_view.in_short(session.spec, 1)}</small></span><strong>{amount}</strong></a></nav>"
            f"{legs}")


def rails(kept: PaperDay) -> str:
    """Each option it has sold: what it made so far, and where its price is between nothing and its stop."""
    out = ""
    for leg in kept.legs:
        name, room = LEGS[leg.right], leg.stop - leg.last
        where = f"{abs(room):.2f} {'below' if room > 0 else 'above'} its stop at" if room else "at its stop,"
        made = signed(int((leg.sold - leg.last) * 100) * (kept.day.quantity or 0))
        out += (f'<div class="leg"><p><span><span class="chip {leg.right}">{name.upper()}</span> '
                f'{number(kept.day.strike or 0)}</span><span class="now">now ₹{leg.last:.2f}</span>{made}</p>'
                f"{rail(name.capitalize(), leg.sold, leg.last, leg.stop)}"
                f'<p class="ends"><span>sold at ₹{leg.sold:.2f}</span><span>{where} ₹{leg.stop:.2f}</span></p></div>')
    return out + '<p class="small">Each since it was sold, before charges.</p>' if out else ""


def _today_of(seen: Seen | None, clock: Clock) -> date:
    moment = seen.until or seen.now if seen else clock()
    return moment.astimezone(INDIA).date()


def today_of(sessions: Sessions, clock: Clock) -> date:
    return _today_of(sessions.feed(), clock)


def situation(sessions: Sessions, clock: Clock) -> tuple[str, str]:
    """(one word, the line) about today's prices, for the start page."""
    return _situation(sessions.feed(), clock, any(d.legs for d in sessions.unfinished()))


def total(every: list[Session], days: dict[int, PaperDay | None], today: date, least: int = 2) -> str:
    """The result of the day; the list shows it from the second session on, the start page always."""
    traded = [(s, d) for s in every if (d := days[s.id]) and d.day.state in (OPEN, TRADED)]
    counted = [d for s, d in traded if counts(d) and not s.fault]
    if len(traded) < least or least == 1 and not counted:  # the start page: no large 0 when nothing counts
        return ""
    out = f"; {len(traded) - len(counted)} left out, see there" if len(counted) < len(traded) else ""
    return (f'{hero(f"{TAG} {day_text(today)}", signed(sum(d.day.net for d in counted)))}'
            f"<p>{len(counted)} paper session{'s' if len(counted) != 1 else ''} together, after charges{out}.</p>")


def _list(store: Store | None, sessions: Sessions, clock: Clock, spec: Spec, from_run: str, mark: str,
          key: ready.Key) -> str:
    seen, every = sessions.feed(), sessions.all()
    today = _today_of(seen, clock)
    days = {s.id: sessions.day(s.id, today) for s in every}
    holds = any(d and d.legs for d in days.values())
    situation, line = _situation(seen, clock, holds)
    out = (f"{HEAD}<p>The strategy on the prices of the day, minute by minute. <strong>No order is placed.</strong></p>"
           f'<div id="now" data-seen="{html.escape(mark)}" data-news="{news(list(days.values()), situation)}">'
           f"{line}{_calendar_ends(today)}{total(every, days, today)}"
           f"{ready.body(store, every, seen, key, clock())}")
    if any(s.started_at.date() < today or (d := days[s.id]) and d.over for s in every):
        out += '<p><a href="/results">Results of all days, side by side ›</a></p>'
    for title, which in (("Running", "running"), ("Stopped", "stopped")):
        cards = "".join(card(session_card(store, s, days[s.id], today)) for s in every if s.state == which)
        if cards:
            out += f"<h2>{title}</h2>{cards}"
    note = (f'With the settings of <a href="/runs?id={from_run}">that backtest</a>.' if from_run else
            "The form holds optiondesk's usual settings, not those of your Algo Lab session.")
    loss = f"{spec.day_stop:g}" if spec.day_stop else ""
    return (f'{out}</div><section class="card"><h2 id="new">New paper session</h2>'
            f"<p>{note} It needs a day loss limit and at most "
            f"{settings.trading().most_lots} lots a leg.</p>"
            '<form id="start" class="pick two" novalidate><div class="wide-cell"><label for="name">Name</label>'
            f'<input id="name" type="text" maxlength="40" required value="{USUAL_NAME}"></div>'
            '<div class="wide-cell"><label for="day_stop">Close for the day at this loss <small>net rupees; looked at '
            'when '
            'a minute is over, so in a jump the loss can be larger</small></label><input id="day_stop" '
            'data-setting="day_stop" data-kind="number" type="number" inputmode="decimal" step="any" required '
            f'value="{loss}"></div>'
            f'<details class="wide-cell"><summary>All settings</summary>{spec_view.form(spec, without=("day_stop",))}'
            '</details><button type="submit">Start on paper</button></form><p id="message" role="alert"></p></section>')


# --- one session

TOLD = {"gone": "Paper trading is not running. ", "stopped": "The prices have stopped. "}


def news(days: Sequence[PaperDay | None], situation: str) -> str:
    """What a screen reader is told when it changes: a warning, and the last sale or purchase."""
    trades = [(t.at, f"{t.at:%H:%M} {'sold' if t.side == 'sell' else 'bought back'} the {LEGS[t.right]} at "
                     f"{t.price:.2f}")
              for d in days if d for t in d.day.trades]
    return TOLD.get(situation, "") + (f"Paper: {max(trades)[1]}" if trades else "")


def _legs(kept: PaperDay) -> str:
    if kept.day.state != OPEN:
        return ""
    if not kept.legs:
        return "<p><strong>Nothing is sold now.</strong> It may sell again.</p>"

    return card(rails(kept), "Sold now")


def _waiting(kept: PaperDay | None, orders: list[ByHand]) -> tuple[str, set[str]]:
    """The owner's orders that have not met a price yet: in words, and the options they are for."""
    if not kept or kept.over:
        return "", set()
    held = {leg.right for leg in kept.legs}
    lines, rights = "", set()
    for order in orders:
        mine = [r for r in RIGHTS if r in order.rights and r in held and r not in rights]
        if order.at >= kept.until and mine:
            rights |= set(mine)
            lines += (f'<p class="status">You asked at {order.at:%H:%M} to close the '
                      f"{' and the '.join(LEGS[r] for r in mine)}. It is done at the next minute's price.</p>")
    return lines, rights


def _buttons(session: Session, kept: PaperDay | None, waiting: set[str]) -> str:
    if session.stopped_at:
        return ""
    out, legs = "", [leg.right for leg in kept.legs if leg.right not in waiting] if kept else []
    if kept and kept.day.state == OPEN and legs:
        look = "quiet half" if len(legs) == 2 else "quiet"
        out += "".join(_button("close", right, f"Close the {LEGS[right]}", look) for right in legs)
        if len(legs) == 2:
            out += _button("close", "CE PE", "Close both")
        out += '<p class="small">Closed at the next minute\'s price, and not sold again that day.</p>'
    said = '<p class="said" role="alert"></p>'  # why something he asked for was refused, above the buttons
    return (f'<div class="acts">{said}{out}{_button("stop", "", "Stop this session", "danger")}'
            '<p class="small">It closes what is open '
            "and sells nothing any more. It cannot go on afterwards; its days stay.</p></div>")


def _button(what: str, rights: str, text: str, look: str = "quiet") -> str:
    return (f'<button type="button" class="{look}" data-act="{what}" data-rights="{rights}" data-text="{text}">{text}'
            "</button>")


PROVES = "That shows that no price changed since, not that real orders would have been filled so."
COMPARED = {
    runner.SAME: f"The backtest of this day, run afterwards on the checked prices, makes the same trades. {PROVES}",
    runner.NEAR: "The backtest of this day, run afterwards on the checked prices, makes the same trades at nearly the "
                 "same prices: some stored prices have changed a little since.",
    runner.BY_HAND: "Not compared with the backtest: you closed something yourself.",
    runner.STARTED_LATE: "Not compared with the backtest, and not in the total of its days: the session was started "
                         "during the day.",
}


def _checked(kept: PaperDay) -> str:
    out = [f"{html.escape(kept.remark[0].upper() + kept.remark[1:])}."] if kept.remark else []
    if kept.left_out:
        out.append(f"<strong>This day does not count:</strong> {html.escape(kept.left_out)}.")
    elif kept.day.unseen:
        minutes = "1 minute" if kept.day.unseen == 1 else f"{kept.day.unseen} minutes"
        out.append(f"For {minutes} an option it had sold had no price.")
    word, _, more = kept.compared.partition(" ")
    if word == runner.OTHER:
        out.append("<strong>The backtest of this day, run afterwards on the checked prices, makes other "
                   "trades:</strong> "
                   f"{signed(int(more))} after charges.")
    elif word == runner.LEFT_ALONE:
        out.append(f"<strong>The backtest leaves this day out:</strong> {html.escape(more)}. So it does not count here "
                   "either.")
    elif kept.compared and (kept.day.trades or kept.compared != runner.STARTED_LATE):
        out.append(COMPARED[runner.NEAR if word == runner.NEAR else kept.compared])
    elif kept.over and kept.day.state == TRADED:
        out.append("The backtest of this day follows once its prices were checked.")
    return "<ul>" + "".join(f"<li>{line}</li>" for line in out) + "</ul>" if out else ""


def _one_day(store: Store | None, session: Session, kept: PaperDay, orders: list[ByHand], today: date,
             lacks: str) -> str:
    day = kept.day
    waiting, rights = _waiting(kept, orders)
    buttons = _buttons(session, kept, rights) if day.date == today else ""
    if day.state == BEFORE:
        return f"<p>It sells at {session.spec.entry_time:%H:%M}. Nothing has happened yet.</p>{lacks}{buttons}"
    if day.state == LEFT:
        if not kept.over:
            again = " It tries again for a few minutes."
        else:
            again = "" if session.stopped_at else " It tries again on the next trading day."
        return (f'<p class="status closed"><strong>It sold nothing:</strong> {html.escape(day.reason)}.{again}</p>'
                f"{_checked(kept)}{parted.body(store, session, kept)}{buttons}")
    before = f"{signed(day.net + day.charges)} before {rupees(day.charges)} of charges at Zerodha"
    still = " What is still sold counts at its last price." if kept.legs else ""
    expires = "this day" if day.expiry == day.date else day_text(day.expiry) if day.expiry else ""
    lots = f"{session.spec.lots} lot{'s' if session.spec.lots != 1 else ''} of {day.quantity // session.spec.lots}"
    return (f"<p>{_no_order(kept, today)} {before}.{still}</p>{_legs(kept)}{waiting}{buttons}"
            + card(f"<p>{number(day.strike or 0)} straddle, {lots}, expires {expires}.</p>"
                   f"{trades_table(day, session.spec)}{_checked(kept)}", "What it did")
            + parted.body(store, session, kept))


def _title(kept: PaperDay, today: date) -> str:
    amount = signed(kept.day.net) if kept.day.state in (OPEN, TRADED) else ""
    again = " <small>a stored day, shown again: it does not count</small>" if _again(kept) else ""
    return (f'{hero(f"{TAG} {day_text(kept.day.date)}", amount, again)}'
            + ("" if kept.day.state in (OPEN, TRADED) else f"<p>{_no_order(kept, today)}</p>"))


def _no_order(kept: PaperDay, today: date) -> str:
    return f"<strong>No order {'is' if kept.day.date == today else 'was'} placed.</strong>"


def _earlier(session: Session, days: list[PaperDay]) -> str:
    if not days:
        return ""
    traded = [d for d in days if d.day.state == TRADED]
    counted = [d for d in traded if counts(d) and not runner.started_late(session, d.day.date)]
    left_out = len(traded) - len(counted)
    finished = "1 finished day" if len(counted) == 1 else f"{len(counted)} finished days"
    total = f"<p><strong>{signed(sum(d.day.net for d in counted))}</strong> after charges on {finished}"
    total += f"; {left_out} left out, see there.</p>" if left_out else ".</p>"
    rows = ""
    for d in reversed(days):
        what = f'<td colspan="2"><small>{html.escape(d.day.reason) or "waits"}</small></td>'
        if d.day.state in (OPEN, TRADED):
            word = "running" if not d.over else _short_word(session, d)
            what = f"<td><small>{word}</small></td><td>{signed(d.day.net)}</td>"
        rows += (f'<tr><td><a href="/paper?id={session.id}&amp;date={d.day.date}#result">'
                 f"{day_text(d.day.date, year=False)}</a></td>{what}</tr>")
    return card(f'{total}<div class="wide"><table class="trades">{rows}</table></div>', "Its days")


def _short_word(session: Session, kept: PaperDay) -> str:
    if _again(kept):
        return "shown again"
    if not counts(kept):
        return "does not count"
    if runner.started_late(session, kept.day.date):
        return "started during the day, does not count"
    said = {runner.SAME: "as the backtest", runner.NEAR: "as the backtest", runner.OTHER: "backtest differs",
            }.get(kept.compared.partition(" ")[0], "")
    return ", ".join(filter(None, [said, "worked out afterwards" if kept.remark.startswith("worked out") else ""]))


def _one(store: Store | None, sessions: Sessions, session: Session, clock: Clock, asked: date | None, mark: str) -> str:
    seen, days = sessions.feed(), sessions.days(session.id)
    today = _today_of(seen, clock)
    kept = next((d for d in days if d.day.date == (asked or today)), None)
    situation, line = _situation(seen, clock, bool(kept and kept.legs))
    out = (f'{ONE}<h1>{TAG} {html.escape(session.name)}</h1>{TOP}<div id="now" data-seen="{html.escape(mark)}" '
           f'data-id="{session.id}" data-news="{news([kept], situation)}">{line}')
    if session.fault:
        out += ('<p class="warn"><strong>This session cannot be worked out now.</strong> It is tried again every '
                f"minute. If this stays, tell Claude what it says here:<small>{html.escape(session.fault)}</small></p>")
    if session.stopped_at:
        out += f'<p class="status">You stopped it on {_moment(session.stopped_at)}.</p>'
    lacks = "" if session.stopped_at else _lacking(store, session, today)
    lacks = f'<p class="warn">{lacks}</p>' if lacks else ""
    if kept:
        orders = sessions.orders(session.id, kept.day.date)
        out += _title(kept, today) + _one_day(store, session, kept, orders, today, lacks)
    elif asked:
        out += f'<p class="status closed">It has nothing for {day_text(asked)}.</p>'
    else:
        out += "<p><strong>No order is placed.</strong></p>"
        if not session.stopped_at:
            out += f"<p>It sells at {session.spec.entry_time:%H:%M}, on every trading day.</p>{lacks}"
        out += _buttons(session, None, set())
    return (f'{out}{_earlier(session, days)}</div><p id="message" role="alert"></p>{_sure()}'
            f'{spec_view.listed(session.spec)}<p class="small under">Started {_moment(session.started_at)}, with '
            f'version '
            f"{html.escape(session.version)}.</p>")


def _sure() -> str:
    lines = ("What happens in a minute is shown when the minute is over.",
             "Orders fill at traded prices, a fixed amount worse, as in the backtest. Real bids and asks are not used "
             "yet; "
             "they cost more.",
             "The day's loss limit is looked at when a minute is over. In a jump the loss can be larger.")
    return card("<ul>" + "".join(f"<li>{line}</li>" for line in lines) + "</ul>", "How sure is this")


def _moment(at: datetime) -> str:
    return f"{day_text(at.date())}, {at:%H:%M} IST"


def body(store: Store | None, runs: Runs, sessions: Sessions, clock: Clock, query: dict[str, str],
         key: ready.Key = None) -> tuple[int, str]:
    """(status code, the page's content) for `/paper`, `/paper?id=<n>[&date=<day>]` and `/paper?run=<n>`."""
    mark = state(sessions, clock)["seen"]  # before anything is read: what comes later makes another one
    if "id" not in query:
        run = runs.get(int(query["run"])) if is_number(query.get("run", "")) else None
        return 200, _list(store, sessions, clock, run.spec if run else Spec(), str(run.id) if run else "", mark,
                          key)
    session = sessions.get(int(query["id"])) if is_number(query["id"]) else None
    if not session:
        return 404, f'{ONE}<p class="status closed"><strong>There is no such session.</strong></p>'
    try:
        asked = date.fromisoformat(query["date"]) if "date" in query else None
    except ValueError:
        return 400, f'{ONE}<p class="status closed"><strong>That is not a day.</strong></p>'
    return 200, _one(store, sessions, session, clock, asked, mark)


# --- what the page asks of the server

def is_number(text: str) -> bool:
    return text.isascii() and text.isdigit() and len(text) < 16


def _now(store: Store | None, sessions: Sessions, clock: Clock) -> datetime:
    feed = the_feed(store, sessions.feed(), clock)
    if not feed:
        raise Refused("Paper trading is not running on the server. Try again in a minute.")
    return feed.now()


def start(store: Store | None, sessions: Sessions, clock: Clock, data: dict[str, Any], version: str, commit: str
          ) -> int:
    """Raises Refused with what to say."""
    name = data["name"].strip()
    if not 1 <= len(name) <= 40 or not name.isprintable():
        raise Refused("Give it a name of up to 40 letters.")
    chosen = data.get("settings", {})
    if not isinstance(chosen, dict) or set(chosen) & {*spec_view.FIXED, "strategy"}:
        raise Refused("These are not settings.")
    try:
        spec = load(json.dumps({"strategy": STRATEGY} | chosen))
        check_for_trading(spec, settings.trading().most_lots)
    except SpecError as e:
        raise Refused(spec_view.in_words(str(e))) from e
    return sessions.start(name, spec, at=_now(store, sessions, clock), version=version, commit=commit)


def act(store: Store | None, sessions: Sessions, clock: Clock, what: str, data: dict[str, Any]) -> None:
    session = sessions.get(int(data["id"])) if is_number(data["id"]) else None
    if not session:
        raise Refused("There is no such session.")
    if session.stopped_at:
        raise Refused("This session is stopped already.")
    at = _now(store, sessions, clock)
    if what == "stop":
        sessions.stop(session.id, at=at)
    else:
        rights = data.get("rights")
        sessions.close(session.id, rights.split() if isinstance(rights, str) else [], at=at)
