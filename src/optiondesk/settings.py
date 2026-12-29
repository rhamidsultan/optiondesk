"""The app's own settings, from `settings.toml` in the package: a version runs with the settings it was tested with."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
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


def load(path: Path = FILE) -> Prices:
    with path.open("rb") as f:
        values: dict[str, Any] = tomllib.load(f).get("prices", {})
    values = {k: tuple(v) if isinstance(v, list) else v for k, v in values.items()}
    try:
        return Prices(**values)
    except TypeError as e:
        raise SettingsError(f"{path.name}: [prices]: {e}") from e


@lru_cache(maxsize=1)
def prices() -> Prices:
    return load()
