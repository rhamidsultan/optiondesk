"""What an option trade costs, by date (PBI F-05, #5; MKT-05).

    from optiondesk.charges import Order, order_charges, expiry_charges
    order_charges(Order("NFO", "sell", d, ((Decimal("101.50"), 65),))).total      # paise
    expiry_charges("NFO", "long", d, intrinsic=Decimal("40"), quantity=65).total

Every part is worked out exactly and rounded half-up to a whole paisa once per order. A Zerodha contract note rounds
STT and stamp duty to whole rupees, so it can differ a little from the sum of its orders.
Rates are in the tables as percentages, the way the sources print them. A segment or date without rates raises
RuleMissing: nothing is ever free by mistake. BFO (Sensex) has no rates yet.
"""
from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal
from fractions import Fraction

from optiondesk import rules
from optiondesk.reference import TableError
from optiondesk.rules import Rules

Trade = tuple[Decimal, int]  # price in rupees, units (not lots)


@dataclass(frozen=True)
class Order:
    """One executed order, as sent to the exchange. Its part fills belong together: brokerage is per order, not per fill.
    A size above the freeze quantity goes out as several orders, each with its own brokerage: pass each one here."""
    segment: str  # NFO
    side: str  # buy or sell
    on: date
    trades: tuple[Trade, ...]


@dataclass(frozen=True)
class Charges:
    """Whole paise."""
    brokerage: int = 0
    stt: int = 0
    exchange: int = 0
    ipft: int = 0  # investor protection fund; Zerodha's page adds it to the exchange charge
    sebi: int = 0
    stamp: int = 0
    gst: int = 0

    @property
    def total(self) -> int:
        return sum(getattr(self, f.name) for f in fields(self))


def _amount(price: Decimal, quantity: int, lowest: str) -> Fraction:
    if not isinstance(price, Decimal) or not price.is_finite():
        raise TypeError("a price must be a finite Decimal, in rupees")
    if type(quantity) is not int:
        raise TypeError("a quantity must be a whole number of units")
    if price < Decimal(lowest) or quantity <= 0:
        raise ValueError(f"{quantity} units at {price} is not a trade")
    return Fraction(price) * quantity


def _paise(rupees: Fraction) -> int:
    exact = rupees * 100
    whole, rest = divmod(exact.numerator, exact.denominator)
    return whole + (2 * rest >= exact.denominator)


class _Rates:
    def __init__(self, segment: str, on: date, table: Rules | None) -> None:
        self._segment, self._on, self._table = segment, on, table or rules.current()

    def rupees(self, name: str) -> Fraction:
        row = self._table.row(name, self._segment, on=self._on)
        if not isinstance(row.value, Decimal) or row.value < 0:
            raise TableError(f"{row.where}: {name} must be a decimal number of 0 or more, not {row.value!r}")
        return Fraction(row.value)

    def part(self, name: str) -> Fraction:
        return self.rupees(name) / 100


def order_charges(order: Order, table: Rules | None = None) -> Charges:
    if order.side not in ("buy", "sell"):
        raise ValueError(f"side must be buy or sell, not {order.side!r}")
    if not order.trades:
        raise ValueError("an order without a trade costs nothing and is not an executed order")
    premium = sum((_amount(price, quantity, "0.01") for price, quantity in order.trades), Fraction(0))
    rates = _Rates(order.segment, order.on, table)
    brokerage = rates.rupees("brokerage_order_rs")
    exchange, ipft, sebi = (premium * rates.part(n) for n in ("exchange_pct", "ipft_pct", "sebi_pct"))
    sell = order.side == "sell"
    return Charges(
        brokerage=_paise(brokerage),
        stt=_paise(premium * rates.part("stt_sell_pct")) if sell else 0,
        exchange=_paise(exchange), ipft=_paise(ipft), sebi=_paise(sebi),
        stamp=0 if sell else _paise(premium * rates.part("stamp_buy_pct")),
        gst=_paise((brokerage + exchange + ipft + sebi) * rates.part("gst_pct")))


def expiry_charges(segment: str, position: str, on: date, *, intrinsic: Decimal, quantity: int,
                   table: Rules | None = None) -> Charges:
    """A position in one contract held to expiry. `intrinsic` is rupees per unit, 0 when it expires worthless.

    Zerodha charges brokerage on expired, exercised and assigned contracts alike. The holder of an option that is
    exercised also pays STT on its intrinsic value; the seller does not. There is no trade, so no exchange, SEBI or
    stamp charge.
    """
    if position not in ("long", "short"):
        raise ValueError(f"position must be long or short, not {position!r}")
    value = _amount(intrinsic, quantity, "0")
    rates = _Rates(segment, on, table)
    brokerage = rates.rupees("brokerage_expiry_rs")
    return Charges(
        brokerage=_paise(brokerage),
        stt=_paise(value * rates.part("stt_exercise_pct")) if position == "long" else 0,
        gst=_paise(brokerage * rates.part("gst_pct")))
