"""The straddle's settings as one checked thing, a spec (PBI B-01, #24; STR-01).

    spec = load(text)                 # JSON; anything unknown, missing a unit or out of range is refused by name
    spec.leg_stop_pct, spec.entry_time
    FIELDS["leg_stop_pct"].owner      # who watches that stop: the broker or the app

docs/STRATEGY.md says what each setting does. A spec says WHAT to trade; nothing about money at stake for real,
accounts or orders is in it. This is the only module that reads spec files (`*.spec.json`) (a test checks that), so a
backtest, a paper session and a live one cannot read the same file differently. A setting left out has its default;
`text()` always writes all of them, in one order, so equal specs are equal text.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from datetime import time
from pathlib import Path
from typing import Any

from optiondesk.numbers import indian

STRATEGY = "short_straddle"
BROKER, APP = "broker", "app"


class SpecError(ValueError):
    """The spec cannot be used; the message names the setting."""


@dataclass(frozen=True)
class Field:
    label: str
    unit: str
    kind: type  # int, float, bool, time or str
    least: float = 0
    most: float = math.inf
    owner: str = ""  # only for a stop or a target: who watches it
    measured_in: str = ""  # and on what


_TIME = "HH:MM, India time"
FIELDS: dict[str, Field] = {
    "underlying": Field("Index", "name", str),
    "lots": Field("Lots per leg", "lots", int, 1, 100),
    "min_dte": Field("Nearest expiry at least this many days away", "calendar days", int, 0, 30),
    "entry_time": Field("Sell at", _TIME, time),
    "last_entry_time": Field("No re-entry from", _TIME, time),
    "exit_time": Field("Close everything at", _TIME, time),
    "leg_stop_pct": Field("Stop of a leg above its sold price", "% of the premium", float, 1, 1000, BROKER,
                          "option premium"),
    "stop_from_low": Field("Count that stop from the lowest price since the leg was sold", "yes or no", bool),
    "stop_order_step": Field("Change the broker's stop order only when it moves by this", "rupees", float, 0.5, 1000),
    "trail_to_cost": Field("After one leg stops, the other's stop moves to its sold price", "yes or no", bool),
    "reentries": Field("Times a stopped leg is sold again", "per leg a day", int, 0, 20),
    "reentry_drop_pct": Field("Sell it again this much below its high since the stop; 0 = at its first sold price",
                              "%", float, 0, 95),
    "day_stop": Field("Close for the day at this loss; 0 = off", "net rupees", float, 0, 1e7, APP, "net rupees"),
    "day_target": Field("Close for the day at this profit; 0 = off", "net rupees", float, 0, 1e7, APP, "net rupees"),
    "vix_min": Field("Trade only if India VIX is at least", "VIX points", float, 0, 100),
    "vix_max": Field("Trade only if India VIX is at most", "VIX points", float, 0, 100),
    "vix_jump_pct": Field("Skip the day if VIX rose more than this since yesterday's close; 0 = off", "%", float,
                          0, 100),
    "max_gap_pct": Field("Skip the day if NIFTY opened further than this from yesterday's close; 0 = off", "%", float,
                         0, 100),
    "skip_events": Field("Skip days with a scheduled event", "yes or no", bool),
}


@dataclass(frozen=True)
class Spec:
    """Defaults are Algo Lab's (docs/STRATEGY.md)."""
    underlying: str = "NIFTY"
    lots: int = 1
    min_dte: int = 0
    entry_time: time = time(9, 20)
    last_entry_time: time = time(14, 0)
    exit_time: time = time(15, 15)
    leg_stop_pct: float = 30.0
    stop_from_low: bool = False
    stop_order_step: float = 5.0
    trail_to_cost: bool = True
    reentries: int = 1
    reentry_drop_pct: float = 0.0
    day_stop: float = 0.0
    day_target: float = 0.0
    vix_min: float = 10.0
    vix_max: float = 25.0
    vix_jump_pct: float = 10.0
    max_gap_pct: float = 0.6
    skip_events: bool = True

    def __post_init__(self) -> None:
        for f in fields(self):
            _check(f.name, getattr(self, f.name))
        first, last, end = (f"{t:%H:%M}" for t in (self.entry_time, self.last_entry_time, self.exit_time))
        if first >= last:
            raise SpecError(f"entry_time ({first}) must be before last_entry_time ({last})")
        if last > end:
            raise SpecError(f"last_entry_time ({last}) must not be after exit_time ({end})")
        if self.vix_min >= self.vix_max:
            raise SpecError("vix_min must be below vix_max")

    def text(self) -> str:
        """Every setting, always in the same form."""
        values = {k: f"{v:%H:%M}" if isinstance(v, time) else v for k, v in asdict(self).items()}
        return json.dumps({"strategy": STRATEGY, **values}, indent=1) + "\n"


