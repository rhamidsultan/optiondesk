"""Bring the owner's stored price files into the bar store (PBI F-09a, #9; DATA-01, 03).

`incoming` holds copies of the raw files, named as they were saved:

    truedata/underlying/NIFTY_50_1min.csv.gz, INDIA_VIX_1min.csv.gz, NIFTY-I_1min.csv.gz
    truedata/options/NIFTY/<expiry>/<strike><CE|PE>.csv.gz

They are read in units (a file, or one expiry's folder). A unit whose content was imported before is skipped, known by
its hash in `<store>/imports.json`. After each unit SAMPLES bars per kind of file are drawn and looked up again, reading
the raw file with other code; a difference stops the import, and that unit is not marked as imported.

The days a unit is about to change are noted in the log before anything is written, and stay there until `settled` is
called: whoever checks the days learns of them even if this import was stopped half way.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import os
import random
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import duckdb

from optiondesk.prices.store import COLUMNS, INDIA, Bar, Instrument, Store, StoreError, quoted

FORMAT = 1  # raise it when the same raw file should give other bars: everything is imported again
SAMPLES, SEED = 20, 42
UNDERLYING = "NIFTY"  # the others come later (docs/DECISIONS.md, 27 Dec 2026)
_CONTRACT = re.compile(r"(\d+)(CE|PE)\.csv(\.gz)?")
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

    @property
    def place(self) -> tuple[str, str]:
        first = next(iter(self.files.values()))
        return first.segment, first.underlying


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


def units(incoming: Path) -> list[Unit]:
    return list(truedata_units(incoming))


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
    for path in unit.files:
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
    """The unit's rows as the table `new_bars`; a column its files lack (volume, oi) stays empty."""
    con.execute(f"CREATE OR REPLACE TEMP TABLE new_bars ({COLUMNS})")
    con.execute("CREATE OR REPLACE TEMP TABLE names (filename VARCHAR, expiry DATE, strike INTEGER, \"right\" VARCHAR)")
    con.executemany("INSERT INTO names VALUES (?, ?, ?, ?)",
                    [(str(p), i.expiry, i.strike, i.right) for p, i in unit.files.items()])
    groups: dict[tuple[str, ...], list[Path]] = defaultdict(list)
    for path in unit.files:
        groups[_header(path)].append(path)
    for header, paths in groups.items():
        if header[:5] != (unit.time_column, *_VALUES[:4]) or len(set(header)) != len(header):
            raise ImportFailed(f"{paths[0]}: unexpected columns {', '.join(header) or '(empty file)'}")
        types = ", ".join(f"'{c}': '{'TIMESTAMP' if c == unit.time_column else 'DOUBLE'}'" for c in header)
        values = ", ".join(c if c in header else f"NULL AS {c}" for c in _VALUES)
        con.execute(f"""INSERT INTO new_bars
            SELECT expiry, strike, "right", {unit.time_column} AT TIME ZONE 'Asia/Kolkata', {values}, '{unit.source}'
            FROM read_csv([{', '.join(quoted(p) for p in paths)}], header = true, delim = ',', filename = true,
                          columns = {{{types}}}) JOIN names USING (filename)""")
    empty = con.execute("SELECT count(*), min(start) FROM new_bars WHERE NOT isfinite(open + high + low + close) "
                        "OR open + high + low + close IS NULL").fetchall()[0]
    if empty[0]:
        raise ImportFailed(f"{unit.key}: {empty[0]} bars without a price, the first at {empty[1]:%Y-%m-%d %H:%M}")


def _raw_bars(unit: Unit, path: Path) -> list[Bar]:
    """The same rows read with Python's csv module, for the samples."""
    def whole(row: dict[str, str], name: str) -> int | None:
        return round(float(row[name])) if row.get(name) else None

    try:
        with _open(path) as f:
            return [Bar(datetime.fromisoformat(r[unit.time_column]).replace(tzinfo=INDIA), float(r["open"]),
                        float(r["high"]), float(r["low"]), float(r["close"]), whole(r, "volume"), whole(r, "oi"),
                        unit.source) for r in csv.DictReader(f)]
    except ValueError as e:
        raise ImportFailed(f"{path}: {e}") from e


def compare(store: Store, unit: Unit, count: int, draw: random.Random) -> int:
    """Look up `count` bars drawn from the raw files; the number compared."""
    done = 0
    for path, times in sorted(Counter(draw.choices(list(unit.files), k=count)).items()):
        bars, instrument = _raw_bars(unit, path), unit.files[path]
        for wanted in draw.choices(bars, k=times) if bars else []:
            day = wanted.start.date()
            stored = store.read(instrument, day, day, sources=[unit.source]).bars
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


def _forget(store: Store, unit: Unit, written: Sequence[Path]) -> set[date]:
    """Remove the files of days that the unit's raw files no longer have; those days."""
    segment, underlying = unit.place
    first = next(iter(unit.files.values()))
    name = f"{f'{first.expiry}.' if first.expiry else ''}{unit.source}.parquet"
    gone = set(store.folder(segment, underlying).glob(f"*/*/*/{name}")) - set(written)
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
    for number, (unit, digest) in enumerate(new, 1):
        with store.connect() as con:
            try:
                _load(con, unit)
                note({d for (d,) in con.execute("SELECT DISTINCT CAST(start AS DATE) FROM new_bars").fetchall()})
                written = store.put(con, *unit.place, whole=True)
            except (duckdb.Error, StoreError) as e:
                raise ImportFailed(f"{unit.key}: {e}") from e
            found = con.execute("SELECT count(*), CAST(min(start) AS DATE), CAST(max(start) AS DATE) FROM new_bars")
            rows, first, last = found.fetchall()[0]
        note(_forget(store, unit, written))
        compared = compare(store, unit, share[unit.key], random.Random(f"{SEED} {unit.key}"))
        log["units"][unit.key] = {"sha256": digest, "source": unit.source, "files": len(unit.files), "bars": rows,
                                  "first_day": str(first), "last_day": str(last), "samples_compared": compared,
                                  "imported_at": now.isoformat(timespec="seconds")}
        write_json(log_path(store), log)
        say(f"{number}/{len(new)} {unit.key}: {rows:,} bars of {len(unit.files)} files, {first} to {last}")
    return changed
