"""The market rules of one day, for looking up (PBI F-19, #185).

It only reads the tables and never fills a hole: what they do not hold is shown as "Not known".
"""
from __future__ import annotations

import html
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from pathlib import Path

from optiondesk import calendar as trading_calendar
from optiondesk import rules
from optiondesk.calendar import Calendar, Session
from optiondesk.charges import Order, order_charges
from optiondesk.contracts import lot_size
from optiondesk.expiries import Expiry, expiries
from optiondesk.reference import DATA, TableError, load_table, parse_date
from optiondesk.rules import Rule, RuleMissing, Rules

INDEX, EXCHANGE, SEGMENT, BROKER = "NIFTY", "NSE", "NFO", "zerodha"
SHOWN = 6  # expiries
GROUPS = {"hours", "holidays and expiry days", "lot size and order limit", "charges"}
CHECK_AFTER = 14  # days a group may go unchecked before the page warns
UNKNOWN = '<span class="unknown">Not known</span>'
SPECIAL = {"budget": "Budget day, usual hours", "muhurat": "Muhurat session only", "other": "Special session"}


def day_text(day: date, year: bool = True) -> str:
    return f"{day:%a} {day.day} {day:%b %Y}" if year else f"{day:%a} {day.day} {day:%b}"


def rupees(paise: int) -> str:
    whole, rest = divmod(paise, 100)
    return f"₹{number(whole)}.{rest:02d}"


def number(n: int) -> str:
    """12,34,567: the last three digits, then pairs."""
    text = str(n)
    head, tail = text[:-3], text[-3:]
    pairs = [head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]
    return ",".join([*pairs, tail])


def percent(value: Decimal) -> str:
    return f"{round(value, 5).normalize():f}%"


def _known[T](ask: Callable[[], T]) -> T | None:
    try:
        return ask()
    except RuleMissing:
        return None


def checked(path: Path = DATA / "checked.csv", index: str = INDEX) -> dict[str, date]:
    """When each group of rules was last compared with its source. Move a date only after really checking that group."""
    rows = [r for r in load_table(path, ["checked_on"]) if r["index"] == index]
    out = {str(r["rules"]): r["checked_on"] for r in rows}
    if set(out) != GROUPS or len(out) != len(rows):
        raise TableError(f"checked.csv: {index} needs one row each for {', '.join(sorted(GROUPS))}")
    return out


