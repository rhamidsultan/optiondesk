"""Market rules by date: lot sizes, session times, charges and the like (PBI F-01a, #1; MKT-01, non-negotiable).

    from optiondesk import rules
    rules.get("stt_sell", "NFO", on=trade_date)                      # a rule of the trade date
    rules.get("lot_size", "NIFTY", expiry=expiry, on=trade_date)     # a rule of the contract, as it was on that day

There is no default: a rule that is not in the tables raises RuleMissing, so nothing is ever sized or timed by a guess.
"""
from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from optiondesk.reference import DATA, TableError, parse_date, read_rows

Value = int | Decimal | time | date | bool | str
COLUMNS = ("name", "key", "value", "type", "basis", "valid_from", "valid_to", "traded_from", "traded_to", "source")
NEEDED = ("name", "key", "source", "basis", "type", "value", "valid_from")
BASES = ("trade_date", "expiry")


class RuleMissing(LookupError):
    def __init__(self, name: str, key: str, on: date, expiry: date | None = None) -> None:
        super().__init__(name, key, on, expiry)
        self.name, self.key, self.on, self.expiry = name, key, on, expiry

    def __str__(self) -> str:
        contract = f" for the contract expiring {self.expiry}" if self.expiry else ""
        return f"no rule {self.name}/{self.key} on {self.on}{contract}"


class WrongBasis(TypeError):
    def __init__(self, name: str, basis: str) -> None:
        super().__init__(name, basis)
        self.name, self.basis = name, basis

    def __str__(self) -> str:
        need = "expiry= and on=" if self.basis == "expiry" else "on= only"
        return f"{self.name} is a rule by {self.basis}: call it with {need}"


def _match(pattern: str, text: str, what: str) -> str:
    if not re.fullmatch(pattern, text, flags=re.ASCII):
        raise ValueError(f"{text!r} is not {what}")
    return text


def _bool(text: str) -> bool:
    return _match("true|false", text, "true or false") == "true"


PARSERS: dict[str, Callable[[str], Value]] = {
    "int": lambda s: int(_match(r"-?\d+", s, "a whole number")),
    "decimal": lambda s: Decimal(_match(r"-?\d+(\.\d+)?", s, "a decimal number")),
    "time": lambda s: time.fromisoformat(_match(r"\d{2}:\d{2}(:\d{2})?", s, "a time like 15:30")),
    "date": parse_date,
    "bool": _bool,
    "text": str,
}


@dataclass(frozen=True)
class Rule:
    name: str
    key: str
    value: Value
    basis: str
    valid_from: date
    valid_to: date
    traded_from: date
    traded_to: date
    source: str
    where: str  # file:line

    def covers(self, day: date, traded: date) -> bool:
        return self.valid_from <= day <= self.valid_to and self.traded_from <= traded <= self.traded_to

    def overlaps(self, other: Rule) -> bool:
        return (self.valid_from <= other.valid_to and other.valid_from <= self.valid_to
                and self.traded_from <= other.traded_to and other.traded_from <= self.traded_to)


def _rule(cells: dict[str, str], where: str) -> tuple[Rule, str]:
    def wrong(column: str, why: str) -> TableError:
        return TableError(f"{where}: column {column}: {why}")

    for column in NEEDED:
        if not cells[column]:
            raise wrong(column, "empty")
    if cells["basis"] not in BASES:
        raise wrong("basis", f"{cells['basis']!r} is not one of {', '.join(BASES)}")
    if cells["type"] not in PARSERS:
        raise wrong("type", f"{cells['type']!r} is not one of {', '.join(PARSERS)}")
    try:
        value = PARSERS[cells["type"]](cells["value"])
    except ValueError as e:
        raise wrong("value", str(e)) from e
    if cells["basis"] == "trade_date":
        for column in ("traded_from", "traded_to"):
            if cells[column]:
                raise wrong(column, "only a rule by expiry has a trade-date window")

    def day(column: str, if_empty: date) -> date:
        try:
            return parse_date(cells[column]) if cells[column] else if_empty
        except ValueError as e:
            raise wrong(column, str(e)) from e

    valid_from, valid_to = day("valid_from", date.min), day("valid_to", date.max)
    traded_from, traded_to = day("traded_from", date.min), day("traded_to", date.max)
    if valid_to < valid_from:
        raise wrong("valid_to", "before valid_from")
    if traded_to < traded_from:
        raise wrong("traded_to", "before traded_from")
    return Rule(cells["name"], cells["key"], value, cells["basis"], valid_from, valid_to, traded_from, traded_to,
                cells["source"], where), cells["type"]


class Rules:
    """Every `*.csv` of one folder, checked as a whole before the first lookup."""

    def __init__(self, folder: Path) -> None:
        found = sorted(folder.iterdir()) if folder.is_dir() else []
        for path in found:  # a skipped file would leave an old value in force without a word
            if path.suffix != ".csv" or not path.is_file():
                raise TableError(f"{path.name}: only .csv files belong in {folder}")
        files = found
        if not files:
            raise TableError(f"there are no rule tables in {folder}")
        self._rules: dict[tuple[str, str], list[Rule]] = defaultdict(list)
        self._basis: dict[str, str] = {}
        first: dict[str, tuple[str, str, str]] = {}  # name -> basis, type, where
        for path in files:
            rows = read_rows(path)
            _, header = next(rows)
            if set(header) != set(COLUMNS):
                raise TableError(f"{path.name}:1: the columns must be {', '.join(COLUMNS)}")
            for line, cells in rows:
                rule, kind = _rule(cells, f"{path.name}:{line}")
                basis, type_, where = first.setdefault(rule.name, (rule.basis, kind, rule.where))
                for column, now, before in (("basis", rule.basis, basis), ("type", kind, type_)):
                    if now != before:
                        raise TableError(f"{rule.where}: column {column}: {rule.name} is {now} here "
                                         f"and {before} at {where}")
                for other in self._rules[rule.name, rule.key]:
                    if rule.overlaps(other):
                        raise TableError(f"{other.where} and {rule.where} overlap: two values of "
                                         f"{rule.name}/{rule.key} for the same dates")
                self._rules[rule.name, rule.key].append(rule)
                self._basis[rule.name] = rule.basis

    def row(self, name: str, key: str, *, on: date | None = None, expiry: date | None = None) -> Rule:
        """The whole row, with its source."""
        for label, d in (("on", on), ("expiry", expiry)):
            if isinstance(d, datetime) or not isinstance(d, date | None):
                raise TypeError(f"{label}= must be a date without a time")
        basis = self._basis.get(name)
        if basis == "expiry" and (on is None or expiry is None) or basis == "trade_date" and expiry is not None:
            raise WrongBasis(name, str(basis))
        if on is None:
            raise TypeError("on= is needed")
        if expiry is not None and on > expiry:
            raise ValueError(f"on {on} the contract expiring {expiry} no longer exists")
        for rule in self._rules.get((name, key), ()):
            if rule.covers(expiry or on, on):
                return rule
        raise RuleMissing(name, key, on, expiry)

    def get(self, name: str, key: str, *, on: date | None = None, expiry: date | None = None) -> Value:
        return self.row(name, key, on=on, expiry=expiry).value


@lru_cache(maxsize=1)
def current() -> Rules:
    """The tables of this version, read once."""
    return Rules(DATA / "rules")


def get(name: str, key: str, *, on: date | None = None, expiry: date | None = None) -> Value:
    return current().get(name, key, on=on, expiry=expiry)
