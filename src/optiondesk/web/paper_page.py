"""Paper sessions on the phone: start one, see what it holds and made, close or stop it (PBI P-03, #90; P-21, #110)."""
from __future__ import annotations

import html
import json
from datetime import date, datetime, timedelta
from typing import Any

from optiondesk import settings
from optiondesk.backtest.engine import BEFORE, LEFT, OPEN, TRADED
from optiondesk.backtest.runs import Runs
from optiondesk.paper import runner
from optiondesk.paper.feed import Feed, Live, Replay, lag
from optiondesk.paper.sessions import OpenLeg, PaperDay, Refused, Seen, Session, Sessions
from optiondesk.prices.store import INDIA, Store
from optiondesk.spec import STRATEGY, Spec, SpecError, check_for_trading, load
from optiondesk.web import spec_view
from optiondesk.web.backtest_page import LEGS, trades_table
from optiondesk.web.rules_page import day_text, number, rupees
from optiondesk.web.straddle_page import signed

HEAD = '<nav><a href="/">‹ Start</a></nav><h1>Paper trading</h1>'
ONE = '<nav><a href="/paper">‹ Paper trading</a></nav>'
TAG = '<span class="tag">PAPER</span>'
QUIET = timedelta(minutes=2)  # prices this far behind have stopped
GONE = timedelta(seconds=30)  # the runner looks twice a second
USUAL_NAME = "Straddle"


# --- the time and the prices

def the_feed(store: Store | None, seen: Seen | None, clock: Any) -> Feed | None:
    """The runner's own feed, to know what time it is in the market when the owner taps a button."""
    if not store or not seen:
        return None
    if seen.name.startswith("replay "):
        return Replay(seen.name.removeprefix("replay "), seen.began_at, clock)
    return Live(store.root, clock)


def _prices(seen: Seen | None, clock: Any) -> str:
    """One line about the prices; as a warning when they should be there and are not."""
    if not seen or clock() - seen.seen_at > GONE:
        return ('<p class="warn"><strong>Paper trading is not running on the server.</strong> Nothing is worked out '
                "until it is back; then it makes up for the time in between.</p>")
    if seen.until is None:
        return ('<p class="status"><strong>There are no prices of today.</strong> Sessions wait. While the market is '
                "open that means the live prices are not connected.</p>")
    what = f"Prices until {seen.until:%H:%M} IST, {day_text(seen.until.date(), year=False)}."
    if seen.name.startswith("replay "):
        return (f'<p class="status"><strong>A stored day is shown again.</strong> {what} Nothing of it happens '
                "today.</p>")
    behind = lag(seen.now, seen.until)
    if behind and behind > QUIET and seen.now.time() < settings.straddle().exit_time:
        return (f'<p class="warn"><strong>The prices have stopped.</strong> {what} No stop can be seen until they are '
                "back.</p>")
    return f'<p class="small">{what}</p>'


# --- the list

def _today(kept: PaperDay | None, session: Session, today: date) -> tuple[str, str]:
    """(in words, the amount) of a session's day."""
    if session.fault:
        return "could not be worked out", ""
    if kept is None or kept.day.date != today:
        return ("stopped" if session.stopped_at else f"sells at {session.spec.entry_time:%H:%M}"), ""
    day = kept.day
    if day.state == BEFORE:
        return f"sells at {session.spec.entry_time:%H:%M}", ""
    if day.state == LEFT:
        return f"sold nothing: {html.escape(day.reason)}", ""
    held = " and ".join(LEGS[leg.right] for leg in kept.legs)
    holds = f"has sold the {number(day.strike or 0)} {held}" if held else "holds nothing now"
    return (holds if day.state == OPEN else "done for the day"), signed(day.net)


def _card(session: Session, days: list[PaperDay], today: date) -> str:
    kept = next((d for d in days if d.day.date == today), None)
    words, amount = _today(kept, session, today)
    changes = len(spec_view.changed(session.spec))
    what = "usual settings" if not changes else f"{changes} setting{'s' if changes != 1 else ''} changed"
    return (f'<a href="/paper?id={session.id}"><span>{TAG} {html.escape(session.name)}<small>{words}</small>'
            f"<small>{what}</small></span><strong>{amount}</strong></a>")


