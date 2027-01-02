"""Whether each part works (#229, part of #104)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from optiondesk import calendar as trading_calendar
from optiondesk.alerts.store import Channel
from optiondesk.alerts.watch import market_is_open
from optiondesk.backups import State
from optiondesk.paper.feed import lag
from optiondesk.paper.ready import EXCHANGE
from optiondesk.paper.sessions import Seen
from optiondesk.prices.store import INDIA
from optiondesk.rules import RuleMissing
from optiondesk.words import day_text

GOOD, LATE, BAD = "good", "late", "bad"
AMBER, RED = timedelta(minutes=1), timedelta(minutes=2)
LOW, FULL = 15, 5  # percent of the disk still free
DAILY = timedelta(hours=36)  # a night was missed
MISSED, LOST = timedelta(days=3), timedelta(days=7)  # since the newest one on the Mac
TRIED = timedelta(days=35)  # a rehearsal a month
FETCH = "bash ~/Trading/optiondesk/deploy/get-backup.command"
BEHIND = timedelta(days=1)  # the recorded day comes over in the evening


@dataclass(frozen=True)
class Check:
    name: str
    state: str
    text: str


def heard(name: str, at: datetime | None, now: datetime) -> Check:
    if at is None:
        return Check(name, BAD, "Was never heard of.")
    passed = now - at
    if passed < AMBER:
        return Check(name, GOOD, "Runs.")
    minutes = int(passed.total_seconds() // 60)
    ago = f"{minutes} minute{'' if minutes == 1 else 's'}" if minutes < 120 else f"{minutes // 60} hours"
    return Check(name, LATE if passed < RED else BAD, f"Was last heard of {ago} ago.")


def paper(runner: datetime | None, faults: Sequence[str], now: datetime) -> Check:
    found = heard("Paper trading", runner, now)
    return Check(found.name, BAD, " ".join(faults)) if faults and found.state == GOOD else found


def live(until: datetime | None, now: datetime) -> Check:
    """Today's prices, which paper trading needs minute by minute."""
    if not market_is_open(now):
        return Check("Live prices", GOOD, "The market is closed.")
    behind = lag(now, until)
    if until is None or behind is None or until.astimezone(INDIA).date() != now.astimezone(INDIA).date():
        return Check("Live prices", BAD, "None of today has come.")
    state = GOOD if behind < AMBER else LATE if behind < RED else BAD
    return Check("Live prices", state, f"Up to {until.astimezone(INDIA):%H:%M} IST today.")


def prices(last: date | None, now: datetime) -> Check:
    """The last day with prices against the last trading day that is over since a day."""
    if last is None:
        return Check("Price history", BAD, "There are no prices.")
    try:
        wanted = trading_calendar.current().previous_trading_day(EXCHANGE, (now.astimezone(INDIA) - BEHIND).date())
    except RuleMissing:
        return Check("Price history", LATE, "The calendar of trading days ends. Tell Claude.")
    text = f"Up to {day_text(last)}."
    return Check("Price history", GOOD, text) if last >= wanted else Check(
        "Price history", LATE, f"{text} {day_text(wanted, year=False)} is missing.")


def disk(free: int, size: int) -> Check:
    percent = free * 100 // max(size, 1)
    state = GOOD if percent >= LOW else LATE if percent >= FULL else BAD
    return Check("Disk", state, f"{free / 2**30:.1f} GB free of {size / 2**30:.0f} GB.")


def backup(known: State | None, now: datetime) -> Check:
    """A backup counts once it is on the Mac: one on this server dies with it."""
    name = "Backup"
    if known is None:
        return Check(name, LATE, f"Not set up: if this server is lost, its history is lost. On the Mac run: {FETCH}")
    if now - known.made > DAILY:
        return Check(name, BAD, f"The last one is of {_day(known.made)}; there should be one every night. Tell Claude.")
    if known.safe is None or now - known.safe > MISSED:
        last = f"The last one on your Mac is of {_day(known.safe)}." if known.safe else "None has reached your Mac."
        return Check(name, BAD if known.safe is None or now - known.safe > LOST else LATE,
                     f"{last} Switch the Mac on in the evening, or run there: {FETCH}")
    if known.rehearsed is None or now - known.rehearsed > TRIED:
        last = f"Last tried on {_day(known.rehearsed)}." if known.rehearsed else "Never tried."
        return Check(name, LATE, f"{last} On the Mac run: {FETCH} rehearse")
    return Check(name, GOOD, f"On your Mac up to {_day(known.safe)}. Restoring was tried on {_day(known.rehearsed)}.")


def backup_waits(known: State | None, now: datetime) -> bool:
    """Worth a message: all but a Mac that was off for some days."""
    return backup(known, now).state == BAD or known is None or known.rehearsed is None or now - known.rehearsed > TRIED


def _day(at: datetime) -> str:
    return day_text(at.astimezone(INDIA).date(), year=False)


def way(name: str, channel: Channel | None, what: str, without: str) -> Check:
    if not channel or not channel.label:
        return Check(name, LATE, without)
    if channel.error:
        since = f", at {channel.error_at.astimezone(INDIA):%H:%M} IST" if channel.error_at else ""
        return Check(name, BAD, f"{channel.label}: {channel.error}{since}.")
    return Check(name, GOOD, f"{channel.label}. {what}")


def checks(beats: Mapping[str, datetime], seen: Seen | None, faults: Sequence[str], last: date | None,
           space: tuple[int, int] | None, known: State | None,
           channels: Mapping[str, Channel], now: datetime) -> list[Check]:
    return [Check("Web pages", GOOD, "You are reading one."), Check("Database", GOOD, "Answers."),
            paper(seen.seen_at if seen else None, faults, now),
            live(seen.until if seen else None, now), heard("Backtests", beats.get("backtest"), now),
            heard("Alerts", beats.get("alerts"), now), prices(last, now), *([disk(*space)] if space else []),
            backup(known, now),
            way("Telegram", channels.get("telegram"), "Messages arrive there.",
                "Not connected: no message reaches you."),
            way("Outside watchdog", channels.get("watchdog"), "It tells you when this server is gone.",
                "Not connected: if this server dies, nobody tells you.")]
