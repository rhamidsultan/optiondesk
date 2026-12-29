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

A minute made from seconds: open = first, high = max, low = min, close = last, oi = last; the recorded volume is the
day's total so far, so the minute's is the difference to the last minute that had a second. For a contract first seen
after the open that is not known for its first minute. A minute without any second gets no bar, and the minute in which
the recording itself stops is left out, because its high and low would be those of a few seconds.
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
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import duckdb

from optiondesk import calendar, settings
from optiondesk.prices.store import COLUMNS, INDIA, Bar, Instrument, Store, StoreError, quoted

FORMAT = 1  # raise it when the same raw file should give other bars: everything is imported again
SAMPLES, SEED = 20, 42
UNDERLYING = "NIFTY"  # the others come later (docs/DECISIONS.md, 27 Dec 2026)
_CONTRACT = re.compile(r"(\d+)(CE|PE)\.csv(\.gz)?")
_RECORDED = re.compile(r"(\d{4}-\d\d-\d\d)_(\d+)(CE|PE)\.csv")
_LAST_SECOND = timedelta(seconds=55)  # a minute counts as recorded to its end if the recording went on this far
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
    for expiry in _visible(folder):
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


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.{os.getpid()}")
    temporary.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n")
    os.replace(temporary, path)


def fingerprint(unit: Unit) -> str:
    total = hashlib.sha256(f"format {FORMAT}\n".encode())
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


def _load(con: duckdb.DuckDBPyConnection, unit: Unit) -> None:
    """The unit's bars as the table `bars` (COLUMNS, segment, underlying); a column its files lack stays empty."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE bars ({COLUMNS}, segment VARCHAR, underlying VARCHAR)")
    con.execute('CREATE OR REPLACE TEMP TABLE names (filename VARCHAR, segment VARCHAR, underlying VARCHAR, '
                'expiry DATE, strike INTEGER, "right" VARCHAR)')
    con.executemany("INSERT INTO names VALUES (?, ?, ?, ?, ?, ?)",
                    [(str(p), i.segment, i.underlying, i.expiry, i.strike, i.right) for p, i in unit.files.items()])
    groups: dict[tuple[str, ...], list[Path]] = defaultdict(list)
    for path in unit.files:
        groups[_header(path)].append(path)
    clock = unit.time_column
    for header, paths in groups.items():
        if header[:5] != (clock, *_VALUES[:4]) or len(set(header)) != len(header):
            raise ImportFailed(f"{paths[0]}: unexpected columns {', '.join(header) or '(empty file)'}")
        types = ", ".join(f"'{c}': '{'TIMESTAMP' if c == clock else 'DOUBLE'}'" for c in header)
        values = ", ".join(c if c in header else f"NULL AS {c}" for c in _VALUES)
        rows = (f"SELECT filename, {clock} AS start, {values} FROM read_csv([{', '.join(quoted(p) for p in paths)}], "
                f"header = true, delim = ',', filename = true, columns = {{{types}}}) "
                f"WHERE {clock} >= DATE '{unit.first_day}'")
        con.execute(f"""INSERT INTO bars
            SELECT expiry, strike, "right", start AT TIME ZONE 'Asia/Kolkata', {', '.join(_VALUES)}, '{unit.source}',
                   segment, underlying
            FROM ({_minutes(rows, unit.day) if unit.day else rows}) JOIN names USING (filename)""")


def _opening(day: date) -> time:
    try:
        return calendar.session("NSE", "FO", day).open
    except (LookupError, ValueError) as e:
        raise ImportFailed(f"recorded on {day}: {e}") from e


def _minutes(seconds: str, day: date) -> str:
    """Seconds of one recorded day as minutes (see the top of this file)."""
    stop = f"start + INTERVAL {int(_LAST_SECOND.total_seconds())} SECOND <= (SELECT max(start) FROM seconds)"
    return f"""WITH seconds AS MATERIALIZED (SELECT * FROM ({seconds}) WHERE CAST(start AS DATE) = DATE '{day}'),
        minutes AS (SELECT filename, date_trunc('minute', start) AS start, arg_min(open, start) AS open,
                           max(high) AS high, min(low) AS low, arg_max(close, start) AS close,
                           max(volume) AS total, arg_max(oi, start) AS oi
                    FROM seconds GROUP BY ALL),
        counted AS (SELECT *, CASE WHEN CAST(start AS TIME) = TIME '{_opening(day)}' THEN total
                              ELSE total - lag(total) OVER (PARTITION BY filename ORDER BY start) END AS volume
                    FROM minutes)
        SELECT filename, start, open, high, low, close, volume, oi FROM counted WHERE {stop}"""


def _raw_bars(unit: Unit, path: Path) -> list[Bar]:
    """The same bars worked out with Python's csv module, for the samples."""
    def whole(row: dict[str, str], name: str) -> int | None:
        return round(float(row[name])) if row.get(name) else None

    with _open(path) as f:
        rows = [Bar(datetime.fromisoformat(r[unit.time_column]).replace(tzinfo=INDIA), float(r["open"]),
                    float(r["high"]), float(r["low"]), float(r["close"]), whole(r, "volume"), whole(r, "oi"),
                    unit.source) for r in csv.DictReader(f)]
    rows = [r for r in rows if r.start.date() >= unit.first_day]
    if unit.day is None:
        return rows
    out: list[Bar] = []
    before: int | None = None  # the day's total at the second before
    for r in (r for r in sorted(rows, key=lambda r: r.start) if r.start.date() == unit.day):
        minute, total = r.start.replace(second=0), r.volume
        if out and out[-1].start == minute:
            b = out[-1]
            volume = None if b.volume is None or total is None or before is None else b.volume + total - before
            out[-1] = replace(b, high=max(b.high, r.high), low=min(b.low, r.low), close=r.close, oi=r.oi, volume=volume)
        elif not out:
            out.append(replace(r, start=minute, volume=total if minute.time() == _opening(unit.day) else None))
        else:
            out.append(replace(r, start=minute, volume=None if total is None or before is None else total - before))
        before = total
    return out[:-1]  # the last one may be the minute the recording stopped in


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
        if found != [wanted]:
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