def _today_of(seen: Seen | None, clock: Any) -> date:
    moment = seen.until or seen.now if seen else clock()
    return moment.astimezone(INDIA).date()


def _list(sessions: Sessions, seen: Seen | None, clock: Any, spec: Spec, from_run: str) -> str:
    today = _today_of(seen, clock)
    every = sessions.all()
    days = {s.id: sessions.days(s.id) for s in every}
    out = f"{HEAD}<p>The strategy on the prices of the day, minute by minute. <strong>No order is placed.</strong></p>"
    out += f'<div id="now" data-seen="{_mark(seen)}">{_prices(seen, clock)}'
    counted = [d for s in every for d in days[s.id] if d.day.date == today and d.day.state in (OPEN, TRADED)]
    if len(counted) > 1:
        out += (f'<h2 class="day">{day_text(today)}: {signed(sum(d.day.net for d in counted))}</h2>'
                f"<p>{len(counted)} paper sessions together, after charges.</p>")
    for title, state in (("Running", "running"), ("Stopped", "stopped")):
        cards = "".join(_card(s, days[s.id], today) for s in every if s.state == state)
        if cards:
            out += f'<h2>{title}</h2><nav class="menu runs" aria-label="{title} sessions">{cards}</nav>'
    out += "</div>"
    note = (f'<p>With the settings of <a href="/runs?id={from_run}">that backtest</a>.</p>' if from_run else "")
    limits = f"It needs a day loss limit and at most {settings.trading().most_lots} lots a leg."
    loss = f"{spec.day_stop:g}" if spec.day_stop else ""
    return (f'{out}<h2 id="new">New paper session</h2>{note}<p>{limits}</p>'
            '<form id="start" class="pick two" novalidate><div class="wide-cell"><label for="name">Name</label>'
            f'<input id="name" type="text" maxlength="40" required value="{USUAL_NAME}"></div>'
            '<div class="wide-cell"><label for="day_stop">Close for the day at this loss <small>net rupees</small>'
            '</label><input id="day_stop" data-setting="day_stop" data-kind="number" type="number" '
            f'inputmode="decimal" step="any" required value="{loss}"></div>'
            f'<details class="wide-cell"><summary>All settings</summary>{spec_view.form(spec, without=("day_stop",))}'
            '</details><button type="submit">Start on paper</button></form><p id="message" role="alert"></p>')


# --- one session

def _legs(kept: PaperDay) -> str:
    if not kept.legs:
        return ""

    def row(leg: OpenLeg) -> str:
        return (f'<tr><th scope="row">{LEGS[leg.right].capitalize()}</th><td>{leg.sold:.2f}</td>'
                f"<td>{leg.last:.2f}</td><td>{leg.stop:.2f}</td></tr>")

    return ('<h3>Sold now</h3><div class="wide"><table class="sums"><thead><tr><th scope="col">Option</th>'
            '<th scope="col">Sold at ₹</th><th scope="col">Now ₹</th><th scope="col">Stop ₹</th></tr></thead><tbody>'
            f"{''.join(map(row, kept.legs))}</tbody></table></div>")


def _buttons(session: Session, kept: PaperDay | None) -> str:
    if session.stopped_at:
        return ""
    out = ""
    if kept and kept.day.state == OPEN and kept.legs:
        out += "".join(_button("close", leg.right, f"Close the {LEGS[leg.right]}") for leg in kept.legs)
        if len(kept.legs) == 2:
            out += _button("close", "CE PE", "Close both")
        out += '<p class="small">Closed at the next minute\'s price, and not sold again that day.</p>'
    return (f'<div class="acts">{out}{_button("stop", "", "Stop this session")}<p class="small">It closes what is open '
            "and sells nothing any more. It cannot go on afterwards; its days stay.</p></div>")