@dataclass
class Sheet:
    """One day's rules as page sections; every value that is shown leaves its source."""
    day: date
    table: Rules
    days: Calendar
    sources: dict[str, str] = field(default_factory=dict)

    def rule(self, name: str, key: str, label: str) -> Rule | None:
        row = _known(lambda: self.table.row(name, key, on=self.day))
        if row:
            self.sources[label] = row.source
        return row

    def cite(self, label: str, source: str, expiry: date) -> None:
        """Contracts in one list can fall under different rows: the later one is named with its expiry."""
        if source not in (v for k, v in self.sources.items() if k.startswith(label)):
            self.sources[f"{label}, expiring {day_text(expiry)}" if label in self.sources else label] = source

    # --- the day itself

    def status(self) -> str:
        day, days = self.day, self.days
        holiday = days.holiday(EXCHANGE, day)
        self.sources["Holidays"] = holiday.source if holiday else days.list_source(EXCHANGE, day)
        if days.is_trading(EXCHANGE, day):
            session = _known(lambda: days.session(EXCHANGE, "FO", day))
            kind = SPECIAL.get(session.kind, "") if session else ""
            return (f'<p class="status"><strong>NSE trades this day.</strong>'
                    f'{" " + kind + "." if kind else ""}{" Holiday: " + _e(holiday.name) + "." if holiday else ""}</p>')
        why = _e(holiday.name) if holiday else "weekend"
        after = _known(lambda: days.next_trading_day(EXCHANGE, day))
        then = f"Next trading day: {day_text(after)}." if after else "The next trading day is not known yet."
        return f'<p class="status closed"><strong>NSE is closed: {why}.</strong> {then}</p>'

    def hours(self, expiring: bool) -> str:
        day, days = self.day, self.days
        if not days.is_trading(EXCHANGE, day):
            return ""
        rows = []
        for segment, label in (("FO", "NIFTY options"), ("CM", "NIFTY index")):
            session = _known(lambda s=segment: days.session(EXCHANGE, s, day))  # type: ignore[misc]
            text = _windows(session) if session else None
            if session and segment == "FO" and expiring:
                stop = _clock(session.close_expiring) if session.close_expiring else UNKNOWN
                text = f"{text}<br>Contracts expiring this day stop at {stop}."
            rows.append((label, text))
            if session:
                self.sources[f"Hours, {label}"] = days.session_source(EXCHANGE, segment, day)
            if session and session.kind == "regular":
                key = f"{EXCHANGE}|{segment}"
                self.rule("session_open", key, f"Opening, {label}")
                if segment == "FO" and expiring:
                    self.rule("session_close_expiring", key, "Contracts expiring this day")
            if session and session.auction:
                self.rule("session_auction_close", f"{EXCHANGE}|{segment}", "Closing auction")
                rows.append(("Closing auction", f"{_span(session.auction)}<br><small>The index stands still from "
                                                f"{_clock(session.auction[0])}.</small>"))
        square = _known(lambda: days.square_off(BROKER, "FO", day))
        rows.append(("Zerodha closes intraday at", _clock(square.value) if square else None))
        if square:
            self.sources["Zerodha closes intraday at"] = square.source
        return _section("Hours, India time", rows)

    # --- contracts

    def next_expiries(self) -> tuple[list[Expiry] | None, date]:
        last = self.days.covered(EXCHANGE)[1]
        horizon = min(SHOWN * 7 + 4, (last - self.day).days)
        found = _known(lambda: expiries(INDEX, on=self.day, horizon_days=horizon, table=self.table, days=self.days))
        return (found[:SHOWN] if found is not None else None), last

    def lot(self, expiry: date) -> int | None:
        lot = _known(lambda: lot_size(INDEX, expiry=expiry, on=self.day, table=self.table))
        if lot:
            row = self.table.row("lot_size", INDEX, on=self.day, expiry=expiry)
            self.cite(f"Lot of {lot}", row.source, expiry)
        return lot

    def contracts(self, found: list[Expiry] | None, last: date) -> str:
        head = "<h2>Next expiries</h2>"
        if found is None:
            return f"{head}<p>{UNKNOWN}</p>"
        lines = []
        for e in found:
            self.cite(f"Expiry day, {e.kind}", self.table.row(f"expiry_day_{e.kind}", INDEX, on=e.due).source, e.date)
            note = "expires this day" if e.date == self.day else ""
            if e.due != e.date:
                note = f"{note + ', ' if note else ''}moved from {day_text(e.due, year=False)}, {self._why(e)}"
            lot = self.lot(e.date)
            lines.append(f'<tr><th scope="row">{day_text(e.date)}{f"<small>{note}</small>" if note else ""}</th>'
                         f"<td>{e.kind.capitalize()}</td><td>{lot or UNKNOWN}</td></tr>")
        body = ('<table><thead><tr><th scope="col">Expiry</th><th scope="col">Type</th><th scope="col">Lot</th></tr>'
                f"</thead><tbody>{''.join(lines)}</tbody></table>") if lines else ""
        if len(found) < SHOWN:
            body += (f"<p>{UNKNOWN if not found else 'Later expiries are not known'}: the holiday lists here end on "
                     f"{day_text(last)}.</p>")
        return head + body

    def _why(self, e: Expiry) -> str:
        holiday = self.days.holiday(EXCHANGE, e.due)
        if not holiday:
            return "a closed day"
        self.sources[f"Holiday on {day_text(e.due)}"] = holiday.source
        return _e(holiday.name)

    def orders(self, lot: int | None) -> str:
        step = self.rule("atm_strike_step", INDEX, "Strike step")
        tick = self.rule("price_step", SEGMENT, "Price step")
        freeze = self.rule("freeze_qty", INDEX, "Most in one order")
        limit = None
        if freeze and isinstance(freeze.value, int):
            limit = f"{number(freeze.value)} units"
            if lot:
                lots = freeze.value // lot
                limit += f"<br><small>{lots} lots of {lot}, which is {number(lots * lot)} units</small>"
        near = "<br><small>Weekly and monthly, near the price</small>"
        return _section("Orders", [("Strike step", f"{step.value} points{near}" if step else None),
                                   ("Price step", f"₹{tick.value}" if tick else None),
                                   ("Most in one order", limit)])

    # --- costs

    def costs(self, lot: int | None) -> str:
        def rate(name: str, label: str) -> Decimal | None:
            row = self.rule(name, SEGMENT, label)
            return row.value if row and isinstance(row.value, Decimal) else None

        def pct(value: Decimal | None, of: str) -> str | None:
            return None if value is None else f"{percent(value)} {of}"

        exchange, fund = rate("exchange_pct", "NSE charge"), rate("ipft_pct", "NSE charge, investor fund part")
        order, expiry = rate("brokerage_order_rs", "Brokerage"), rate("brokerage_expiry_rs", "Held to expiry")
        sebi = rate("sebi_pct", "SEBI fee")
        exercised = "of its value at expiry<br><small>The holder pays it, not the seller.</small>"
        rows = [
            ("Brokerage", None if order is None else f"₹{order} an order"),
            ("Held to expiry", None if expiry is None else f"₹{expiry} brokerage"),
            ("STT when you sell", pct(rate("stt_sell_pct", "STT when you sell"), "of the premium")),
            ("STT when exercised", pct(rate("stt_exercise_pct", "STT when exercised"), exercised)),
            ("NSE charge", pct(None if exchange is None or fund is None else exchange + fund,
                               "of the premium<br><small>With its investor fund.</small>")),
            ("SEBI fee", None if sebi is None else f"₹{(sebi * 100_000).normalize():f} a crore"),
            ("Stamp duty when you buy", pct(rate("stamp_buy_pct", "Stamp duty when you buy"), "of the premium")),
            ("GST", pct(rate("gst_pct", "GST"), "of brokerage, NSE and SEBI charges")),
        ]
        return self._example(lot) + _section("Charge rates at Zerodha", rows)

    def _example(self, lot: int | None) -> str:
        def cost(side: str) -> int | None:
            if not lot:
                return None
            order = Order(SEGMENT, side, self.day, ((Decimal(100), lot),))
            return _known(lambda: order_charges(order, self.table).total)

        sell, buy = cost("sell"), cost("buy")
        both = None if sell is None or buy is None else sell + buy
        rows = [(label, None if paise is None else rupees(paise)) for label, paise in (
            ("Sell", sell), ("Buy", buy), ("Sell and buy back", both),
            ("A straddle, sold and bought back", None if both is None else 2 * both))]
        return (_section(f"Charges on one lot{f' ({lot})' if lot else ''} at ₹100", rows)
                + '<p class="small under">Not yet compared with a contract note. A note rounds STT and stamp duty '
                  "to whole rupees.</p>")

    def source_list(self) -> str:
        rows = "".join(f"<dt>{_e(k)}</dt><dd>{_e(v)}</dd>" for k, v in self.sources.items())
        return f'<details><summary>Sources</summary><dl class="sources">{rows}</dl></details>'


