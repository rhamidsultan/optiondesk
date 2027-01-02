"""1-minute bars in Parquet files, read with DuckDB (PBI F-08, #8; DATA-03, 06, 07, 12).

    store = Store(Path("/prices"))
    store.write(Instrument("options", "NIFTY", date(2026, 12, 29), 25_300, "CE"), bars)
    store.read(instrument, first_day, last_day, as_of=now).bars      # only what was known at `now`
    store.read(instrument, first_day, last_day, sources=["truedata"])  # one source, never mixed with another

One file holds one source's bars of one day (and, for options, of one expiry):

    <root>/1m/<segment>/<underlying>/<yyyy>/<mm>/<yyyy-mm-dd>/[<expiry>.]<source>.parquet

so reading a few days opens only those days' files. A bar is named by its START, and its prices are known only at its
end: `known_at`. Times are instants and are handed out in India time; a time without a zone is refused. Two sources can
hold the same minute: both are kept, and a reader gets the bar of the first source in `settings.toml` that has it.

Whoever trades on these bars must know (functional-reviewer, 29 Dec 2026):
- `read` gives everything that is stored: also minutes before the opening and in the closing auction, and prices that
  the quality check (`dq/`) found wrong. Ask `coverage` whether a day can be used.
- A bar with volume 0 repeats an old price; nothing was traded. An empty volume means that it is not known.
- Without `as_of` a bar must not be used before its `known_at`.
- Highs and lows differ from source to source: Zerodha's reach further than TrueData's, so years with only TrueData can
  miss a stop. A minute that the 1-second recording did not cover is not there at all, often 09:15, so the first stored
  bar is not always the opening price.
"""
from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import duckdb

from optiondesk import settings
from optiondesk.settings import SOURCES

INDIA = ZoneInfo("Asia/Kolkata")
BAR = timedelta(minutes=1)
SEGMENTS = ("index", "futures", "options")
_NAME = re.compile(r"[A-Z][A-Z0-9]*")
COLUMNS = ('expiry DATE, strike INTEGER, "right" VARCHAR, start TIMESTAMPTZ, open DOUBLE, high DOUBLE, low DOUBLE, '
           "close DOUBLE, volume BIGINT, oi BIGINT, source VARCHAR")
QUOTE_COLUMNS = ('expiry DATE, strike INTEGER, "right" VARCHAR, start TIMESTAMPTZ, bid DOUBLE, ask DOUBLE, '
                 "bid_end DOUBLE, ask_end DOUBLE")
KEY = 'expiry, strike, "right", start'


class StoreError(ValueError):
    """Something that must not go into the store, or a store that does not hold what it should."""


@dataclass(frozen=True, order=True)
class Instrument:
    segment: str  # index, futures (the nearest contract, as the vendor joins them) or options
    underlying: str
    expiry: date | None = None  # options only, like strike and right
    strike: int | None = None
    right: str | None = None  # CE or PE

    def __post_init__(self) -> None:
        check_name(self.segment, self.underlying)
        contract = (self.expiry, self.strike, self.right)
        if self.segment == "options":
            a_day = isinstance(self.expiry, date) and not isinstance(self.expiry, datetime)
            if not a_day or self.right not in ("CE", "PE") or not isinstance(self.strike, int) or self.strike <= 0:
                raise StoreError(f"an option needs an expiry, a strike and CE or PE, not {contract}")
        elif contract != (None, None, None):
            raise StoreError(f"only options have an expiry, a strike and a right, not {self.segment}")

    def __str__(self) -> str:
        if self.segment == "options":
            return f"{self.underlying} {self.expiry} {self.strike} {self.right}"
        return f"{self.underlying} {self.segment}"


@dataclass(frozen=True)
class Bar:
    start: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int | None = None  # None = the source does not say
    oi: int | None = None
    source: str = ""

    @property
    def known_at(self) -> datetime:
        return self.start + BAR


@dataclass(frozen=True)
class Quote:
    """The best bid and ask of an option at the beginning and at the end of a minute; None where there was none."""
    bid: float | None
    ask: float | None
    bid_end: float | None
    ask_end: float | None


@dataclass(frozen=True)
class Read:
    bars: list[Bar]
    files: list[Path]  # what was opened


def check_name(segment: str, underlying: str) -> None:
    if segment not in SEGMENTS:
        raise StoreError(f"segment must be one of {', '.join(SEGMENTS)}, not {segment!r}")
    if not _NAME.fullmatch(underlying):
        raise StoreError(f"{underlying!r} is not the name of an underlying")


def aware(moment: datetime, what: str) -> datetime:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise StoreError(f"{what} {moment} has no time zone")
    return moment.astimezone(INDIA)


