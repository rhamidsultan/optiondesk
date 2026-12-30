"""Whether the straddle is sold today (PBI B-11, #34; STR-09, MKT-08, RISK-10).

    refusal(spec, morning)      # None = yes; otherwise why not, in words for the owner

Everything here is known at the entry time. A number that a filter needs and that is not there keeps the strategy out: a
day is never taken for a calm one because nothing was measured.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import NamedTuple

from optiondesk.spec import FIELDS, Spec


@dataclass(frozen=True)
class Morning:
    vix: Decimal | None = None  # India VIX, the last price known at the entry time
    vix_before: Decimal | None = None  # its last price of the trading day before
    opening: Decimal | None = None  # the index's first price today
    close_before: Decimal | None = None  # its last price of the trading day before
    events: tuple[str, ...] | None = None  # today's scheduled events; None = the event calendar does not reach that day

    @property
    def gap(self) -> Decimal | None:
        """How far the index opened from the close before, in percent."""
        return None if self.opening is None or not self.close_before else _percent(self.opening, self.close_before)


class Refusal(NamedTuple):
    why: str
    measured: bool = True  # False: a number that the filter needs is not there


def _percent(now: Decimal, before: Decimal) -> Decimal:
    return (now / before - 1) * 100


def refusal(spec: Spec, morning: Morning) -> Refusal | None:
    if spec.skip_events:
        if morning.events is None:
            return Refusal("the event calendar does not reach that day", False)
        if morning.events:
            return Refusal(", ".join(morning.events))
    lowest, highest = (Decimal(str(v)) for v in (spec.vix_min, spec.vix_max))
    if lowest > FIELDS["vix_min"].least or highest < FIELDS["vix_max"].most:
        if morning.vix is None:
            return Refusal("India VIX is not known", False)
        if morning.vix < lowest:
            return Refusal(f"India VIX {morning.vix:.2f} is below {spec.vix_min:g}")
        if morning.vix > highest:
            return Refusal(f"India VIX {morning.vix:.2f} is above {spec.vix_max:g}")
    if spec.vix_jump_pct > 0:
        if morning.vix is None or not morning.vix_before:
            return Refusal(f"India VIX {'' if morning.vix is None else 'of the day before '}is not known", False)
        jump = _percent(morning.vix, morning.vix_before)
        if jump > Decimal(str(spec.vix_jump_pct)):
            return Refusal(f"India VIX rose {jump:.1f}% since the close before, more than the {spec.vix_jump_pct:g}% "
                           "allowed")
    if spec.max_gap_pct > 0:
        if morning.gap is None:
            return Refusal(f"the {'opening' if morning.opening is None else 'close before'} is not known", False)
        if abs(morning.gap) > Decimal(str(spec.max_gap_pct)):
            side = "above" if morning.gap > 0 else "below"
            return Refusal(f"{spec.underlying} opened {abs(morning.gap):.2f}% {side} the close before, more than the "
                           f"{spec.max_gap_pct:g}% allowed")
    return None
