"""Writes made-up raw price files of two days in the form of TrueData's, for the CI jobs that run the app in containers:

    python3 tests/raw_prices.py <folder>

It needs only Python itself. The prices move and fit each other, so the days are complete.
"""
from __future__ import annotations

import gzip
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

DAYS = (date(2026, 1, 21), date(2026, 1, 22))
EXPIRIES = (date(2026, 1, 27), date(2026, 2, 3))
STRIKES = range(23_100, 23_950, 50)


def index(day: date, minute: int) -> float:
    return 23_510 + 60 * math.sin(minute / 60 + day.day)


def option(day: date, minute: int, expiry: date, strike: int, right: str) -> float:
    spot, days_left = index(day, minute), (expiry - day).days + 1 - minute / 375
    worth = max(spot - strike, 0) if right == "CE" else max(strike - spot, 0)
    return worth + 40 * math.sqrt(days_left) * math.exp(-abs(spot - strike) / 400)


def write(path: Path, day_prices: list[tuple[date, list[float]]], step: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["timestamp,open,high,low,close,volume,oi"]
    for day, prices in day_prices:
        start = datetime(day.year, day.month, day.day, 9, 15)
        last = prices[0]
        for i, price in enumerate(prices):
            a, b = (round(round(p / step) * step, 2) for p in (last, price))
            lines.append(f"{start + timedelta(minutes=i)},{a},{max(a, b)},{min(a, b)},{b},650,130000")
            last = price
    path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))


def main(folder: str) -> None:
    truedata = Path(folder) / "truedata"
    minutes = range(375)
    write(truedata / "underlying" / "NIFTY_50_1min.csv.gz", [(d, [index(d, m) for m in minutes]) for d in DAYS], 0.05)
    write(truedata / "underlying" / "INDIA_VIX_1min.csv.gz",
          [(d, [13 + math.sin(m / 50) for m in minutes]) for d in DAYS], 0.0025)
    for expiry in EXPIRIES:
        for strike in STRIKES:
            for right in ("CE", "PE"):
                write(truedata / "options" / "NIFTY" / str(expiry) / f"{strike}{right}.csv.gz",
                      [(d, [option(d, m, expiry, strike, right) for m in minutes]) for d in DAYS], 0.05)


if __name__ == "__main__":
    main(sys.argv[1])
