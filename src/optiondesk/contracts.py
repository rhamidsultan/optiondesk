"""Lot size, at-the-money strike step and freeze quantity by date (PBI F-02a, #2; MKT-01).

A lot belongs to a contract on a trade date: when NSE changes it, most listed weekly and monthly contracts keep the old
lot to their expiry, while quarterly ones change on a day in mid-life (circulars NSE/FAOP/61415, 64625 and 70616).
Quantities are in units, not lots. An index or date that is not in the tables raises RuleMissing.
"""
from __future__ import annotations

import math
from datetime import date
from decimal import Decimal

from optiondesk import rules
from optiondesk.reference import TableError
from optiondesk.rules import Rules


def _units(name: str, index: str, table: Rules | None, on: date, expiry: date | None = None) -> int:
    row = (table or rules.current()).row(name, index, on=on, expiry=expiry)
    if type(row.value) is not int or row.value <= 0:
        raise TableError(f"{row.where}: {name} must be a whole number above 0, not {row.value!r}")
    return row.value


def lot_size(index: str, *, expiry: date, on: date, table: Rules | None = None) -> int:
    """Units in one lot of the contract expiring on `expiry`, as traded on `on`. Take `expiry` from `expiries()`: this
    does not check that a contract expires that day. NIFTY 20 Jan 2026 is 65 (NSE/FAOP/70616)."""
    return _units("lot_size", index, table, on, expiry)


def atm_strike_step(index: str, *, on: date, table: Rules | None = None) -> int:
    """Points between strikes of weekly and monthly contracts near the money; long-dated ones are wider apart."""
    return _units("atm_strike_step", index, table, on)


def at_the_money(price: float, step: int) -> int:
    """The strike nearest to the index; a price half way between two goes to the higher one."""
    return math.floor(price / step + 0.5) * step


def freeze_qty(index: str, *, on: date, table: Rules | None = None) -> int:
    """The most units NSE takes in one order. It need not be whole lots: 1,800 is 27 lots of 65 (1,755)."""
    return _units("freeze_qty", index, table, on)


def order_sizes(index: str, quantity: int, lot: int, *, on: date, table: Rules | None = None) -> list[int]:
    """The orders one sale or purchase needs: whole lots, none larger than NSE takes."""
    most = freeze_qty(index, on=on, table=table) // lot * lot
    return [most] * (quantity // most) + [quantity % most] * (quantity % most > 0)


def price_step(segment: str, *, on: date, table: Rules | None = None) -> Decimal:
    """The smallest step between two prices, in rupees."""
    row = (table or rules.current()).row("price_step", segment, on=on)
    if not isinstance(row.value, Decimal) or row.value <= 0:
        raise TableError(f"{row.where}: price_step must be a decimal number above 0, not {row.value!r}")
    return row.value
