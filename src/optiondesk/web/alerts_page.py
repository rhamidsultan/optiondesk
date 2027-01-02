"""The pages Alerts and Health (#229)."""
from __future__ import annotations

import html
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from optiondesk.alerts.health import GOOD, LATE, Check, checks
from optiondesk.alerts.store import CRITICAL, INFO, MUTABLE, WARNING, Alert, Alerts, Event
from optiondesk.backups import Backups
from optiondesk.beats import Beats
from optiondesk.paper.sessions import Sessions
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import INDIA, Store
from optiondesk.web.parts import card
from optiondesk.words import day_text

MORE = '<nav><a href="/more">‹ More</a></nav>'
WORDS = {INFO: ""} | {level: f'<span class="chip doubt">{level}</span>' for level in (WARNING, CRITICAL)}
SHOWN = 10
STATES = {GOOD: ("on", "works"), LATE: ("late", "check"), "bad": ("doubt", "problem")}


def _moment(at: datetime) -> str:
    local = at.astimezone(INDIA)
    return f"{day_text(local.date(), year=False)}, {local:%H:%M} IST"


def _one(alert: Alert, muted: set[str]) -> str:
    if alert.seen_at:
        state = "seen"
    elif alert.sent_at:
        state = "sent"
    else:
        state = "switched off" if alert.kind in muted else "not sent"
    button = (f'<button type="button" class="quiet" data-seen-alert="{alert.id}"'
              f' aria-label="Seen: {html.escape(alert.title)}">Seen</button>'
              if alert.level != INFO and not alert.seen_at else "")
    text = "<br>".join(html.escape(line) for line in alert.text.splitlines())
    return (f'<li class="alert {alert.level}" tabindex="-1" data-alert="{alert.id}" data-kind="{alert.kind}"'
            f' data-state="{state}"><p><strong>'
            f'{html.escape(alert.title)}</strong>{"" if alert.kind == "test" else WORDS[alert.level]}</p>'
            f'<p>{text}</p><p class="small">{_moment(alert.made_at)} · {state}</p>{button}</li>')


def body(alerts: Alerts) -> str:
    muted, found = alerts.muted(), alerts.latest()
    channel = alerts.channels().get("telegram")
    connected = bool(channel and channel.label)
    if not connected:
        way = ("<p><strong>No message reaches you yet.</strong> Connect your Telegram: on the server run</p>"
               "<p><code>cd ~/optiondesk &amp;&amp; sudo deploy/alerts.sh telegram</code></p>"
               "<p>It asks for the key of your own bot. You get one from @BotFather in Telegram: send it /newbot.</p>")
    else:
        assert channel
        last = f" The last message arrived {_moment(channel.ok_at)}." if channel.ok_at else ""
        fault = (f'<p class="warn"><strong>Telegram does not work:</strong> {html.escape(channel.error)}, '
                 f"{_moment(channel.error_at)}. It is tried again.</p>") if channel.error and channel.error_at else ""
        way = (f"{fault}<p>Messages go to your bot {html.escape(channel.label)}.{last}</p>"
               '<button type="button" id="test" class="quiet">Send a test</button>')
    switches = "".join(
        f'<label class="switch"><input type="checkbox" data-mute="{kind}"{"" if kind in muted else " checked"}>'
        f"<span>{text}</span></label>" for kind, text in MUTABLE.items())
    first, older = (f'<ul class="alerts">{"".join(_one(a, muted) for a in some)}</ul>' if some else "" for some in (
        found[:SHOWN], found[SHOWN:]))
    listed = (first or '<p id="none">None so far.</p>') + (
        f"<details><summary>Show {len(found) - SHOWN} older</summary>{older}</details>" if older else "")
    latest = f'<div id="latest">{listed}</div>'
    return (f'{MORE}<h1>Alerts</h1><p id="message" class="stick" role="alert"></p>'
            f'{card(way, "Telegram")}{card(latest, "Latest")}'
            + card(f'{switches}<p class="small">Warnings always come. What is critical comes again every 2 minutes '
                   "until you have seen it. Paper trading never sends critical ones.</p>", "What is sent"))


def _check(check: Check) -> str:
    look, word = STATES[check.state]
    return (f'<div><dt>{check.name} <span class="chip {look}">{word}</span></dt>'
            f"<dd>{html.escape(check.text)}</dd></div>")


def health(alerts: Alerts, beats: Beats, sessions: Sessions, backups: Backups, store: Store | None, folder: Path | None,
           version: str, now: datetime) -> str:
    seen = sessions.feed()
    days = stored_days(store, "NIFTY") if store else []
    space = None
    if folder and folder.is_dir():
        disk = shutil.disk_usage(folder)
        space = (disk.free, disk.total)
    found = checks(beats.all(), seen, [f"{s.name} cannot be worked out: {s.fault}." for s in sessions.all()
                                        if s.fault and not s.stopped_at], days[-1] if days else None, space,
                   backups.state(), alerts.channels(), now)
    bad = [c for c in found if c.state != GOOD]
    kind = "warn" if any(c.state != LATE for c in bad) else "status"
    top = ("<p class=\"status\"><strong>Every part works.</strong></p>" if not bad else
           f'<p class="{kind}"><strong>{len(bad)} of {len(found)} '
           f'{"needs" if len(bad) == 1 else "need"} a look:</strong> '
           f'{", ".join(c.name for c in bad)}.</p>')
    return (f'{MORE}<h1>Health</h1>{top}'
            f'<p class="small">Looked at {_moment(now)}. <a href="/health-page">Look again</a></p>'
            f'{card(f"<dl class=\"health\">{"".join(map(_check, found))}</dl>")}'
            f'<p class="small">Version {html.escape(version)}.</p>')


# --- what the page asks of the server

def test(alerts: Alerts, now: datetime) -> None:
    alerts.note([Event(f"test:{now.isoformat()}", "test", WARNING, "Test", "This is a test. Tap Seen: then the page "
                       "Alerts says so.")], now)


def change(alerts: Alerts, what: str, data: dict[str, Any], now: datetime) -> None:
    """Raises ValueError with what to say."""
    if what == "test":
        test(alerts, now)
    elif what == "seen":
        number = data["id"]
        if not (number.isascii() and number.isdigit() and len(number) < 19):
            raise ValueError("There is no such alert.")
        alerts.seen(int(number), now)
    else:
        alerts.mute(data["id"], on=data.get("on") is True)