def _e(text: str) -> str:
    return html.escape(text)


def _clock(value: object) -> str:
    if not isinstance(value, time):
        raise TableError(f"{value!r} is not a time")
    return f"{value:%H:%M}"


def _span(window: tuple[time, time]) -> str:
    return f'<span class="whole">{_clock(window[0])}–{_clock(window[1])}</span>'


def _windows(session: Session) -> str:
    return " and ".join(map(_span, session.windows))


def _link(day: date, text: str, **attrs: str) -> str:
    more = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<a href="/rules?date={day}"{more}>{text}</a>'


def _section(title: str, rows: list[tuple[str, str | None]]) -> str:
    lines = "".join(f"<dt>{label}</dt><dd>{UNKNOWN if value is None else value}</dd>" for label, value in rows)
    return f'<h2>{title}</h2><dl class="rows">{lines}</dl>'


def _picker(day: date, today: date, days: Calendar) -> str:
    first, last = days.covered(EXCHANGE)
    before = after = None
    if first <= day <= last:
        before = _known(lambda: days.previous_trading_day(EXCHANGE, day))
        after = _known(lambda: days.next_trading_day(EXCHANGE, day))
    steps = (_link(before, f"‹ {day_text(before, year=False)}", aria_label=f"Previous trading day, {day_text(before)}")
             if before else "<span></span>")
    steps += "" if day == today else '<a href="/rules">Today</a>'
    steps += (_link(after, f"{day_text(after, year=False)} ›", aria_label=f"Next trading day, {day_text(after)}")
              if after else "<span></span>")
    return (f'<form id="pick" class="pick" novalidate><label for="day">Day</label><input id="day" type="date" required '
            f'value="{day}" min="{first}" max="{last}"><button type="submit">Show</button></form>'
            f'<p id="message" role="alert"></p><nav class="steps" aria-label="Trading days">{steps}</nav>')


