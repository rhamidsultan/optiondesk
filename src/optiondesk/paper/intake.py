"""Today's prices, sent minute by minute by the server that records them (PBI P-01, #88; DATA-04).

The sender (`deploy/forward/forward_prices.py`, on the Algo Lab server) reads the one-second recordings there and sends
every finished minute of them, once, in order. Here

    Intake(root).wanted(now)          the minute that is expected next
    Intake(root).take(minute, body)   checks what was sent and keeps it: raw/<day>/<HHMM>.csv.gz
    Builder(root).build(now)          makes one-minute bars of what is new, with the importer's own code, and tells
                                      `feed.Live` how far they are complete (live.json)

`root` is a store of its own beside the price history, so nothing that arrives here can touch the history. A minute is
kept as it came the first time: what a paper session has seen never changes under it.

What arrives is not trusted, although the sender has a secret: it is only numbers for known names within the minute it
claims to be, of limited size.
"""
from __future__ import annotations

import csv
import io
import logging
import math
import os
import re
import tempfile
import zlib
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta
from pathlib import Path

import duckdb

from optiondesk.env import Environment
from optiondesk.paper.feed import LIVE_FILE, Live
from optiondesk.prices import importer, quality
from optiondesk.prices.store import BAR, INDIA, Store
from optiondesk.reference import parse_date

log = logging.getLogger("optiondesk.intake")
HEADER = ("name", "time", "open", "high", "low", "close", "volume", "oi", "day_high")
QUOTES = ("bid", "ask")  # sent since #234; what came before has only HEADER
NAME = re.compile(r"NIFTY|INDIAVIX|(\d{4}-\d\d-\d\d)_\d{4,6}(CE|PE)")
# Of one minute: bytes, bytes, rows, names, expiries. The recorder has 246 names and two expiries, a row a second each.
MOST_SENT, MOST_UNPACKED, MOST_ROWS, MOST_NAMES, MOST_EXPIRIES = 2**20, 3 * 2**20, 20_000, 400, 4
OPENING, CLOSING = time(9, 15), time(15, 45)  # nothing before or after is asked for; the calendar decides what counts
CONTEXT = 30  # minutes before a new one that its bars are made with: volumes and the day's high are differences
AT_ONCE = 15  # minutes made in one go, after a pause
TRIES = 20  # to make the bars of the same minutes, before they are given up
KEEP_DAYS = 5  # raw days; the bars stay
CHECK_FROM = time(15, 50)
CHECK_PAUSE = timedelta(minutes=5)  # after a check that failed


def folder_of(environment: Environment) -> Path | None:
    """Where minutes that are handed in go; None where nobody may hand any in. The live environment reads its prices
    itself (P-29): what another machine says must never decide about a real order."""
    chosen = os.environ.get("OD_LIVE")
    return Path(chosen) if chosen and not environment.is_live else None


class NotTaken(ValueError):
    """The minute is refused; the message is for the sender's log."""


class Intake:
    def __init__(self, root: Path) -> None:
        self.root = root

    def folder(self, day: date) -> Path:
        return self.root / "raw" / day.isoformat()

    def minutes(self, day: date) -> list[datetime]:
        """The minutes that are here, in order."""
        found = sorted(p.name[:4] for p in self.folder(day).glob("[0-9][0-9][0-9][0-9].csv.gz"))
        return [datetime.combine(day, time(int(n[:2]), int(n[2:])), INDIA) for n in found]

    def path(self, minute: datetime) -> Path:
        return self.folder(minute.date()) / f"{minute:%H%M}.csv.gz"

    def wanted(self, now: datetime) -> datetime | None:
        """The minute to send next; None when today is complete."""
        day = now.astimezone(INDIA).date()
        here = self.minutes(day)
        following = here[-1] + BAR if here else datetime.combine(day, OPENING, INDIA)
        return following if following.time() < CLOSING else None

    def take(self, minute: datetime, body: bytes, now: datetime) -> None:
        minute = minute.astimezone(INDIA)
        if minute.second or minute.microsecond or minute + BAR > now:
            raise NotTaken("this is not a minute that has ended")
        if self.path(minute).exists():
            return  # sent again because the answer got lost
        if minute != self.wanted(now):
            raise NotTaken("this is not the minute that is wanted")
        check(minute, body)
        path = self.path(minute)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}")
        temporary.write_bytes(body)
        os.replace(temporary, path)
        self._tidy(minute.date())

    def _tidy(self, today: date) -> None:
        for folder in sorted((self.root / "raw").glob("????-??-??"))[:-KEEP_DAYS]:
            if folder.name < str(today):
                for path in folder.iterdir():
                    path.unlink()
                folder.rmdir()


def unpacked(body: bytes) -> str:
    """The text of a gzip file, but never more than MOST_UNPACKED of it."""
    if len(body) > MOST_SENT:
        raise NotTaken("too large")
    reader = zlib.decompressobj(wbits=31)
    try:
        data = reader.decompress(body, MOST_UNPACKED + 1)
        if len(data) > MOST_UNPACKED or not reader.eof or reader.unused_data:
            raise NotTaken("too large, or not whole")
        return data.decode("ascii")
    except (zlib.error, UnicodeDecodeError) as e:
        raise NotTaken("not a gzip file of plain text") from e


def rows(text: str) -> Iterator[list[str]]:
    reader = csv.reader(io.StringIO(text), strict=True)
    try:
        header = tuple(next(reader, ()))
        if header not in (HEADER, (*HEADER, *QUOTES)):
            raise NotTaken("unexpected columns")
        for row in reader:
            if len(row) != len(header):
                raise NotTaken("a row that is not whole")
            yield row if len(header) > len(HEADER) else [*row, "", ""]
    except csv.Error as e:
        raise NotTaken("not a CSV file") from e


