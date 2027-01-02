"""Bring the owner's stored price files into the bar store (PBIs F-09a, #9, and F-09b, #10; DATA-01, 03, 06).

`incoming` holds copies of the raw files, named as they were saved:

    truedata/underlying/NIFTY_50_1min.csv.gz, INDIA_VIX_1min.csv.gz, NIFTY-I_1min.csv.gz
    truedata/options/NIFTY/<expiry>/<strike><CE|PE>.csv.gz
    options_1min/NIFTY/<expiry>/<strike><CE|PE>.csv            Zerodha's minutes
    spot/NIFTY_minute.csv                                      the index; Zerodha's from settings.zerodha_index_from on
    sec1/<day>.tar.gz or sec1/<day>/                           one-second bars recorded from Zerodha's live stream:
        NIFTY.csv, INDIAVIX.csv, <expiry>_<strike><CE|PE>.csv

They are read in units (a file, one expiry's folder, or one recorded day). A unit whose content was imported before is
skipped, known by its hash in `<store>/imports.json`. In every run SAMPLES bars per kind of file are drawn and looked up
again, reading the raw file with other code; a difference stops the import, and that unit is not marked as imported.

The days a unit is about to change are noted in the log before anything is written, and stay there until `settled` is
called: whoever checks the days learns of them even if this import was stopped half way.

A minute made from seconds (two rows of one second in the order of the file: a late packet adds one): open = first,
high = max, low = min, close = last, oi = the last known. When the exchange's own high of the day (`day_high`) rose in
that minute, the high is at least that: the stream skips trades. The recorded volume is the day's total so far, so the
minute's is the difference to the last minute with a second; where the recording had a hole in between, or the
contract is first seen after the open, it stays empty. The recorder reads the exchange's total, an unsigned
32-bit number, as a signed one: past 2,147,483,647 (busy options on their last day) it is below zero in the file, and
WRAP is added again (#211).

A minute without any second gets no bar. Neither does a minute the recording did not cover, because its open, high and
low would be those of a few seconds: the index moves every second, so a minute counts as covered when NIFTY.csv has a
second in each ten seconds of it. The first minute of a day usually misses its first ten seconds.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import random
import re
import tarfile
import tempfile
import zlib
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

import duckdb

from optiondesk import calendar, settings
from optiondesk.prices.store import BAR, COLUMNS, INDIA, QUOTE_COLUMNS, Bar, Instrument, Store, quoted

FORMAT = 2  # raise it when the same raw file should give other bars: everything is imported again
RECORDED_FORMAT = 3  # 3: with bid and ask (#234); the same for the recorded days alone
WRAP = 2 ** 32
SAMPLES, SEED = 20, 42
DAMAGED = (OSError, EOFError, zlib.error, ValueError)  # what a file that is cut short or not what it says raises
UNDERLYING = "NIFTY"  # the others come later (docs/DECISIONS.md, 27 Dec 2026)
_CONTRACT = re.compile(r"(\d+)(CE|PE)\.csv(\.gz)?")
_RECORDED = re.compile(r"(\d{4}-\d\d-\d\d)_(\d+)(CE|PE)\.csv")
QUOTED = 10  # seconds
TENTHS = 6  # parts of ten seconds in a minute
_VALUES = ("open", "high", "low", "close", "volume", "oi")
TRUEDATA = {"NIFTY_50_1min.csv.gz": Instrument("index", UNDERLYING), "INDIA_VIX_1min.csv.gz":
            Instrument("index", "INDIAVIX"), "NIFTY-I_1min.csv.gz": Instrument("futures", UNDERLYING)}
Say = Callable[[str], None]


class ImportFailed(RuntimeError):
    """A raw file that cannot be used, or bars in the store that differ from their raw file."""


@dataclass(frozen=True)
class Unit:
    key: str  # its name in imports.json
    kind: str  # samples are drawn per kind of file
    source: str
    files: dict[Path, Instrument]
    time_column: str = "timestamp"
    first_day: date = date.min  # rows before it are another source's
    day: date | None = None  # a recorded day, in seconds

    @property
    def places(self) -> list[tuple[str, str]]:
        return sorted({(i.segment, i.underlying) for i in self.files.values()})


def _visible(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if not p.name.startswith(".")) if folder.is_dir() else []


def _expiry_folders(folder: Path, kind: str, source: str, time_column: str) -> Iterator[Unit]:
    found: set[date] = set()
    for expiry in _visible(folder):
        if _day(expiry) in found:
            raise ImportFailed(f"{expiry}: that expiry is there twice")
        found.add(_day(expiry))
        files = {}
        for path in _visible(expiry):
            name = _CONTRACT.fullmatch(path.name)
            if not name:
                raise ImportFailed(f"{path}: not the name of a contract, like 25300CE.csv")
            files[path] = Instrument("options", folder.name, _day(expiry), int(name[1]), name[2])
        if files:
            yield Unit(f"{kind}/{expiry.name}", kind, source, files, time_column)


def _day(path: Path) -> date:
    try:
        return date.fromisoformat(path.name[:10])
    except ValueError as e:
        raise ImportFailed(f"{path}: its name does not start with a day") from e


def truedata_units(incoming: Path) -> Iterator[Unit]:
    for name, instrument in TRUEDATA.items():
        path = incoming / "truedata" / "underlying" / name
        if path.exists():
            yield Unit(f"truedata/{name}", f"truedata/{name}", "truedata", {path: instrument})
    yield from _expiry_folders(incoming / "truedata" / "options" / UNDERLYING, "truedata/options", "truedata",
                               "timestamp")


def zerodha_units(incoming: Path) -> Iterator[Unit]:
    path = incoming / "spot" / f"{UNDERLYING}_minute.csv"
    if path.exists():
        yield Unit("zerodha/index", "zerodha/index", "zerodha", {path: Instrument("index", UNDERLYING)}, "datetime",
                   settings.prices().zerodha_index_from)
    yield from _expiry_folders(incoming / "options_1min" / UNDERLYING, "zerodha/options", "zerodha", "time")


def recorded_units(incoming: Path) -> Iterator[Unit]:
    """One unit for each recorded day: `files` holds the packed file or the folder until `unpacked` opens it."""
    days: dict[date, Path] = {}
    for path in _visible(incoming / "sec1"):
        if path.is_dir() or path.name.endswith(".tar.gz"):
            if _day(path) in days:
                raise ImportFailed(f"{path}: that day is there twice")
            days[_day(path)] = path
        elif not path.name.endswith(".sha256sums"):
            raise ImportFailed(f"{path}: not a recorded day")
    for day, path in days.items():
        yield Unit(f"from_1s/{day}", "from_1s", "from_1s", {path: Instrument("index", UNDERLYING)}, "time", day=day)


def units(incoming: Path) -> list[Unit]:
    return [*truedata_units(incoming), *zerodha_units(incoming), *recorded_units(incoming)]


@contextmanager
def unpacked(unit: Unit, scratch: Path) -> Iterator[Unit]:
    """The unit with its real files; a packed day is opened in a folder that is removed again."""
    if unit.day is None:
        yield unit
        return
    (packed,) = unit.files
    with tempfile.TemporaryDirectory(prefix=".unpack-", dir=scratch) as folder:
        where = packed
        if packed.is_file():
            try:
                with tarfile.open(packed) as tar:
                    tar.extractall(folder, filter="data")
            except (tarfile.TarError, OSError, EOFError) as e:
                raise ImportFailed(f"{packed}: cannot be unpacked: {e}") from e
            where = Path(folder) / str(unit.day)
        files = {}
        for path in _visible(where):
            name = _RECORDED.fullmatch(path.name)
            if name:
                files[path] = Instrument("options", UNDERLYING, _day(path), int(name[2]), name[3])
            elif path.name in ("NIFTY.csv", "INDIAVIX.csv"):
                files[path] = Instrument("index", path.stem)
            else:
                raise ImportFailed(f"{path}: not the name of a recorded instrument")
        if not files:
            raise ImportFailed(f"{packed}: holds no prices of {unit.day}")
        yield replace(unit, files=files)


# --- the log

def log_path(store: Store) -> Path:
    return store.root / "imports.json"


def read_log(store: Store) -> dict[str, Any]:
    path = log_path(store)
    if not path.exists():
        return {"units": {}}
    out: dict[str, Any] = json.loads(path.read_text())
    return out


def settled(store: Store) -> None:
    """The days that changed have been looked at."""
    log = read_log(store)
    if log.pop("to_check", None) is not None:
        write_json(log_path(store), log)


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    temporary.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n")
    os.replace(temporary, path)


def fingerprint(unit: Unit) -> str:
    total = hashlib.sha256(f"format {FORMAT}\n".encode())
    if unit.day:
        total.update(f"recorded {RECORDED_FORMAT}\n".encode())
    for top in unit.files:
        for path in _visible(top) if top.is_dir() else [top]:
            with path.open("rb") as f:
                total.update(f"{path.name} {hashlib.file_digest(f, 'sha256').hexdigest()}\n".encode())
    return total.hexdigest()


# --- reading raw files

def _open(path: Path) -> Any:
    return gzip.open(path, "rt", newline="") if path.suffix == ".gz" else path.open(newline="")


def _header(path: Path) -> tuple[str, ...]:
    with _open(path) as f:
        return tuple(next(csv.reader(f), []))


def load(con: duckdb.DuckDBPyConnection, unit: Unit) -> None:
    """The unit's bars as the table `bars` (COLUMNS, segment, underlying); a column its files lack stays empty."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE bars ({COLUMNS}, segment VARCHAR, underlying VARCHAR)")
    con.execute(f"CREATE OR REPLACE TEMP TABLE quotes ({QUOTE_COLUMNS})")
    con.execute('CREATE OR REPLACE TEMP TABLE names (filename VARCHAR, segment VARCHAR, underlying VARCHAR, '
                'expiry DATE, strike INTEGER, "right" VARCHAR)')
    con.executemany("INSERT INTO names VALUES (?, ?, ?, ?, ?, ?)",
                    [(str(p), i.segment, i.underlying, i.expiry, i.strike, i.right) for p, i in unit.files.items()])
    groups: dict[tuple[str, ...], list[Path]] = defaultdict(list)
    for path in unit.files:
        groups[_header(path)].append(path)
    clock = unit.time_column
    if unit.day:
        con.execute("SET preserve_insertion_order = true")  # two rows of one second count in the order of the file
        con.execute(f"CREATE OR REPLACE TEMP TABLE beats AS SELECT DISTINCT date_trunc('minute', start) AS m, "
                    f"second(start) // 10 AS tenth FROM (SELECT CAST({clock} AS TIMESTAMP) AS start FROM read_csv("
                    f"{quoted(_index_file(unit))}, header = true, delim = ',', all_varchar = true)) "
                    f"WHERE CAST(start AS DATE) = DATE '{unit.day}'")
    for header, paths in groups.items():
        if header[:5] != (clock, *_VALUES[:4]) or len(set(header)) != len(header):
            raise ImportFailed(f"{paths[0]}: unexpected columns {', '.join(header) or '(empty file)'}")
        types = ", ".join(f"'{c}': '{'TIMESTAMP' if c == clock else 'DOUBLE'}'" for c in header)
        wanted = (*_VALUES, "day_high") if unit.day else _VALUES
        values = ", ".join(c if c in header else f"NULL AS {c}" for c in wanted)
        row = ", row_number() OVER () AS place" if unit.day else ""
        rows = (f"SELECT filename, {clock} AS start, {values}{row} "
                f"FROM read_csv([{', '.join(quoted(p) for p in paths)}], header = true, "
                f"delim = ',', filename = true, columns = {{{types}}}) "
                f"WHERE {clock} >= DATE '{unit.first_day}'")
        con.execute(f"""INSERT INTO bars
            SELECT expiry, strike, "right", start AT TIME ZONE 'Asia/Kolkata', {', '.join(_VALUES)}, '{unit.source}',
                   segment, underlying
            FROM ({_minutes(rows, unit) if unit.day else rows}) JOIN names USING (filename)""")
        if unit.day and {"bid", "ask"} <= set(header):
            con.execute(_quotes(rows.replace(values, "bid, ask"), unit.day))
    empty = con.execute("SELECT count(*), min(start) FROM bars WHERE NOT isfinite(open + high + low + close) "
                        "OR open + high + low + close IS NULL").fetchall()[0]
    if empty[0]:
        raise ImportFailed(f"{unit.key}: {empty[0]} bars without a price, the first at {empty[1]:%Y-%m-%d %H:%M}")


