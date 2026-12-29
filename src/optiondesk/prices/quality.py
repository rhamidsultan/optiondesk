"""Check one day's stored bars, telling market events apart from faults (PBI F-10, #11; DATA-08).

    report = Checker(store).day("NIFTY", date(2026, 12, 29))      # a dict; save() writes dq/NIFTY/2026-12-29.json

Every issue has day, instrument, kind, label, count and an example time. The label is `market_event` where the market
itself explains it (pre-open price, closing auction, a halt in market_events.csv, the last trade stamped at the close,
the index's closing value) and `fault` otherwise. The report also says how many of the expected prices are there; F-11
turns that into complete, thin or missing:

- the index: one bar for each minute of its session;
- the options: for each minute, the calls and puts at the money and `dq_strikes` strikes on each side, of the nearest
  expiry, until that contract stops. The money is the index's last close, at that minute or before, rounded to the
  strike step. A contract counts from its first trade of the day, but minutes before the day's first trade of any
  contract count for all (the recording began late); one that never traded counts as missing all day.

An option is `below_intrinsic` when even its highest price in a minute is more than `dq_intrinsic_tol` under the least
it was worth in that minute: by the index's low (calls) or high (puts), and by the forward that the pair at the money
implies, because before expiry a put in the money is worth less than strike minus index.

The strikes come from the strike step, not from a list of the contracts that existed: that list is F-07, not built yet.
The same bars, rules and settings always give the same bytes.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import duckdb

from optiondesk import calendar as trading_calendar
from optiondesk import rules, settings
from optiondesk.calendar import Calendar, Session, Window
from optiondesk.contracts import atm_strike_step
from optiondesk.expiries import expiries
from optiondesk.prices.importer import Say, write_json
from optiondesk.prices.store import BAR, INDIA, Instrument, Store, quoted
from optiondesk.reference import DATA, TableError, load_table
from optiondesk.rules import RuleMissing, Rules
from optiondesk.settings import Prices

FORMAT = 1  # raise it when the same bars should give another report
FAULT, EVENT = "fault", "market_event"
VIX = "INDIAVIX"
HORIZON = 45  # days in which the next expiry must fall, weekly or not
Report = dict[str, Any]


def load_events(path: Path) -> dict[tuple[str, date], list[tuple[time, time, str]]]:
    """Halts and other times at which the exchange itself had no prices: from `start` up to, not including, `end`."""
    out: dict[tuple[str, date], list[tuple[time, time, str]]] = {}
    for r in load_table(path, ("date",)):
        where = f"{path.name}: {r['exchange']} {r['date']}"
        try:
            start, end = (rules.PARSERS["time"](r[c]) for c in ("start", "end"))
        except ValueError as e:
            raise TableError(f"{where}: {e}") from e
        if not isinstance(start, time) or not isinstance(end, time) or start >= end or not r["kind"]:
            raise TableError(f"{where}: an event needs a kind, a start and a later end")
        out.setdefault((r["exchange"], r["date"]), []).append((start, end, r["kind"]))
    return out


def report_path(store: Store, underlying: str, day: date) -> Path:
    return store.root / "dq" / underlying / f"{day}.json"


def basis(folder: Path = DATA) -> str:
    """Names the rules, settings and check a report was made with, so an older report is seen and made again."""
    total = hashlib.sha256(f"check {FORMAT}".encode())
    for path in [*sorted(folder.glob("calendar/*.csv")), *sorted(folder.glob("rules/*.csv")), settings.FILE]:
        if path.name != "charges.csv":  # costs do not change what is a fault
            total.update(path.name.encode() + path.read_bytes())
    return total.hexdigest()[:16]


def _minutes(windows: tuple[Window, ...], day: date, until: time | None = None) -> list[datetime]:
    out = []
    for start, end in windows:
        at, stop = datetime.combine(day, start, INDIA), datetime.combine(day, min(end, until or end), INDIA)
        while at < stop:
            out.append(at)
            at += BAR
    return out


def _ranges(minutes: list[datetime], all_minutes: list[datetime]) -> list[list[str]]:
    """Runs of minutes that follow each other in the session, as first and last minute."""
    place = {m: i for i, m in enumerate(all_minutes)}
    runs: list[list[datetime]] = []
    for m in sorted(minutes):
        if runs and place[m] == place[runs[-1][-1]] + 1:
            runs[-1][1:] = [m]
        else:
            runs.append([m, m])
    return [[f"{a:%H:%M}", f"{b:%H:%M}"] for a, b in runs]


class Checker:
    def __init__(self, store: Store, *, table: Rules | None = None, days: Calendar | None = None,
                 chosen: Prices | None = None, events: Path | None = None) -> None:
        self.store = store
        self.table, self.days = table or rules.current(), days or trading_calendar.current()
        self.settings = chosen or settings.prices()
        self.events = load_events(events or DATA / "calendar" / "market_events.csv")
        self.basis = basis()

    def save(self, underlying: str, day: date) -> Path:
        path = report_path(self.store, underlying, day)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, self.day(underlying, day))
        return path

    def day(self, underlying: str, day: date) -> Report:
        with self.store.connect() as con:
            return _Day(self, con, underlying, day).report()


def stored_days(store: Store, underlying: str) -> list[date]:
    return sorted({d for segment, name in (("index", underlying), ("index", VIX), ("futures", underlying),
                                           ("options", underlying)) for d in store.days(segment, name)})


def check(checker: Checker, underlying: str, changed: set[date], say: Say = print) -> list[date]:
    """Make the reports that are not there, were made with other rules, or are of days that changed. Trading days
    without any price, between the first and the last stored day, get a report too. The days checked, in order."""
    stored = stored_days(checker.store, underlying)
    if not stored:
        return []
    wanted, day = set(stored), stored[0]
    while day <= stored[-1]:
        exchange = str(checker.table.get("index_exchange", underlying, on=day))
        if checker.days.is_trading(exchange, day):
            wanted.add(day)
        day += timedelta(days=1)
    todo = [d for d in sorted(wanted) if d in changed or not _current(checker, underlying, d)]
    for number, d in enumerate(todo, 1):
        checker.save(underlying, d)
        if number % 50 == 0 or number == len(todo):
            say(f"checked {number} of {len(todo)} days, up to {d}")
    return todo


def _current(checker: Checker, underlying: str, day: date) -> bool:
    try:
        return bool(json.loads(report_path(checker.store, underlying, day).read_text())["basis"] == checker.basis)
    except (OSError, ValueError, KeyError, TypeError):
        return False


class _Day:
    def __init__(self, checker: Checker, con: duckdb.DuckDBPyConnection, underlying: str, day: date) -> None:
        self.c, self.con, self.underlying, self.day = checker, con, underlying, day
        self.issues: list[dict[str, Any]] = []
        self.exchange = str(checker.table.get("index_exchange", underlying, on=day))
        self.halts = checker.events.get((self.exchange, day), [])

    # --- small helpers

    def ask(self, sql: str, values: list[Any] | None = None) -> list[tuple[Any, ...]]:
        return self.con.execute(sql, values or []).fetchall()

    def minutes_table(self, name: str, minutes: list[datetime]) -> None:
        self.con.execute(f"CREATE OR REPLACE TEMP TABLE {name} (m TIMESTAMPTZ)")
        if minutes:
            self.con.execute(f"INSERT INTO {name} SELECT unnest(?::TIMESTAMPTZ[])", [minutes])

    def halted(self, moment: datetime) -> bool:
        return any(start <= moment.time() < end for start, end, _ in self.halts)

    def add(self, instrument: str, kind: str, label: str, count: int, example: datetime) -> None:
        self.issues.append({"date": str(self.day), "instrument": instrument, "kind": kind, "label": label,
                            "count": count, "example": f"{example.astimezone(INDIA):%Y-%m-%d %H:%M}"})

    def missing(self, instrument: str, found: list[datetime]) -> None:
        for label, times in ((EVENT, [m for m in found if self.halted(m)]),
                             (FAULT, [m for m in found if not self.halted(m)])):
            if times:
                self.add(instrument, "missing", label, len(times), min(times))

    # --- the report

    def report(self) -> Report:
        out: Report = {"underlying": self.underlying, "date": str(self.day), "basis": self.c.basis}
        try:
            if not self.c.days.is_trading(self.exchange, self.day):
                self.closed_day()
                return out | {"trading": False, "issues": self.issues}
            cm = self.c.days.session(self.exchange, "CM", self.day)
            fo = self.c.days.session(self.exchange, "FO", self.day)
            expiry = expiries(self.underlying, on=self.day, horizon_days=self.horizon(), table=self.c.table,
                              days=self.c.days)[0].date
            stop = self.c.days.contract_close(self.exchange, expiry, self.day)
            step = atm_strike_step(self.underlying, on=self.day, table=self.c.table)
        except RuleMissing as e:
            return out | {"trading": True, "unknown": str(e), "issues": []}
        self.load(expiry)
        spot = self.index(Instrument("index", self.underlying), cm)
        self.index(Instrument("index", VIX), cm, check_flat=False)
        self.future(cm, fo, stop if self.monthly(expiry) and expiry == self.day else fo.close)
        options = self.options(expiry, step, _minutes(fo.windows, self.day, stop),
                               _minutes(cm.windows, self.day)[0])
        self.every_option(cm, fo)
        self.duplicates()
        self.issues.sort(key=lambda i: (i["instrument"], i["kind"], i["label"]))
        return out | {"trading": True, "expiry": str(expiry), "coverage": {"spot": spot, "options": options},
                      "issues": self.issues}

    def horizon(self) -> int:
        return min(HORIZON, (self.c.days.covered(self.exchange)[1] - self.day).days)

    def monthly(self, expiry: date) -> bool:
        return any(e.date == expiry and e.kind == "monthly" for e in expiries(
            self.underlying, on=expiry, horizon_days=0, table=self.c.table, days=self.c.days))

    def load(self, expiry: date) -> None:
        def files(segment: str, underlying: str, **more: Any) -> list[Path]:
            return self.c.store.files(segment, underlying, self.day, self.day, **more)

        view = self.c.store.view
        view(self.con, "index_bars", files("index", self.underlying))
        view(self.con, "vix_bars", files("index", VIX))
        view(self.con, "future_bars", files("futures", self.underlying))
        view(self.con, "near_bars", files("options", self.underlying, expiry=expiry))
        view(self.con, "option_bars", files("options", self.underlying))
        self.files = {"index": files("index", self.underlying), "vix": files("index", VIX),
                      "futures": files("futures", self.underlying), "options": files("options", self.underlying)}

    def closed_day(self) -> None:
        for segment, name in (("index", self.underlying), ("index", VIX), ("futures", self.underlying),
                              ("options", self.underlying)):
            self.c.store.view(self.con, "found", self.c.store.files(segment, name, self.day, self.day))
            count, first = self.ask("SELECT count(*), min(start) FROM found")[0]
            if count:
                self.add(f"{name} {segment}", "closed_day", FAULT, count, first)

    # --- index and future

    def index(self, instrument: Instrument, cm: Session, check_flat: bool = True) -> Report:
        name, view = str(instrument), "index_bars" if check_flat else "vix_bars"
        minutes = _minutes(cm.windows, self.day)
        self.minutes_table("wanted", minutes)
        absent = [m for (m,) in self.ask(f"SELECT m FROM wanted ANTI JOIN {view} b ON b.start = m ORDER BY m")]
        self.missing(name, absent)
        self.outside(name, view, cm, cm, cm.close)
        self.prices(name, view)
        if check_flat:
            self.flat(name)
        counted = [m for m in minutes if not self.halted(m)]
        gone = [m for m in absent if not self.halted(m)]
        return {"expected": len(counted), "present": len(counted) - len(gone), "empty": _ranges(gone, minutes),
                "sources": dict(self.ask(f"SELECT source, count(*) FROM {view} SEMI JOIN wanted ON start = m "
                                         "GROUP BY 1 ORDER BY 1"))}

    def flat(self, name: str) -> None:
        """Runs of bars without any move inside the session."""
        for count, first in self.ask(
                "WITH b AS (SELECT start, (open, high, low, close) IS NOT DISTINCT FROM lag((open, high, low, close)) "
                "OVER (ORDER BY start) AS still FROM index_bars SEMI JOIN wanted ON start = m), "
                "r AS (SELECT *, count(*) FILTER (NOT still) OVER (ORDER BY start) AS run FROM b) "
                "SELECT count(*), min(start) FROM r GROUP BY run HAVING count(*) >= ? ORDER BY 2",
                [self.c.settings.dq_flat_minutes]):
            self.add(name, "flat", EVENT if self.halted(first.astimezone(INDIA)) else FAULT, count, first)

    def future(self, cm: Session, fo: Session, stop: time) -> None:
        name = str(Instrument("futures", self.underlying))
        self.minutes_table("wanted", _minutes(fo.windows, self.day, stop))
        self.missing(name, [m for (m,) in self.ask(
            "SELECT m FROM wanted ANTI JOIN future_bars b ON b.start = m ORDER BY m")])
        self.outside(name, "future_bars", cm, fo, stop)
        self.prices(name, "future_bars")

    def explained(self, moment: datetime, cm: Session, own: Session, stop: time) -> bool:
        """A bar outside the session that the market explains."""
        at = moment.astimezone(INDIA).time()
        before_open = cm.pre_open is not None and cm.pre_open <= at < own.open
        auction = cm.auction is not None and own is cm and cm.auction[0] <= at <= cm.auction[1]
        last_trade = at in (stop, *(end for _, end in own.windows))  # stamped with the close itself
        after = moment - datetime.combine(self.day, own.close, INDIA)
        closing_value = own is cm and timedelta(0) <= after <= timedelta(minutes=self.c.settings.dq_closing_minutes)
        return before_open or auction or last_trade or closing_value or self.halted(moment.astimezone(INDIA))

    def outside(self, name: str, view: str, cm: Session, own: Session, stop: time) -> None:
        """Bars that are not in the table `wanted`."""
        out = [m for (m,) in self.ask(f"SELECT start FROM {view} ANTI JOIN wanted ON start = m ORDER BY 1")]
        for label in (EVENT, FAULT):
            times = [m for m in out if self.explained(m, cm, own, stop) == (label == EVENT)]
            if times:
                self.add(name, "outside_session", label, len(times), times[0])

    def prices(self, name: str, view: str) -> None:
        for kind, wrong in (("not_positive", "least(open, high, low, close) <= 0"),
                            ("high_low", "high < greatest(open, close, low) OR low > least(open, close, high)")):
            count, first = self.ask(f"SELECT count(*), min(start) FROM {view} WHERE {wrong}")[0]
            if count:
                self.add(name, kind, FAULT, count, first)

    # --- options

    def options(self, expiry: date, step: int, minutes: list[datetime], opening: datetime) -> Report:
        each = self.c.settings.dq_strikes
        self.minutes_table("wanted", minutes)
        self.con.execute(f"""CREATE OR REPLACE TEMP TABLE near AS
            WITH money AS (SELECT m, s.close AS spot, s.high AS highest, s.low AS lowest, s.start = m AS now,
                                  CAST(floor(s.close / {step} + 0.5) AS INTEGER) * {step} AS atm
                           FROM wanted ASOF JOIN (SELECT * FROM index_bars WHERE start >= ?) s ON s.start <= m),
                 wide AS (SELECT m, spot, highest, lowest, now, atm, atm + n * {step} AS strike, r AS "right"
                          FROM money, range(-{each}, {each} + 1) t(n), (VALUES ('CE'), ('PE')) v(r)),
                 first AS (SELECT strike, "right", min(start) AS first FROM near_bars SEMI JOIN wanted ON start = m
                           GROUP BY ALL)
            SELECT w.*, b.start IS NOT NULL AS there, b.high, b.close, b.source
            FROM wide w LEFT JOIN near_bars b ON b.start = w.m AND b.strike = w.strike AND b."right" = w."right"
                        LEFT JOIN first f ON f.strike = w.strike AND f."right" = w."right"
            WHERE f.first IS NULL OR w.m >= f.first OR w.m < (SELECT min(first) FROM first)""", [opening])

        def name(strike: int, right: str) -> str:
            return str(Instrument("options", self.underlying, expiry, strike, right))

        gone: dict[tuple[int, str], list[datetime]] = {}
        for strike, right, m in self.ask('SELECT strike, "right", m FROM near WHERE NOT there ORDER BY ALL'):
            gone.setdefault((strike, right), []).append(m.astimezone(INDIA))
        for contract, times in gone.items():
            self.missing(name(*contract), times)
        self.intrinsic(expiry, name)
        halted = [m for m in minutes if self.halted(m)]
        self.minutes_table("halted", halted)
        open_minutes = "FROM near ANTI JOIN halted h ON h.m = near.m"
        expected, present = self.ask(f"SELECT count(*), count(*) FILTER (there) {open_minutes}")[0]
        empty = [m.astimezone(INDIA) for (m,) in self.ask(
            f"SELECT m {open_minutes} GROUP BY m HAVING NOT bool_or(there)")]
        return {"expected": expected, "present": present, "empty": _ranges(empty, minutes),
                "sources": dict(self.ask("SELECT source, count(*) FROM near WHERE there GROUP BY 1 ORDER BY 1"))}

    def intrinsic(self, expiry: date, name: Any) -> None:
        until: datetime = self.ask("SELECT max(m) FROM wanted")[0][0] + BAR
        if expiry == self.day:
            until -= timedelta(minutes=self.c.settings.dq_settling_minutes)
        for strike, right, count, first in self.ask(
                """WITH forward AS (SELECT m, any_value(atm - spot) + max(close) FILTER ("right" = 'CE')
                                              - max(close) FILTER ("right" = 'PE') AS basis
                                    FROM near WHERE there AND strike = atm GROUP BY m)
                SELECT strike, "right", count(*), min(m) FROM near JOIN forward USING (m)
                WHERE there AND now AND m < ? AND high < greatest(0, CASE "right"
                    WHEN 'CE' THEN lowest + least(basis, 0) - strike ELSE strike - highest - greatest(basis, 0) END) - ?
                GROUP BY ALL ORDER BY ALL""", [until, self.c.settings.dq_intrinsic_tol]):
            self.add(name(strike, right), "below_intrinsic", FAULT, count, first)

    def every_option(self, cm: Session, fo: Session) -> None:
        """Prices and session of every stored contract, also the ones far from the money."""
        for (expiry,) in self.ask("SELECT DISTINCT expiry FROM option_bars ORDER BY 1"):
            name = f"{self.underlying} {expiry} options"
            if expiry < self.day:
                count, first = self.ask("SELECT count(*), min(start) FROM option_bars WHERE expiry = ?", [expiry])[0]
                self.add(name, "expired", FAULT, count, first)
                continue
            stop = self.c.days.contract_close(self.exchange, expiry, self.day)
            self.con.execute("CREATE OR REPLACE TEMP VIEW of_expiry AS SELECT * FROM option_bars "
                             f"WHERE expiry = DATE '{expiry}'")
            self.minutes_table("wanted", _minutes(fo.windows, self.day, stop))
            self.outside(name, "of_expiry", cm, fo, stop)
            self.prices(name, "of_expiry")

    def duplicates(self) -> None:
        for what, files in self.files.items():
            if not files:
                continue
            each = f"SELECT source, start, count(*) AS n FROM read_parquet([{', '.join(map(quoted, files))}])"
            for source, count, first in self.ask(
                    f'SELECT source, sum(n - 1), min(start) FROM ({each} GROUP BY source, expiry, strike, "right", '
                    "start HAVING n > 1) GROUP BY 1 ORDER BY 1"):
                name = f"{VIX} index" if what == "vix" else f"{self.underlying} {what}"
                self.add(f"{name}, {source}", "duplicate", FAULT, int(count), first)