def check(minute: datetime, body: bytes) -> None:
    """Raises NotTaken unless every row is a second of that minute, of a known name, with possible prices."""
    begin = f"{minute:%Y-%m-%d %H:%M}:"
    names: set[str] = set()
    for count, row in enumerate(rows(unpacked(body)), 1):
        if count > MOST_ROWS:
            raise NotTaken("too many rows")
        name, at, *values = row
        known = NAME.fullmatch(name)
        if not known or not re.fullmatch(re.escape(begin) + r"[0-5]\d", at):
            raise NotTaken("a name or a time that does not belong here")
        if name not in names:
            names.add(name)
            if len(names) > MOST_NAMES or len({n[:10] for n in names if "_" in n}) > MOST_EXPIRIES:
                raise NotTaken("too many names or expiries")
        try:
            if known[1]:
                parse_date(known[1])
            if any(re.search(r"[^0-9.eE+-]", v) for v in values):  # float() would let spaces and line ends pass
                raise ValueError
            numbers = [float(v) if v else None for v in values]
        except ValueError as e:
            raise NotTaken("something that is not a number") from e
        prices = numbers[:4]
        volume = numbers[4]
        if volume is not None and -importer.WRAP / 2 <= volume < 0:
            numbers[4] = volume + importer.WRAP  # the recorder's sign, past 2,147,483,647: the importer reads it so too
        if any(n is not None and not (math.isfinite(n) and 0 <= n < 1e12) for n in numbers) or None in prices:
            raise NotTaken("a price that cannot be")
        open_, high, low, close = (p or 0.0 for p in prices)
        if not low <= min(open_, close) <= max(open_, close) <= high:
            raise NotTaken("prices that contradict each other")


class Builder:
    """Makes the bars. One at a time: the paper runner has it."""

    def __init__(self, root: Path) -> None:
        self.intake, self.store = Intake(root), Store(root)
        self._read: dict[datetime, dict[str, list[str]]] = {}
        self._checked: set[date] = set()
        self._check_again: datetime | None = None
        self._tries = 0

    def build(self, now: datetime) -> int:
        """The number of new minutes."""
        day = now.astimezone(INDIA).date()
        here = self.intake.minutes(day)
        done = Live(self.intake.root, lambda: now).until()
        new = [m for m in here if done is None or m >= done][:AT_ONCE]
        if not new:
            return 0
        first = here.index(new[0])
        window = here[max(0, first - CONTEXT):first + len(new)]
        self._read = {m: self._read.get(m) or self._rows(m) for m in window}
        try:
            self._make(day, new)
        except (importer.ImportFailed, duckdb.Error, OSError) as e:
            self._tries += 1
            log.error("the bars of %s to %s could not be made (%s): %s", new[0], new[-1], self._tries, e)
            if self._tries < TRIES:
                return 0  # nobody is told that these minutes are complete; the page says that prices have stopped
        self._tries = 0
        importer.write_json(self.intake.root / LIVE_FILE, {"until": (new[-1] + BAR).isoformat()})
        return len(new)

    def check(self, now: datetime) -> list[date]:
        """After the close each day gets the quality check of the price history: the day filters of the next one need
        its closing prices, and the paper day is compared with its backtest. The days that were checked."""
        now = now.astimezone(INDIA)
        ended = {date.fromisoformat(p.name) for p in (self.intake.root / "raw").glob("????-??-??")}
        new = {d for d in ended if d < now.date() or d == now.date() and now.time() >= CHECK_FROM} - self._checked
        if not new or self._check_again and now < self._check_again:
            return []
        try:
            done = quality.check(quality.Checker(self.store), importer.UNDERLYING, set(), log.info)
            self._checked |= new
            return done
        except (duckdb.Error, OSError, LookupError, ValueError) as e:
            self._check_again = now + CHECK_PAUSE
            log.error("%s could not be checked: %s", ", ".join(map(str, sorted(new))), e)
            return []

    def _rows(self, minute: datetime) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        try:
            for name, *rest in rows(unpacked(self.intake.path(minute).read_bytes())):
                out.setdefault(name, []).append(",".join(rest))
        except NotTaken as e:  # it was whole when it came: the disk lost it
            log.error("%s cannot be read again: %s", minute, e)
            return {}
        return out

    def _make(self, day: date, new: list[datetime]) -> None:
        """The window's seconds are written as the recorder's files and read by the importer; of its bars only the
        new minutes are kept."""
        with tempfile.TemporaryDirectory(prefix="od-intake-") as scratch:
            folder = Path(scratch) / "sec1" / day.isoformat()
            folder.mkdir(parents=True)
            names = sorted({name for part in self._read.values() for name in part})
            if importer.UNDERLYING not in names:
                return  # nothing says which minutes were recorded
            for name in names:
                lines = [line for part in self._read.values() for line in part.get(name, [])]
                (folder / f"{name}.csv").write_text("\n".join([",".join((*HEADER[1:], *QUOTES)), *lines]) + "\n")
            (packed,) = importer.recorded_units(Path(scratch))
            with importer.unpacked(packed, Path(scratch)) as unit, self.store.connect() as con:
                importer.load(con, unit)
                con.execute("DELETE FROM quotes WHERE start < ? OR start >= ?", [new[0], new[-1] + BAR])
                self.store.put_quotes(con, importer.UNDERLYING)
                for segment, underlying in unit.places:
                    con.execute("CREATE OR REPLACE TEMP TABLE new_bars AS SELECT * EXCLUDE (segment, underlying) FROM "
                                "bars WHERE segment = ? AND underlying = ? AND start >= ? AND start < ?",
                                [segment, underlying, new[0], new[-1] + timedelta(minutes=1)])
                    self.store.put(con, segment, underlying)
