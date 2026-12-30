"""The straddle's settings on a page: as a list, as what was changed, and as a form (B-15, #38; B-18, #41)."""
from __future__ import annotations

from datetime import time

from optiondesk.spec import FIELDS, Spec
from optiondesk.web.rules_page import number

PLAIN = ("name", "yes or no", "HH:MM, India time")  # units that need no word beside the value
FIXED = ("underlying",)  # NIFTY only until it is live
GROUPS = (("What it sells", ("lots", "min_dte")), ("When", ("entry_time", "last_entry_time", "exit_time")),
          ("Stops", ("leg_stop_pct", "trail_to_cost", "stop_from_low", "stop_order_step")),
          ("Selling again", ("reentries", "reentry_drop_pct")), ("Limits of the day", ("day_stop", "day_target")),
          ("Days it leaves alone", ("vix_min", "vix_max", "vix_jump_pct", "max_gap_pct", "skip_events")))


def label(name: str) -> str:
    """Without what 0 means, which `shown` says."""
    return FIELDS[name].label.split("; 0 = ")[0]


def shown(name: str, value: object) -> str:
    """The value in words: 0 as what it means, rupees with their sign."""
    f = FIELDS[name]
    zero = f.label.partition("; 0 = ")[2]
    if zero and value == 0:
        return zero
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, time):
        return f"{value:%H:%M}"
    if isinstance(value, float) and f.unit.endswith("rupees"):
        return f"₹{number(int(value))}" if value == int(value) else f"₹{value:.2f}"
    return f"{value:g}" if isinstance(value, float) else str(value)


def _with_unit(name: str, value: object) -> str:
    text = shown(name, value)
    return f"{text}%" if FIELDS[name].unit.startswith("%") and text[-1:].isdigit() else text


def changed(spec: Spec) -> list[str]:
    """The settings that are not the usual ones."""
    usual = Spec()
    return [f"{label(name)}: {_with_unit(name, getattr(spec, name))} (usually "
            f"{_with_unit(name, getattr(usual, name))})"
            for name in FIELDS if getattr(spec, name) != getattr(usual, name)]


def in_short(spec: Spec, most: int = 3) -> str:
    """What was changed, on one line of a list."""
    names = [name for name in FIELDS if getattr(spec, name) != getattr(Spec(), name)]
    said = [f"{label(n)}: {_with_unit(n, getattr(spec, n))}" for n in names[:most]]
    if len(names) > most:
        said.append(f"and {len(names) - most} more")
    return "; ".join(said) or "The usual settings"


def listed(spec: Spec) -> str:
    def unit(name: str) -> str:
        f, value = FIELDS[name], getattr(spec, name)
        return "" if f.unit in PLAIN or "rupees" in f.unit or value == 0 and "; 0 = " in f.label else (
            f"<small>{f.unit}</small>")

    rows = "".join(f"<dt>{label(name)}</dt><dd>{shown(name, getattr(spec, name))}{unit(name)}</dd>" for name in FIELDS)
    return f'<details><summary>The settings</summary><dl class="rows">{rows}</dl></details>'


def form(spec: Spec, without: tuple[str, ...] = ()) -> str:
    """A field for each setting; static/app.js reads them (`data-setting`)."""
    def line(name: str) -> str:
        f = FIELDS[name]
        unit = "" if f.unit in PLAIN else f" <small>{f.unit}</small>"
        return f'<div><label for="{name}">{f.label}{unit}</label>{_input(name, getattr(spec, name))}</div>'

    out = ""
    for title, names in GROUPS:
        lines = "".join(line(name) for name in names if name not in without)
        out += f"<fieldset><legend>{title}</legend>{lines}</fieldset>" if lines else ""
    return f'<div class="settings">{out}</div>'


def _input(name: str, value: object) -> str:
    f, extra = FIELDS[name], f'id="{name}" data-setting="{name}"'
    if f.kind is bool:
        options = "".join(f"<option{' selected' if value == (o == 'yes') else ''}>{o}</option>" for o in ("yes", "no"))
        return f'<select {extra} data-kind="bool">{options}</select>'
    if f.kind is time:
        return f'<input {extra} data-kind="time" type="time" required value="{value:%H:%M}">'
    return (f'<input {extra} data-kind="number" type="number" inputmode="decimal" step="any" required '
            f'value="{value:g}">')


def in_words(message: str) -> str:
    """A message of the spec with the page's label in place of the setting's name."""
    for name in sorted(FIELDS, key=len, reverse=True):
        message = message.replace(name, f"“{label(name)}”")
    return message[0].upper() + message[1:] + "."