def quoted(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


class Store:
    def __init__(self, root: Path, order: Sequence[str] | None = None, *, also: Path | None = None) -> None:
        """`also` is a second store that is only read: today's prices beside the history (P-01, #88)."""
        self.root, self.roots = root, (root, also) if also else (root,)
        self.order = tuple(order or settings.prices().source_order)

    @contextmanager
    def connect(self) -> Iterator[duckdb.DuckDBPyConnection]:
        """A DuckDB of its own that never fetches anything from the network and stays small on a small server."""
        with tempfile.TemporaryDirectory(prefix="od-duckdb-") as scratch:
            con = duckdb.connect(config={"autoinstall_known_extensions": "false",
                                         "autoload_known_extensions": "false", "threads": 2, "memory_limit": "500MB",
                                         "temp_directory": scratch, "preserve_insertion_order": "false"})
            try:
                con.execute("SET TimeZone = 'Asia/Kolkata'")
                yield con
            finally:
                con.close()

    # --- where things are

    def folder(self, segment: str, underlying: str, day: date | None = None) -> Path:
        check_name(segment, underlying)
        base = self.root / "1m" / segment / underlying
        return base if day is None else base / f"{day:%Y}" / f"{day:%m}" / day.isoformat()

    def days(self, segment: str, underlying: str) -> list[date]:
        """Every day with at least one file, in order."""
        own = self.folder(segment, underlying)
        found = (p for root in self.roots for p in (root / own.relative_to(self.root)).glob("[0-9]*/[0-9]*/????-??-??"))
        return sorted({date.fromisoformat(p.name) for p in found if any(p.glob("*.parquet"))})

    def files(self, segment: str, underlying: str, first: date, last: date, *, expiry: date | None = None,
              sources: Sequence[str] | None = None) -> list[Path]:
        """The files of those days, without opening them; `sources` leaves the others out."""
        wanted = self._sources(sources)
        out, day = [], first
        while day <= last:
            own = self.folder(segment, underlying, day).relative_to(self.root)
            for source in wanted:
                name = (f"{expiry}.{source}.parquet" if expiry else f"*.{source}.parquet" if segment == "options" else
                        f"{source}.parquet")
                found = {path.name: path for root in reversed(self.roots) for path in (root / own).glob(name)}
                out += [found[n] for n in sorted(found)]  # the history's own file wins over one beside it
            day += timedelta(days=1)
        return out

    def _sources(self, sources: Sequence[str] | None) -> tuple[str, ...]:
        if sources is None:
            return self.order
        unknown = set(sources) - set(SOURCES)
        if unknown or not sources:
            wrong = ", ".join(sorted(unknown)) or "none"
            raise StoreError(f"sources must be some of {', '.join(SOURCES)}, not {wrong}")
        return tuple(sources)

    # --- writing

    def write(self, instrument: Instrument, bars: Iterable[Bar]) -> list[Path]:
        """Add bars of one instrument; a bar the same source already had is replaced. The files written."""
        rows, seen = [], set()
        for b in bars:
            start = aware(b.start, "bar start")
            if start.second or start.microsecond:
                raise StoreError(f"bar start {start} is not on a whole minute")
            if b.source not in SOURCES:
                raise StoreError(f"a bar needs its source, one of {', '.join(SOURCES)}, not {b.source!r}")
            if (start, b.source) in seen:
                raise StoreError(f"two bars of {b.source} start at {start}")
            seen.add((start, b.source))
            rows.append((instrument.expiry, instrument.strike, instrument.right, start, b.open, b.high, b.low, b.close,
                         b.volume, b.oi, b.source))
        with self.connect() as con:
            con.execute(f"CREATE TABLE new_bars ({COLUMNS})")
            if rows:
                con.executemany(f"INSERT INTO new_bars VALUES ({', '.join('?' * 11)})", rows)
            return self.put(con, instrument.segment, instrument.underlying)

    def put(self, con: duckdb.DuckDBPyConnection, segment: str, underlying: str, *, whole: bool = False) -> list[Path]:
        """Write the table `new_bars` (COLUMNS) to its day files. With `whole` it holds everything the source has of
        each (day, expiry) in it and replaces those files; without, their other bars stay."""
        out = []
        for day, expiry, source in con.execute(
                "SELECT DISTINCT CAST(start AS DATE), expiry, source FROM new_bars ORDER BY ALL").fetchall():
            if source not in SOURCES or (expiry is None) != (segment != "options"):
                raise StoreError(f"{segment} {day}: expiry {expiry}, source {source!r} do not fit")
            path = self.folder(segment, underlying, day) / f"{f'{expiry}.' if expiry else ''}{source}.parquet"
            path.parent.mkdir(parents=True, exist_ok=True)
            part = f"SELECT * FROM new_bars WHERE CAST(start AS DATE) = DATE '{day}' AND source = '{source}'"
            part += f" AND expiry = DATE '{expiry}'" if expiry else ""
            if path.exists() and not whole:
                same = " AND ".join(f"new.{c} IS NOT DISTINCT FROM old.{c}" for c in KEY.split(", "))
                part = (f"{part} UNION ALL SELECT * FROM read_parquet({quoted(path)}) old "
                        f"WHERE NOT EXISTS (SELECT 1 FROM ({part}) new WHERE {same})")
            temporary = path.with_name(f".{path.name}.{os.getpid()}")
            con.execute(f'COPY (SELECT * FROM ({part}) ORDER BY strike, "right", start) TO {quoted(temporary)} '
                        "(FORMAT parquet, COMPRESSION zstd)")
            os.replace(temporary, path)  # a reader sees the old file or the new one, never half of one
            out.append(path)
        return out

    # --- recorded bids and asks (#234): one file for a day and an expiry, beside the bars and never mixed with them

    def _quote_file(self, root: Path, underlying: str, day: date, expiry: date) -> Path:
        check_name("options", underlying)
        return root / "quotes" / underlying / f"{day:%Y}" / f"{day:%m}" / day.isoformat() / f"{expiry}.parquet"

    def put_quotes(self, con: duckdb.DuckDBPyConnection, underlying: str, *, whole: date | None = None) -> None:
        """Write the table `quotes` (QUOTE_COLUMNS). `whole`: it holds all there is of that day."""
        written = set()
        for day, expiry in con.execute("SELECT DISTINCT CAST(start AS DATE), expiry FROM quotes ORDER BY ALL").fetchall():
            path = self._quote_file(self.root, underlying, day, expiry)
            path.parent.mkdir(parents=True, exist_ok=True)
            part = f"SELECT * FROM quotes WHERE CAST(start AS DATE) = DATE '{day}' AND expiry = DATE '{expiry}'"
            if path.exists() and not whole:
                part += (f" UNION ALL SELECT * FROM read_parquet({quoted(path)}) old WHERE NOT EXISTS (SELECT 1 FROM quotes "
                         'new WHERE new.expiry = old.expiry AND new.strike = old.strike AND new."right" = old."right" '
                         "AND new.start = old.start)")
            temporary = path.with_name(f".{path.name}.{os.getpid()}")
            con.execute(f'COPY (SELECT * FROM ({part}) ORDER BY strike, "right", start) TO {quoted(temporary)} '
                        "(FORMAT parquet, COMPRESSION zstd)")
            os.replace(temporary, path)
            written.add(path)
        if whole:
            for path in self._quote_file(self.root, underlying, whole, whole).parent.glob("*.parquet"):
                if path not in written:
                    path.unlink()

    def quotes(self, instrument: Instrument, day: date, *, as_of: datetime | None = None) -> dict[datetime, Quote]:
        """By the start of the minute; with `as_of` only of minutes that were over by then."""
        assert instrument.expiry
        files = [self._quote_file(root, instrument.underlying, day, instrument.expiry) for root in self.roots]
        path = next((p for p in files if p.exists()), None)
        if not path:
            return {}
        until = aware(as_of, "as_of") if as_of else None
        with self.connect() as con:
            rows = con.execute(f"SELECT epoch(start), bid, ask, bid_end, ask_end FROM read_parquet({quoted(path)}) "
                               'WHERE strike = ? AND "right" = ? AND (? IS NULL OR start + INTERVAL 1 MINUTE <= ?) '
                               "ORDER BY start", [instrument.strike, instrument.right, until, until]).fetchall()
        return {datetime.fromtimestamp(r[0], INDIA): Quote(*r[1:]) for r in rows}

    # --- reading

    def view(self, con: duckdb.DuckDBPyConnection, name: str, files: Sequence[Path],
             sources: Sequence[str] | None = None) -> None:
        """A view of those files' bars, one a minute for each instrument: the first source in the order that has it."""
        if not files:
            columns = (column.rsplit(" ", 1) for column in COLUMNS.split(", "))
            none = ", ".join(f"CAST(NULL AS {kind}) AS {column}" for column, kind in columns)
            con.execute(f"CREATE OR REPLACE TEMP VIEW {name} AS SELECT {none} WHERE false")
            return
        order = "[" + ", ".join(f"'{s}'" for s in self._sources(sources)) + "]"
        paths = ", ".join(map(quoted, files))
        con.execute(f"CREATE OR REPLACE TEMP VIEW {name} AS SELECT * FROM read_parquet([{paths}]) "
                    f"QUALIFY row_number() OVER (PARTITION BY {KEY} ORDER BY list_position({order}, source), "
                    "close, high, low, open, volume) = 1")  # should a file have a bar twice, always the same one

    def read(self, instrument: Instrument, first: date, last: date, *, as_of: datetime | None = None,
             sources: Sequence[str] | None = None) -> Read:
        """The instrument's bars of the days first..last in time order; with `as_of`, only those known by then."""
        files = self.files(instrument.segment, instrument.underlying, first, last, expiry=instrument.expiry,
                           sources=sources)
        where: list[str] = ["TRUE"]
        values: list[Any] = []
        if instrument.segment == "options":
            where.append('strike = ? AND "right" = ?')
            values += [instrument.strike, instrument.right]
        if as_of is not None:
            where.append("start + INTERVAL 1 MINUTE <= ?")
            values.append(aware(as_of, "as_of"))
        with self.connect() as con:
            self.view(con, "bars", files, sources)
            rows = con.execute("SELECT epoch(start), open, high, low, close, volume, oi, source FROM bars "
                               f"WHERE {' AND '.join(where)} ORDER BY start", values).fetchall()
        return Read([Bar(datetime.fromtimestamp(r[0], INDIA), *r[1:]) for r in rows], files)