def _opening(day: date) -> time:
    try:
        return calendar.session("NSE", "FO", day).open
    except (LookupError, ValueError) as e:
        raise ImportFailed(f"recorded on {day}: {e}") from e


def _index_file(unit: Unit) -> Path:
    for path, instrument in unit.files.items():
        if instrument == Instrument("index", UNDERLYING):
            return path
    raise ImportFailed(f"{unit.key}: there is no {UNDERLYING}.csv, so nothing says which minutes were recorded")


def _minutes(seconds: str, unit: Unit) -> str:
    """Seconds of one recorded day as minutes (see the top of this file)."""
    assert unit.day
    return f"""WITH seconds AS MATERIALIZED (
            SELECT *, CASE WHEN day_high > lag(day_high) OVER (PARTITION BY filename ORDER BY start, place)
                           THEN day_high END AS new_high
            FROM ({seconds}) WHERE CAST(start AS DATE) = DATE '{unit.day}'),
        clock AS (SELECT m, count(tenth) = {TENTHS} AS whole, coalesce(bool_or(tenth = {TENTHS - 1}), false) AS ends
                  FROM (SELECT unnest(generate_series(min(m), max(m), INTERVAL 1 MINUTE)) AS m FROM beats)
                  LEFT JOIN beats USING (m) GROUP BY m),
        holes AS (SELECT *, count(*) FILTER (NOT whole) OVER (ORDER BY m) AS so_far FROM clock),
        minutes AS (SELECT filename, date_trunc('minute', start) AS m, arg_min(open, (start, place)) AS open,
                           greatest(max(high), max(new_high)) AS high, min(low) AS low,
                           arg_max(close, (start, place)) AS close,
                           max(CASE WHEN volume < 0 THEN volume + {WRAP} ELSE volume END) AS total,
                           arg_max(oi, (start, place)) AS oi
                    FROM seconds GROUP BY ALL),
        counted AS (SELECT *, CASE
                        WHEN CAST(m AS TIME) = TIME '{_opening(unit.day)}' THEN total
                        WHEN lag(ends) OVER w AND lag(so_far) OVER w = so_far - CAST(NOT whole AS INTEGER)
                            THEN total - lag(total) OVER w END AS volume
                    FROM minutes JOIN holes USING (m) WINDOW w AS (PARTITION BY filename ORDER BY m))
        SELECT filename, m AS start, open, high, low, close, volume, oi FROM counted WHERE whole"""


