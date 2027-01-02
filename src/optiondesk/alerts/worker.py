"""python -m optiondesk.alerts.worker: looks every few seconds at what the other parts keep, and sends what is worth a
message (#229).

A program of its own, the only one that reaches Telegram and the only one that can read the bot's key.
"""
from __future__ import annotations

import http.client
import json
import logging
import os
import re
import sys
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg

from optiondesk import calendar as trading_calendar
from optiondesk import env
from optiondesk.alerts import health, telegram
from optiondesk.alerts.store import CRITICAL, WARNING, Alert, Alerts, Event
from optiondesk.alerts.telegram import Chat, TelegramError
from optiondesk.alerts.watch import GONE, SILENT, look, market_is_open, trouble
from optiondesk.backups import Backups
from optiondesk.beats import Beats
from optiondesk.paper.admin import FeedKey
from optiondesk.paper.intake import folder_of
from optiondesk.paper.ready import EXCHANGE
from optiondesk.paper.sessions import Sessions
from optiondesk.prices.store import INDIA, Store
from optiondesk.rules import RuleMissing

log = logging.getLogger("optiondesk.alerts")
PAUSE = 5.0  # seconds
MINUTE = timedelta(seconds=60)
TIDY = timedelta(hours=12)
DELAY = timedelta(minutes=1)
MARKS = {CRITICAL: "🔴 ", WARNING: "⚠️ "}
WATCHDOG = re.compile(r"https://hc-ping\.com/[0-9a-f-]{36}", re.ASCII)
TELEGRAM, OUTSIDE = "telegram", "watchdog"


def worded(alert: Alert, where: str, now: datetime) -> str:
    """One that comes late, or again, says of when it is."""
    late = f"\nThis is of {alert.made_at.astimezone(INDIA):%H:%M} IST." if (
        now - alert.made_at > DELAY and alert.kind not in ("trade", "day")) else ""
    return f"{MARKS.get(alert.level, '')}{where} · {alert.title}\n{alert.text}".rstrip() + late


def ping(address: str) -> None:
    with urllib.request.urlopen(address, timeout=10) as answer:
        answer.read(100)


@dataclass
class Worker:
    sessions: Sessions
    alerts: Alerts
    beats: Beats
    key: FeedKey
    backups: Backups
    store: Store | None
    folder: Path  # with telegram.json and watchdog.json, or nothing
    where: str  # the environment, as every message begins
    ask: telegram.Ask = telegram.ask
    ping: Callable[[str], None] = ping
    after: int = 0  # the last answer of Telegram
    asked: datetime | None = None  # whether the next day is ready
    pinged: datetime | None = None
    tidied: datetime | None = None
    blocked: bool = False  # nothing can be sent, though Telegram answers
    told: dict[str, str] = field(default_factory=dict)

    def once(self, now: datetime) -> None:
        """One look. What goes wrong with one way to the owner never stops the other, nor the looking."""
        self.beats.tell("alerts")
        today, seen, sessions = now.astimezone(INDIA).date(), self.sessions.feed(), self.sessions.all()
        every = [(s, self.sessions.day(s.id, today)) for s in sessions]
        ready = not self.asked or now - self.asked >= MINUTE
        self.asked = now if ready else self.asked
        found = trouble(every, seen, now)
        self.alerts.troubles(found, now, hidden=any(e.key == GONE for e in found or ()))
        try:
            before = trading_calendar.current().previous_trading_day(EXCHANGE, today)
            late = [(s, self.sessions.day(s.id, before)) for s in sessions]
        except RuleMissing:
            late = []  # the calendar ends; the page Health says so
        self.alerts.note(look(self.store, every, seen, self.key.times(), now, ready, late), now)
        if ready:  # once a minute
            self._backup(now)
        self._telegram(now)
        self._watchdog(now, running=any(not s.stopped_at for s, _ in every), alive=bool(
            seen and now - seen.seen_at <= SILENT))
        if not self.tidied or now - self.tidied > TIDY:
            self.alerts.tidy(now)
            self.tidied = now

    def _backup(self, now: datetime) -> None:
        """Once a week while it lasts: nobody must act at once, and nobody may forget it."""
        known, week = self.backups.state(), now.astimezone(INDIA).isocalendar()
        if health.backup_waits(known, now):
            self.alerts.note([Event(f"backup:{week.year}-{week.week}", "trouble", WARNING, "The backup needs you",
                                    health.backup(known, now).text)], now)

    def _telegram(self, now: datetime) -> None:
        to = Chat.load(self.folder / "telegram.json")
        self.alerts.channel(TELEGRAM, to.name if to else "", now)
        if not to:
            return
        error: str | None = None
        try:
            self.after, seen = telegram.answers(to, self.after, self.ask)
            for number in seen:
                self.alerts.seen(number, now)
            if not self.blocked:
                self.alerts.clear(TELEGRAM)
                self.told[TELEGRAM] = ""
        except TelegramError as e:
            error = str(e)
        for alert in self.alerts.due(now):
            button = alert.id if alert.level in (WARNING, CRITICAL) else None
            try:
                telegram.send(to, worded(alert, self.where, now), button, self.ask)
            except TelegramError as e:
                error, self.blocked = str(e), e.lasting
                self.alerts.failed(alert.id, now)
                break  # the others wait for the next look
            self.alerts.sent(alert.id, now)
            error, self.blocked = "", False
        if error is not None:
            self.alerts.channel(TELEGRAM, to.name, now, error)
            if error and self.told.get(TELEGRAM) != error:
                log.warning("telegram: %s", error)
            self.told[TELEGRAM] = error

    def _watchdog(self, now: datetime, running: bool, alive: bool) -> None:
        """Somebody outside hears from here every minute, and tells the owner when that ends. It also ends when paper
        trading is gone while the market is open: then this server is not well, whoever can still speak."""
        try:
            address = json.loads((self.folder / "watchdog.json").read_text())["url"]
        except (OSError, ValueError, KeyError, TypeError):
            address = ""
        good = isinstance(address, str) and WATCHDOG.fullmatch(address) is not None
        self.alerts.channel(OUTSIDE, "healthchecks.io" if good else "", now)
        if not good or self.pinged and now - self.pinged < MINUTE or running and not alive and market_is_open(now):
            return
        self.pinged = now
        try:
            self.ping(address)
            self.alerts.channel(OUTSIDE, "healthchecks.io", now, "")
        except (OSError, ValueError, http.client.HTTPException) as e:
            self.alerts.channel(OUTSIDE, "healthchecks.io", now, "it could not be reached")
            log.warning("watchdog: %s", type(e).__name__)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
    environment, url = env.current(), os.environ["OD_DATABASE_URL"]
    prices = os.environ.get("OD_PRICES")
    worker = Worker(Sessions(url), Alerts(url), Beats(url), FeedKey(url), Backups(url),
                    Store(Path(prices), also=folder_of(environment)) if prices else None,
                    Path(os.environ.get("OD_ALERTS") or "/etc/optiondesk-alerts"), environment.name.upper())
    parent = os.getppid()
    while os.getppid() == parent:  # what started it is still there
        try:
            for keeper in (worker.sessions, worker.alerts, worker.beats, worker.key):
                keeper.create_schema()
            with worker.alerts.only_sender() as mine:
                while mine and os.getppid() == parent:
                    worker.once(datetime.now(UTC))
                    time.sleep(PAUSE)
        except psycopg.OperationalError as e:
            log.warning("the database is away: %s", type(e).__name__)
        time.sleep(PAUSE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