def _button(what: str, rights: str, text: str) -> str:
    return f'<button type="button" class="quiet" data-act="{what}" data-rights="{rights}">{text}</button>'


COMPARED = {
    runner.SAME: "The backtest of this day makes the same trades.",
    runner.NEAR: "The backtest of this day makes the same trades, at nearly the same prices.",
    runner.BY_HAND: "Not compared with the backtest: you closed something yourself.",
    runner.STARTED_LATE: "Not compared with the backtest: the session was started during the day.",
}


def _checked(kept: PaperDay) -> str:
    out = []
    if kept.note:
        out.append(f"<strong>{html.escape(kept.note)}</strong>")
    if not kept.whole:
        out.append(f"<strong>This day does not count:</strong> for {number(kept.day.unseen)} minutes an option it had "
                   "sold had no price, so its stop could not be seen.")
    elif kept.day.unseen:
        minutes = "1 minute" if kept.day.unseen == 1 else f"{kept.day.unseen} minutes"
        out.append(f"For {minutes} an option it had sold had no price.")
    if kept.compared.startswith(runner.OTHER):
        made = int(kept.compared.split()[1])
        out.append(f"<strong>The backtest of this day makes other trades:</strong> {signed(made)} after charges.")
    elif kept.compared:
        out.append(COMPARED[kept.compared])
    elif kept.over and kept.day.state == TRADED:
        out.append("The backtest of this day follows once its prices were checked.")
    return "<ul>" + "".join(f"<li>{line}</li>" for line in out) + "</ul>" if out else ""


def _one_day(session: Session, kept: PaperDay) -> str:
    day = kept.day
    if day.state == BEFORE:
        return f"<p>It sells at {session.spec.entry_time:%H:%M}. Nothing has happened yet.</p>"
    if day.state == LEFT:
        again = "" if session.stopped_at else " It tries again on the next trading day."
        return f'<p class="status closed"><strong>It sold nothing:</strong> {html.escape(day.reason)}.{again}</p>'
    before = f"{signed(day.gross)} before {rupees(day.charges)} of charges at Zerodha"
    still = " Open options count at their last price." if kept.legs else ""
    expires = "this day" if day.expiry == day.date else day_text(day.expiry) if day.expiry else ""
    lots = f"{session.spec.lots} lot{'s' if session.spec.lots != 1 else ''} of {day.quantity // session.spec.lots}"
    return (f"<p>{before}.{still}</p><p>{number(day.strike or 0)} straddle, {lots}, expires {expires}.</p>{_legs(kept)}"
            f"<h3>What it did</h3>{trades_table(day, session.spec)}{_checked(kept)}")


def _title(kept: PaperDay) -> str:
    amount = f": {signed(kept.day.net)}" if kept.day.state in (OPEN, TRADED) else ""
    return f"{day_text(kept.day.date)}{amount}"


def _earlier(session: Session, days: list[PaperDay]) -> str:
    if not days:
        return ""
    traded = [d for d in days if d.day.state == TRADED]
    counted = [d for d in traded if d.whole]
    left_out = len(traded) - len(counted)
    finished = "1 traded day" if len(counted) == 1 else f"{len(counted)} traded days"
    total = f"<p><strong>{signed(sum(d.day.net for d in counted))}</strong> after charges on {finished}"
    total += f"; {left_out} with missing prices left out.</p>" if left_out else ".</p>"
    rows = ""
    for d in reversed(days):
        what = f'<td colspan="2"><small>{html.escape(d.day.reason) or "waits"}</small></td>'
        if d.day.state in (OPEN, TRADED):
            word = "open" if not d.over else "does not count" if not d.whole else _short_word(d.compared)
            what = f"<td><small>{word}</small></td><td>{signed(d.day.net)}</td>"
        rows += (f'<tr><td><a href="/paper?id={session.id}&amp;date={d.day.date}#result">'
                 f"{day_text(d.day.date, year=False)}</a></td>{what}</tr>")
    return f'<h2>Its days</h2>{total}<table class="trades">{rows}</table>'


