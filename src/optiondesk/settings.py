"""The app's own settings, from `settings.toml` in the package: a version runs with the settings it was tested with."""
from __future__ import annotations

import tomllib
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import date, time
from decimal import Decimal
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Any

FILE = Path(__file__).parent / "settings.toml"
SOURCES = ("zerodha", "truedata", "from_1s")


class SettingsError(ValueError):
    """The settings file is wrong; the message names the setting."""


@dataclass(frozen=True)
class Prices:
    source_order: tuple[str, ...]
    zerodha_index_from: date
    dq_strikes: int
    dq_intrinsic_tol: float
    dq_parity_tol: float
    dq_index_tol: float
    dq_spike_tol: float
    dq_index_spike_pct: float
    dq_flat_minutes: int
    dq_settling_minutes: int
    dq_closing_minutes: int
    coverage_complete_pct: float
    coverage_thin_pct: float

    def __post_init__(self) -> None:
        if sorted(self.source_order) != sorted(SOURCES):
            raise SettingsError(f"prices.source_order must name each of {', '.join(SOURCES)} once")
        if type(self.zerodha_index_from) is not date:
            raise SettingsError("prices.zerodha_index_from must be a day")
        for name in ("dq_strikes", "dq_intrinsic_tol", "dq_parity_tol", "dq_index_tol", "dq_spike_tol",
                     "dq_index_spike_pct", "dq_flat_minutes", "dq_settling_minutes", "dq_closing_minutes",
                     "coverage_complete_pct", "coverage_thin_pct"):
            value = getattr(self, name)
            if not isinstance(value, int | float) or isinstance(value, bool) or value < 0:
                raise SettingsError(f"prices.{name} must be a number, 0 or more")
            if (name == "dq_strikes" or name.endswith("_minutes")) and not isinstance(value, int):
                raise SettingsError(f"prices.{name} must be a whole number")
        if not self.coverage_thin_pct <= self.coverage_complete_pct <= 100:
            raise SettingsError("prices.coverage_thin_pct must not be above coverage_complete_pct, nor that above 100")


@dataclass(frozen=True)
class Straddle:
    entry_time: time
    exit_time: time

    def __post_init__(self) -> None:
        if type(self.entry_time) is not time or type(self.exit_time) is not time or self.entry_time >= self.exit_time:
            raise SettingsError("straddle: entry_time and a later exit_time are needed, like 09:20:00")


@dataclass(frozen=True)
class Fills:
    stop_slippage: Decimal
    market_slippage: Decimal | tuple[tuple[Decimal, Decimal], ...]  # one for all, or (premium up to, rupees)
    stop_limit_pct: Decimal
    entry_wait_minutes: int
    most_unseen_minutes: int

    def __post_init__(self) -> None:
        if not isinstance(self.market_slippage, tuple | Decimal):
            raise SettingsError("fills.market_slippage must be [premium up to, rupees] pairs, or one number like 0.25")
        rows = self._rows()
        if not rows or any(len(row) != 2 for row in rows) or not all(
                isinstance(n, int | Decimal) and Decimal(n).is_finite() and n >= 0 for row in rows for n in row
                ) or any(b[0] <= a[0] or b[1] < a[1] for a, b in pairwise(rows)):
            raise SettingsError("fills.market_slippage must be [premium up to, rupees] pairs, both rising")
        for f in fields(self):
            value = getattr(self, f.name)
            if f.name == "market_slippage":
                continue
            if f.type == "int":
                good = type(value) is int and value >= 0
            else:
                good = isinstance(value, Decimal) and value.is_finite() and value >= 0
            if not good:
                raise SettingsError(f"fills.{f.name} must be a number, 0 or more")

    def _rows(self) -> tuple[tuple[Decimal, Decimal], ...]:
        table = self.market_slippage
        return ((Decimal(0), table),) if isinstance(table, Decimal) else table

    def market(self, price: Decimal) -> Decimal:
        """How much worse than `price` an order fills that is not a stop."""
        rows = self._rows()
        return next((rupees for upto, rupees in rows if price <= upto), rows[-1][1])


@dataclass(frozen=True)
class Trading:
    """What a session on paper or live may do at most."""
    most_lots: int
    paper_minutes: int
    paper_rupees: Decimal

    def __post_init__(self) -> None:
        if type(self.most_lots) is not int or self.most_lots < 1:
            raise SettingsError("trading.most_lots must be a whole number, 1 or more")
        if type(self.paper_minutes) is not int or self.paper_minutes < 0 or not (
                isinstance(self.paper_rupees, Decimal) and self.paper_rupees.is_finite() and self.paper_rupees >= 0):
            raise SettingsError("trading.paper_minutes and paper_rupees must be numbers, 0 or more")


def _section[T](path: Path, name: str, kind: type[T], parse_float: Callable[[str], Any] = float) -> T:
    with path.open("rb") as f:
        values: dict[str, Any] = tomllib.load(f, parse_float=parse_float).get(name, {})
    values = {k: tuple(tuple(x) if isinstance(x, list) else x for x in v) if isinstance(v, list) else v
              for k, v in values.items()}
    try:
        return kind(**values)
    except TypeError as e:
        raise SettingsError(f"{path.name}: [{name}]: {e}") from e


def load(path: Path = FILE) -> Prices:
    return _section(path, "prices", Prices)


def load_straddle(path: Path = FILE) -> Straddle:
    return _section(path, "straddle", Straddle)


def load_fills(path: Path = FILE) -> Fills:
    return _section(path, "fills", Fills, Decimal)


@lru_cache(maxsize=1)
def fills() -> Fills:
    return load_fills()


@lru_cache(maxsize=1)
def trading() -> Trading:
    return _section(FILE, "trading", Trading, Decimal)


@lru_cache(maxsize=1)
def prices() -> Prices:
    return load()


@lru_cache(maxsize=1)
def straddle() -> Straddle:
    return load_straddle()
