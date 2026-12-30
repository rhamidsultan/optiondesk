"""Made-up raw price files, in the shape the owner's files have."""
import gzip
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from optiondesk.prices.quality import basis
from optiondesk.prices.store import COLUMNS, INDIA, Store
from optiondesk.spec import Spec

NOW = datetime(2026, 12, 29, 21, 0, tzinfo=INDIA)


def quiet(_: str) -> None:
    pass


def any_day(**changes: Any) -> Spec:
    """A straddle that is sold whatever the morning looks like."""
    off: dict[str, Any] = {"vix_min": 0.0, "vix_max": 100.0, "vix_jump_pct": 0.0, "max_gap_pct": 0.0}
    return Spec(**(off | {"skip_events": False} | changes))


def raw(path: Path, header: str, rows: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join([header, *rows]) + "\n"
    path.write_bytes(gzip.compress(text.encode(), mtime=0) if path.suffix == ".gz" else text.encode())
    return path


def minutes(day: str, count: int, price: float, volume: str = "65,130") -> list[str]:
    start = datetime.fromisoformat(f"{day} 09:15")
    return [f"{start + timedelta(minutes=i)},{price + i},{price + i + 1.5},{price + i - .95},{price + i + .05}"
            f"{',' + volume if volume else ''}" for i in range(count)]


def fill(store: Store, day: date, *, expiry: date | None = None, segment: str = "index", underlying: str = "NIFTY",
         first: str = "09:15", last: str = "15:29", spot: float = 23_510, strikes: range = range(22_500, 24_550, 50),
         source: str = "truedata", but: str = "TRUE", price: str | None = None, twice: bool = False) -> None:
    """A day of made-up bars, one a minute from `first` to `last`: the index (or future), or with `expiry` every call
    and put of `strikes`. `but` keeps only some (SQL over strike, "right", clock), `price` is the close (SQL)."""
    segment = "options" if expiry else segment
    rights = "(VALUES ('CE'), ('PE')) r(\"right\")"
    contracts = f"range({strikes.start}, {strikes.stop}, {strikes.step}) s(strike), {rights}"
    worth = f"greatest(CASE \"right\" WHEN 'CE' THEN {spot} - strike ELSE strike - {spot} END, 0)"
    close = price or (f"{worth} + 20 + minute(start)" if expiry else f"{spot} + (minute(start) % 7) / 10")
    with store.connect() as con:
        con.execute(f"CREATE TABLE new_bars ({COLUMNS})")
        con.execute(f"""INSERT INTO new_bars
            SELECT {f"DATE '{expiry}', strike, \"right\"" if expiry else "NULL, NULL, NULL"},
                   start AT TIME ZONE 'Asia/Kolkata', c, c + 1, c - 1, c, 65, 130, '{source}'
            FROM (SELECT *, strftime(start, '%H:%M') AS clock, {close} AS c
                  FROM generate_series(TIMESTAMP '{day} {first}', TIMESTAMP '{day} {last}', INTERVAL 1 MINUTE) t(start)
                       {", " + contracts if expiry else ""}) WHERE {but}""")
        if twice:
            con.execute("INSERT INTO new_bars SELECT * FROM new_bars ORDER BY start LIMIT 1")
        store.put(con, segment, underlying)


def report(store: Store, day: date, *, options: int = 9_750, spot: int = 375, expected: tuple[int, int] = (375, 9_750),
           vix: int | None = None, money: int | None = None, empty: list[list[str]] | None = None,
           expiry: date | None = None, issues: list[dict] | None = None, source: str = "zerodha", **more) -> None:
    """A saved report of the quality check: `spot` and `options` prices are there of those `expected`. VIX is complete,
    and the money is as complete as the options, unless said otherwise."""
    minutes = expected[0]
    value = {"underlying": "NIFTY", "date": str(day), "basis": basis(), "trading": True, "expiry": str(expiry or day),
             "issues": issues or [], "coverage": {
                 "spot": {"expected": minutes, "present": spot, "empty": [], "sources": {source: spot}},
                 "vix": {"expected": minutes, "present": minutes if vix is None else vix, "empty": [], "sources": {}},
                 "options": {"expected": expected[1], "present": options, "empty": empty or [],
                             "sources": {source: options} if options else {}},
                 "money": {"expected": expected[1], "present": options if money is None else money}}} | more
    path = store.root / "dq" / "NIFTY" / f"{day}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({k: v for k, v in value.items() if v is not None}))