def _short_word(compared: str) -> str:
    if compared.startswith(runner.OTHER):
        return "backtest differs"
    return {runner.SAME: "as the backtest", runner.NEAR: "as the backtest"}.get(compared, "")


def _one(sessions: Sessions, session: Session, seen: Seen | None, clock: Any, asked: date | None) -> str:
    days = sessions.days(session.id)
    today = _today_of(seen, clock)
    kept = next((d for d in days if d.day.date == (asked or today)), None)
    out = f'{ONE}<h1>{TAG} {html.escape(session.name)}</h1><p><strong>No order is placed.</strong></p>'
    out += f'<div id="now" data-seen="{_mark(seen)}" data-id="{session.id}">{_prices(seen, clock)}'
    if session.fault:
        out += ('<p class="warn"><strong>This session cannot be worked out now.</strong> It is tried again every '
                f"minute. If this stays, tell Claude what it says here:<small>{html.escape(session.fault)}</small></p>")
    if session.stopped_at:
        out += f'<p class="status">You stopped it on {_moment(session.stopped_at)}.</p>'
    if kept:
        out += f'<h2 class="day" id="result">{_title(kept)}</h2>{_one_day(session, kept)}'
    elif asked:
        out += f'<p class="status closed">It has nothing for {day_text(asked)}.</p>'
    elif not session.stopped_at:
        out += f"<p>It sells at {session.spec.entry_time:%H:%M} on the next trading day.</p>"
    out += ("" if asked and asked != today else _buttons(session, kept)) + "</div>"
    return (f'{out}<p id="message" role="alert"></p>{_earlier(session, days)}{spec_view.listed(session.spec)}'
            f'<p class="small under">Started {_moment(session.started_at)}, with version '
            f"{html.escape(session.version)}.</p>")


def _moment(at: datetime) -> str:
    return f"{day_text(at.date())}, {at:%H:%M} IST"


def _mark(seen: Seen | None) -> str:
    """Changes when there may be something new to show."""
    return f"{seen.until:%Y-%m-%d %H:%M}" if seen and seen.until else ""


def body(store: Store | None, runs: Runs, sessions: Sessions, clock: Any, query: dict[str, str]) -> tuple[int, str]:
    """(status code, the page's content) for `/paper`, `/paper?id=<n>[&date=<day>]` and `/paper?run=<n>`."""
    seen = sessions.feed()
    if "id" not in query:
        run = runs.get(int(query["run"])) if _is_number(query.get("run", "")) else None
        return 200, _list(sessions, seen, clock, run.spec if run else Spec(), str(run.id) if run else "")
    session = sessions.get(int(query["id"])) if _is_number(query["id"]) else None
    if not session:
        return 404, f'{ONE}<p class="status closed"><strong>There is no such session.</strong></p>'
    try:
        asked = date.fromisoformat(query["date"]) if "date" in query else None
    except ValueError:
        return 400, f'{ONE}<p class="status closed"><strong>That is not a day.</strong></p>'
    return 200, _one(sessions, session, seen, clock, asked)


# --- what the page asks of the server

def _is_number(text: str) -> bool:
    return text.isascii() and text.isdigit() and len(text) < 16


def _now(store: Store | None, sessions: Sessions, clock: Any) -> datetime:
    feed = the_feed(store, sessions.feed(), clock)
    if not feed:
        raise Refused("Paper trading is not running on the server. Try again in a minute.")
    return feed.now()


def start(store: Store | None, sessions: Sessions, clock: Any, data: dict[str, Any], version: str, commit: str) -> int:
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


def act(store: Store | None, sessions: Sessions, clock: Any, what: str, data: dict[str, Any]) -> None:
    session = sessions.get(int(data["id"])) if _is_number(data["id"]) else None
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


def state(sessions: Sessions) -> dict[str, Any]:
    return {"seen": _mark(sessions.feed())}