def _quotes(seconds: str, day: date) -> str:
    """Of each option and minute the first bid and ask of its first ten seconds, and the last of its last ten."""
    return f"""INSERT INTO quotes
        SELECT expiry, strike, "right", date_trunc('minute', start) AT TIME ZONE 'Asia/Kolkata' AS m,
               arg_min(bid, (start, place)) FILTER (second(start) < {QUOTED}),
               arg_min(ask, (start, place)) FILTER (second(start) < {QUOTED}),
               arg_max(bid, (start, place)) FILTER (second(start) >= {60 - QUOTED}),
               arg_max(ask, (start, place)) FILTER (second(start) >= {60 - QUOTED})
        FROM ({seconds}) JOIN names USING (filename)
        WHERE segment = 'options' AND CAST(start AS DATE) = DATE '{day}' AND bid > 0 AND ask > bid AND isfinite(ask)
        GROUP BY ALL
        HAVING bool_or(second(start) < {QUOTED} OR second(start) >= {60 - QUOTED})"""


def _whole(text: str | None) -> int | None:
    return round(float(text)) if text else None


def _total(text: str | None) -> int | None:
    number = _whole(text)
    return number + WRAP if number is not None and number < 0 else number


def _raw_bars(unit: Unit, path: Path) -> list[Bar]:
    """The same bars worked out with Python's csv module, for the samples."""
    try:
        volume = _total if unit.day else _whole
        with _open(path) as f:
            rows = [(Bar(datetime.fromisoformat(r[unit.time_column]).replace(tzinfo=INDIA), float(r["open"]),
                         float(r["high"]), float(r["low"]), float(r["close"]), volume(r.get("volume")),
                         _whole(r.get("oi")), unit.source), float(r.get("day_high") or 0)) for r in csv.DictReader(f)]
    except DAMAGED as e:
        raise ImportFailed(f"{path}: {e}") from e
    if unit.day is None:
        return [bar for bar, _ in rows if bar.start.date() >= unit.first_day]
    return _recorded_bars(unit, sorted((r for r in rows if r[0].start.date() == unit.day), key=lambda r: r[0].start))