def _age(day: date, today: date) -> str:
    dates = checked()
    if len(set(dates.values())) == 1:
        text = f'<p class="small">Rules last checked on {day_text(min(dates.values()))}.</p>'
    else:
        each = ", ".join(f"{_e(group)} {day_text(d)}" for group, d in dates.items())
        text = f'<p class="small">Last checked: {each}.</p>'
    old = [f"{_e(group)}, checked {(today - d).days} days ago" for group, d in dates.items()
           if (today - d).days > CHECK_AFTER]
    if len(old) == len(dates) and len(set(dates.values())) == 1:
        days = (today - min(dates.values())).days
        text = (f'<p class="warn"><strong>These rules may be out of date:</strong> last checked {days} days ago, on '
                f"{day_text(min(dates.values()))}. Ask Claude for a rules check and a new version.</p>")
    elif old:
        text += (f'<p class="warn"><strong>May be out of date:</strong> {"; ".join(old)}. Ask Claude for a rules '
                 "check and a new version.</p>")
    if day > today:
        text += '<p class="small">This day is still to come: NSE can still change its rules.</p>'
    return text


def body(asked: str | None, today: date) -> tuple[int, str]:
    """(status code, the page's content) for `/rules?date=<asked>`; without a date it is today's."""
    days, table = trading_calendar.current(), rules.current()
    start = '<nav><a href="/">‹ Start</a></nav><h1>Market rules</h1>'
    try:
        day = today if asked is None else parse_date(asked)
    except ValueError:
        return 400, (f'{start}{_picker(today, today, days)}'
                     '<p class="status closed"><strong>That is not a day.</strong> Choose one above.</p>')
    first, last = days.covered(EXCHANGE)
    title = f"{start}{_picker(day, today, days)}<h2 class='day'>{INDEX}, {day_text(day)}</h2>"
    if not first <= day <= last:
        return 200, (f'{title}<p class="status closed"><strong>Not known.</strong> The rules here cover '
                     f"{day_text(first)} to {day_text(last)}.</p>")
    sheet = Sheet(day, table, days)
    found, _ = sheet.next_expiries()
    expiring = found is None or any(e.date == day for e in found)  # if not known, say when they would stop
    status, hours, contracts = sheet.status(), sheet.hours(expiring), sheet.contracts(found, last)
    lot = sheet.lot(found[0].date) if found else None
    parts = [title, status, _age(day, today), hours, contracts, sheet.orders(lot), sheet.costs(lot),
             '<p class="small under">Not on this page yet: order types, circuit limits, event days, '
             "the settlement price at expiry.</p>",
             sheet.source_list()]
    return 200, "".join(parts)
