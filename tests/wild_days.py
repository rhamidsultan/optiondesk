"""Made-up days of a call and a put that jump, stand still and go missing, for the tests of the backtest."""
from __future__ import annotations

import random
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

from optiondesk import settings
from optiondesk.prices.store import COLUMNS, Store
from tests.price_files import report

DAY, EXPIRY = date(2026, 1, 22), date(2026, 1, 27)
STRIKES = (23_450, 23_500, 23_550)
FILLS = replace(settings.fills(), most_unseen_minutes=375)  # these days are full of holes, and are used all the same


def bars(draw: random.Random, start: float, wild: float, holes: float, most: float) -> list[tuple[str, str]]:
    """375 minutes on the price step of 0.05, as (HH:MM, "open,high,low,close,volume"); `wild` is how far a price goes
    in a minute, as a part of itself."""
    out, price = [], round(start / 0.05)
    for n in range(375):
        far = max(1, round(price * wild))
        open_ = max(1, price + (draw.randint(-3 * far, 3 * far) if draw.random() < 0.05 else draw.randint(-1, 1)))
        high, low = open_ + draw.randint(0, far), max(1, open_ - draw.randint(0, far))
        close = draw.randint(low, high)
        price = min(close, round(most / 0.05))
        if draw.random() >= holes or n in (4, 5):  # the first index price and the entry are there
            volume = 0 if draw.random() < holes and n != 5 else 65
            at = datetime(DAY.year, DAY.month, DAY.day, 9, 15) + timedelta(minutes=n)
            out.append((f"{at:%H:%M}", ",".join(f"{p * 0.05:.2f}" for p in (open_, high, low, close)) + f",{volume}"))
    return out


def store_of(folder: Path, seed: int, wild: float, change_from: str = "24:00") -> Store:
    """A store with one such day. Every price from the minute `change_from` on is another one."""
    store = Store(folder / "store")
    options = [(k, r) for k in STRIKES for r in ("CE", "PE")]
    for segment, contracts in (("index", [None]), ("options", options)):
        lines = []
        for name in contracts:
            start, far, holes, most = (60 + seed % 90, wild, 0.03, 400) if name else (23_475 + seed % 50, 2e-4, 0, 1e6)
            found = bars(random.Random(f"{seed} {name}"), start, far, holes, most)
            other = bars(random.Random(f"{seed} {name} other"), start * 1.3, far * 2, holes, most)
            who = f"{EXPIRY},{name[0]},{name[1]}" if name else ",,"
            lines += [f"{who},{DAY} {at},{text},0,truedata" for at, text in found if at < change_from]
            lines += [f"{who},{DAY} {at},{text},0,truedata" for at, text in other if at >= change_from]
        path = folder / f"{segment}.csv"
        path.write_text("\n".join(lines))
        kinds = ", ".join("'{}': '{}'".format(*c.replace('"', "").replace("TIMESTAMPTZ", "TIMESTAMP").rsplit(" ", 1))
                          for c in COLUMNS.split(", "))
        with store.connect() as con:
            con.execute(f"CREATE TABLE new_bars ({COLUMNS})")
            con.execute(f"INSERT INTO new_bars SELECT * REPLACE (start AT TIME ZONE 'Asia/Kolkata' AS start) "
                        f"FROM read_csv('{path}', header = false, columns = {{{kinds}}})")
            store.put(con, segment, "NIFTY")
    report(store, DAY, expiry=EXPIRY)
    return store
