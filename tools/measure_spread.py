"""What an ordinary order costs: half the distance between bid and ask, from one-second recordings (#232).

    python tools/measure_spread.py <folder with one folder a day: NIFTY.csv, <expiry>_<strike><CE|PE>.csv>

Only reads. It follows the two options at the money at 09:20 and at 09:50, of the nearest expiry and of the next,
through the day, as a straddle holds them, also when they are far from the money later. Every five minutes it takes the
first second with a bid and an ask above it. Apart from that it takes the moments in which a leg would be sold again:
the price was 70% above its price at the start and has just fallen 20% below its high. Needs pandas. The result is
written into settings.toml, [fills] market_slippage, by hand.
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BANDS = [0, 20, 50, 100, 150, 200, 300, 400, 5000]


def quotes(path: Path) -> pd.DataFrame:
    seconds = pd.read_csv(path, usecols=["time", "close", "bid", "ask"], parse_dates=["time"]).set_index("time")
    good = (seconds.bid > 0) & (seconds.ask > seconds.bid)
    return seconds.assign(half=((seconds.ask - seconds.bid) / 2).where(good))


def one_day(folder: Path) -> list[dict]:
    day, out = folder.name, []
    index = pd.read_csv(folder / "NIFTY.csv", usecols=["time", "close"], parse_dates=["time"]).set_index("time").close
    expiries = sorted({p.name[:10] for p in folder.glob("????-??-??_*.csv")} - {""})
    for start in ("09:20", "09:50"):
        spot = index.asof(pd.Timestamp(f"{day} {start}"))
        if np.isnan(spot):
            continue
        strike = round(spot / 50) * 50
        for number, expiry in enumerate([e for e in expiries if e >= day][:2]):
            for right in ("CE", "PE"):
                path = folder / f"{expiry}_{strike}{right}.csv"
                if not path.exists():
                    continue
                held = quotes(path).loc[f"{day} {start}":f"{day} 15:20"]
                kind = {"day": day, "start": start, "next": number, "expires": expiry == day}
                for at in pd.date_range(f"{day} {start}", f"{day} 15:15", freq="5min"):
                    near = held.loc[at:at + pd.Timedelta(seconds=9)].dropna(subset=["half"])
                    if len(near):
                        out.append({**kind, "what": "5 minutes", "clock": f"{at:%H:%M}", "price": near.close.iloc[0],
                                    "half": near.half.iloc[0], "away": abs(index.asof(at) - strike)})
                high, sold = 0.0, held.close.iloc[0] if len(held) else np.nan
                for at, price, half in zip(held.index, held.close, held.half, strict=True):
                    if high and price <= 0.8 * high:
                        if not np.isnan(half):
                            out.append({**kind, "what": "sold again", "clock": f"{at:%H:%M}", "price": price,
                                        "half": half, "away": abs(index.asof(at) - strike)})
                        high, sold = 0.0, price
                    elif high or price >= 1.7 * sold:
                        high = max(high, price)
    return out


def told(name: str, groups) -> None:
    print(f"\n{name}\n" + groups.half.agg(["count", "mean", "median", lambda h: h.quantile(0.9), "max"]).set_axis(
        ["count", "mean", "median", "90%", "max"], axis=1).round(3).to_string())


def main(argv: list[str]) -> int:
    folders = sorted(p for p in Path(argv[0]).iterdir() if re.fullmatch(r"\d{4}-\d\d-\d\d", p.name))
    found = pd.DataFrame([row for folder in folders for row in one_day(folder)])
    band = pd.cut(found.price, BANDS)
    calm = found.what == "5 minutes"
    print(f"{found.day.nunique()} days, {found.day.min()} to {found.day.max()}")
    told("Every five minutes, by premium", found[calm].groupby(band[calm], observed=True))
    told("When a leg would be sold again, by premium", found[~calm].groupby(band[~calm], observed=True))
    told("Points from the money", found[calm].groupby([band[calm], pd.cut(found.away[calm], [-1, 50, 150, 300, 9999])],
                                                      observed=True))
    told("Month", found[calm].groupby([band[calm], found.day[calm].str[:7]], observed=True))
    told("09:20, 09:50, 15:15", found[calm & found.clock.isin(["09:20", "09:50", "15:15"])].groupby("clock"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