def run(incoming: Path, store: Store, now: datetime, say: Say = print) -> set[date]:
    """Import what is new; the days that changed."""
    log = read_log(store)
    new = [(u, h) for u in units(incoming) if log["units"].get(u.key, {}).get("sha256") != (h := fingerprint(u))]
    say(f"{len(new)} new or changed parts to import")
    share, changed = _share([u for u, _ in new]), set()
    store.root.mkdir(parents=True, exist_ok=True)
    for number, (packed, digest) in enumerate(new, 1):
        with unpacked(packed, store.root) as unit:
            with store.connect() as con:
                try:
                    _load(con, unit)
                    written = []
                    for segment, underlying in unit.places:
                        con.execute("CREATE OR REPLACE TEMP TABLE new_bars AS SELECT * EXCLUDE (segment, underlying) "
                                    "FROM bars WHERE segment = ? AND underlying = ?", [segment, underlying])
                        written += store.put(con, segment, underlying, whole=True)
                except (duckdb.Error, StoreError) as e:
                    raise ImportFailed(f"{unit.key}: {e}") from e
                found = con.execute("SELECT count(*), CAST(min(start) AS DATE), CAST(max(start) AS DATE) FROM bars")
                rows, first, last = found.fetchall()[0]
            compared = compare(store, unit, share[unit.key], random.Random(f"{SEED} {unit.key}"))
        days = {date.fromisoformat(p.parent.name) for p in written}
        changed |= days
        log["units"][unit.key] = {"sha256": digest, "source": unit.source, "files": len(unit.files), "bars": rows,
                                  "first_day": str(first), "last_day": str(last), "samples_compared": compared,
                                  "imported_at": now.isoformat(timespec="seconds")}
        write_json(log_path(store), log)
        say(f"{number}/{len(new)} {unit.key}: {rows:,} bars of {len(unit.files)} files, {first} to {last}")
    return changed