def _recorded_bars(unit: Unit, seconds: list[tuple[Bar, float]]) -> list[Bar]:
    assert unit.day
    heard: dict[datetime, set[int]] = defaultdict(set)
    with _open(_index_file(unit)) as f:
        for r in csv.DictReader(f):
            at = datetime.fromisoformat(r[unit.time_column]).replace(tzinfo=INDIA)
            heard[at.replace(second=0)].add(at.second // 10)

    def covered(minute: datetime) -> bool:
        return len(heard.get(minute, ())) == TENTHS

    minutes: dict[datetime, list[tuple[Bar, float]]] = defaultdict(list)
    top = 0.0
    for bar, day_high in seconds:
        rose = day_high if top and day_high > top else 0.0
        top = day_high or top
        minutes[bar.start.replace(second=0)].append((bar, rose))
    out: list[Bar] = []
    before: tuple[datetime, int | None] | None = None
    for minute, parts in minutes.items():
        bars = [b for b, _ in parts]
        total = max((b.volume for b in bars if b.volume is not None), default=None)
        volume = None
        if minute.time() == _opening(unit.day):
            volume = total
        elif before and total is not None and before[1] is not None and TENTHS - 1 in heard.get(before[0], ()):
            between = [before[0] + BAR * n for n in range(1, int((minute - before[0]) / BAR))]
            volume = total - before[1] if all(map(covered, between)) else None
        before = minute, total
        if covered(minute):
            out.append(Bar(minute, bars[0].open, max(*(b.high for b in bars), *(rose for _, rose in parts)),
                           min(b.low for b in bars), bars[-1].close, volume,
                           next((b.oi for b in reversed(bars) if b.oi is not None), None), unit.source))
    return out


def compare(store: Store, unit: Unit, count: int, draw: random.Random) -> int:
    """Look up `count` bars drawn from the raw files; the number compared (fewer only if hardly a file has bars)."""
    raw: dict[Path, list[Bar]] = {}
    files, done = list(unit.files), 0
    for _ in range(20 * count):
        if done == count:
            break
        path = draw.choice(files)
        if path not in raw:
            raw[path] = _raw_bars(unit, path)
        if not raw[path]:
            continue
        wanted = draw.choice(raw[path])
        day = wanted.start.date()
        stored = store.read(unit.files[path], day, day, sources=[unit.source]).bars
        found = [b for b in stored if b.start == wanted.start]
        if not found or not set(found) <= {b for b in raw[path] if b.start == wanted.start}:  # twice is F-10's matter
            raise ImportFailed(f"{path}: the file has {wanted}, the store {found or 'nothing'}")
        done += 1
    return done


def _share(all_units: Sequence[Unit]) -> dict[str, int]:
    """SAMPLES per kind of file, spread over its units; the units are drawn first, so a run is repeatable."""
    draw, out = random.Random(SEED), dict.fromkeys((u.key for u in all_units), 0)
    kinds: dict[str, list[str]] = defaultdict(list)
    for u in all_units:
        kinds[u.kind].append(u.key)
    for keys in kinds.values():
        for key in draw.choices(keys, k=SAMPLES):
            out[key] += 1
    return out


def _forget(store: Store, unit: Unit, written: Sequence[Path]) -> set[date]:
    """Remove the files of days (or, for a recorded day, of expiries) that the unit's raw files no longer have; those
    days."""
    gone: set[Path] = set()
    if unit.day:
        for segment, underlying in (("index", UNDERLYING), ("index", "INDIAVIX"), ("options", UNDERLYING)):
            gone |= set(store.folder(segment, underlying, unit.day).glob(f"*{unit.source}.parquet"))
    else:
        first = next(iter(unit.files.values()))
        name = f"{f'{first.expiry}.' if first.expiry else ''}{unit.source}.parquet"
        gone = set(store.folder(first.segment, first.underlying).glob(f"*/*/*/{name}"))
    gone -= set(written)
    for path in gone:
        path.unlink()
    return {date.fromisoformat(p.parent.name) for p in gone}


def run(incoming: Path, store: Store, now: datetime, say: Say = print) -> set[date]:
    """Import what is new; every day that changed since `settled` was last called."""
    log = read_log(store)
    new = [(u, h) for u in units(incoming) if log["units"].get(u.key, {}).get("sha256") != (h := fingerprint(u))]
    say(f"{len(new)} new or changed parts to import")
    share, changed = _share([u for u, _ in new]), {date.fromisoformat(d) for d in log.get("to_check", [])}

    def note(days: set[date]) -> None:
        nonlocal changed
        changed |= days
        log["to_check"] = sorted(map(str, changed))
        write_json(log_path(store), log)

    store.root.mkdir(parents=True, exist_ok=True)
    for number, (packed, digest) in enumerate(new, 1):
        with unpacked(packed, store.root) as unit:
            with store.connect() as con:
                try:
                    load(con, unit)
                    note({d for (d,) in con.execute("SELECT DISTINCT CAST(start AS DATE) FROM bars").fetchall()})
                    written = []
                    for segment, underlying in unit.places:
                        con.execute("CREATE OR REPLACE TEMP TABLE new_bars AS SELECT * EXCLUDE (segment, underlying) "
                                    "FROM bars WHERE segment = ? AND underlying = ?", [segment, underlying])
                        written += store.put(con, segment, underlying, whole=True)
                    if unit.day:
                        store.put_quotes(con, UNDERLYING, whole=unit.day)
                except (duckdb.Error, *DAMAGED) as e:
                    raise ImportFailed(f"{unit.key}: {e}") from e
                found = con.execute("SELECT count(*), CAST(min(start) AS DATE), CAST(max(start) AS DATE) FROM bars")
                rows, first, last = found.fetchall()[0]
            note(_forget(store, unit, written))
            compared = compare(store, unit, share[unit.key], random.Random(f"{SEED} {unit.key}"))
        log["units"][unit.key] = {"sha256": digest, "source": unit.source, "files": len(unit.files), "bars": rows,
                                  "first_day": str(first), "last_day": str(last), "samples_compared": compared,
                                  "imported_at": now.isoformat(timespec="seconds")}
        write_json(log_path(store), log)
        say(f"{number}/{len(new)} {unit.key}: {rows:,} bars of {len(unit.files)} files, {first} to {last}")
    return changed