def _check(name: str, value: Any) -> None:
    f = FIELDS[name]
    if type(value) is not f.kind:
        raise SpecError(f"{name} must be {_KINDS[f.kind]}, not {value!r}")
    if isinstance(value, bool):
        return
    if isinstance(value, int | float) and not (math.isfinite(value) and f.least <= value <= f.most):
        raise SpecError(f"{name} must be from {_plain(f.least)} to {_plain(f.most)} ({f.unit}), not {value!r}")
    if isinstance(value, str) and not re.fullmatch(r"[A-Z][A-Z0-9]*", value):
        raise SpecError(f"{name} must be the name of an index, like NIFTY, not {value!r}")
    if isinstance(value, time) and (value.second or value.microsecond or value.tzinfo):
        raise SpecError(f"{name} must be a whole minute in India time, like 09:20")


def _plain(limit: float) -> str:
    return indian(int(limit)) if limit == int(limit) else f"{limit:g}"


_KINDS = {int: "a whole number", float: "a number", bool: "true or false", time: "a time like 09:20", str: "text"}


def _time(name: str, value: Any) -> Any:
    if not isinstance(value, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
        raise SpecError(f"{name} must be a time like 09:20, not {value!r}")
    return time.fromisoformat(value)


def _number(name: str, value: Any) -> Any:
    return float(value) if type(value) is int else value


_READ: dict[type, Callable[[str, Any], Any]] = {time: _time, float: _number}


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = dict(pairs)
    if len(out) != len(pairs):
        names = [k for k, _ in pairs]
        raise SpecError(f"{next(n for n in names if names.count(n) > 1)} is there twice")
    return out


def load(text: str) -> Spec:
    try:
        values = json.loads(text, object_pairs_hook=_once)
    except SpecError:
        raise
    except (ValueError, RecursionError) as e:
        raise SpecError(f"this is not a spec: {e}") from e
    if not isinstance(values, dict) or values.pop("strategy", None) != STRATEGY:
        raise SpecError(f'a spec needs "strategy": "{STRATEGY}"')
    unknown = sorted(set(values) - set(FIELDS))
    if unknown:
        raise SpecError(f"{', '.join(unknown)}: there is no such setting")
    return Spec(**{k: _READ.get(FIELDS[k].kind, lambda _, v: v)(k, v) for k, v in values.items()})


def check_for_trading(spec: Spec, most_lots: int) -> None:
    """Raises SpecError unless the spec may run on paper or live; any other is for research only (B-03, #26)."""
    if not (spec.leg_stop_pct > 0 and spec.day_stop > 0):
        raise SpecError("A leg stop and a day loss limit are required for paper and live")
    if spec.lots > most_lots:
        raise SpecError(f"lots ({spec.lots}) must not be more than {most_lots} on paper and live")


def read(path: Path) -> Spec:
    try:
        return load(path.read_text())
    except UnicodeDecodeError as e:
        raise SpecError(f"{path} is not a text file") from e
