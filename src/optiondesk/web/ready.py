"""The card that says what paper trading still lacks for the next trading day (PBI #224); paper/ready.py finds it."""
from __future__ import annotations

import html
from collections.abc import Sequence
from datetime import datetime

from optiondesk.paper.ready import Key, Line, find
from optiondesk.paper.sessions import Seen, Session
from optiondesk.prices.store import Store
from optiondesk.web.parts import card
from optiondesk.words import day_text


def _line(line: Line) -> str:
    command = f"<code>{line.command}</code>" if line.command else ""
    return f"<li>{html.escape(line.text, quote=False)}{command}{html.escape(line.after, quote=False)}</li>"


def body(store: Store | None, every: Sequence[Session], seen: Seen | None, key: Key, now: datetime) -> str:
    found = find(store, every, seen, key, now)
    if not found:
        return ""
    if not found.day:
        return card("<p>The calendar of trading days ends. Tell Claude.</p>", "The next trading day")
    title = day_text(found.day, year=False)
    note = f"<p>{html.escape(found.note, quote=False)}</p>" if found.note else ""
    if found.todo:
        return card(f"<ul>{''.join(map(_line, found.todo))}</ul>{note}", f"Not ready for {title} yet")
    if not found.sells:
        return card(note, f"Nothing is sold on {title}")
    who = ", ".join(f"{html.escape(s.name)} sells at {s.spec.entry_time:%H:%M}" for s in found.sells)
    return card(f"<p><strong>Everything is there.</strong> {who} IST, if the day filters allow it. The day's prices "
                f"start at {found.opens:%H:%M}.</p>{note}", f"Ready for {title}")
