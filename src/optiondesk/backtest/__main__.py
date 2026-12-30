"""python -m optiondesk.backtest <store> --from 2026-01-01 --to 2026-12-29 [--spec file] [--out file]: the straddle on
stored prices, a line for each day; then a second calculation of a sample of them. `--out` keeps every trade, as one
JSON object a day."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from optiondesk import settings
from optiondesk.backtest.engine import TRADED, Backtest, Day, as_text
from optiondesk.backtest.leg import REENTERED, STOPPED
from optiondesk.backtest.recheck import differences
from optiondesk.backtest.results import Figures, Group, figures
from optiondesk.prices.quality import stored_days
from optiondesk.prices.store import Store
from optiondesk.reference import parse_date
from optiondesk.rules import RuleMissing
from optiondesk.spec import Spec, SpecError, read


def line(day: Day) -> str:
    if day.state != TRADED:
        return f"{day.date}  left: {day.reason}"
    stops, again = (sum(t.reason == kind for t in day.trades) for kind in (STOPPED, REENTERED))
    return (f"{day.date}  {day.strike} exp {day.expiry}  net {day.net / 100:>10,.2f}  charges "
            f"{day.charges / 100:>7,.2f}  stops {stops}  re-entries {again}")


def summary(f: Figures) -> list[str]:
    def rupees(paise: int) -> str:
        return f"{paise / 100:,.2f}"

    def groups(name: str, found: dict[str, Group]) -> str:
        return f"by {name}: " + ", ".join(f"{k} {rupees(g.net)} ({g.days})" for k, g in found.items())

    out = [f"{f.traded} of {f.listed} days traded, net {rupees(f.net)} rupees after {rupees(f.charges)} of charges; "
           f"slippage in it {rupees(f.slippage)}",
           f"left alone: {f.filtered} by a day filter, {f.unusable} for want of prices or rules"]
    if f.traded:
        fall = f"{rupees(f.drawdown.amount)}, from {f.drawdown.top or 'the start'} to {f.drawdown.bottom}"
        out += [f"won {f.won} days ({f.win_rate:.1f}%), average win {rupees(f.average_win)}, average loss "
                f"{rupees(f.average_loss)}, average day {rupees(f.average)}",
                f"deepest fall {fall if f.drawdown.amount else 'none'}",
                f"stops {f.stops}, re-entries {f.reentries}, which made {rupees(f.reentered)}",
                *(groups(name, found) for name, found in (
                    ("year", f.by_year), ("month", f.by_month), ("weekday", f.by_weekday),
                    ("days to expiry", f.by_expiry), ("re-entries", f.by_reentries), ("event", f.by_event))),
                f"on {f.guesses} days the order inside a minute decided something; {f.narrow} days are priced from "
                "TrueData alone"]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m optiondesk.backtest")
    parser.add_argument("store", type=Path)
    parser.add_argument("--from", dest="first", type=parse_date, required=True)
    parser.add_argument("--to", dest="last", type=parse_date, required=True)
    parser.add_argument("--spec", type=Path, help="a spec file; without it the defaults of docs/STRATEGY.md")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.last < args.first:
        parser.error("--to must not be before --from")
    if args.out and not args.out.parent.is_dir():
        parser.error(f"--out: there is no folder {args.out.parent}")
    try:
        spec = read(args.spec) if args.spec else Spec()
        store, days = Store(args.store), []
        if not stored_days(store, spec.underlying):
            print(f"Stopped: there are no prices of {spec.underlying} in {args.store}", file=sys.stderr)
            return 1
        for day in Backtest(store, spec).run(args.first, args.last):
            days.append(day)
            print(line(day), flush=True)
    except (OSError, SpecError, RuleMissing) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1
    if not days:
        print("There is no trading day in that time.")
        return 0
    print("\n".join(summary(figures(days))))
    print("Price bands of the exchange: not known, so no stop was held below one.")
    if args.out:
        try:
            args.out.write_text(as_text(days))
        except OSError as e:
            print(f"The trades could not be kept: {e}", file=sys.stderr)
            return 1
    looked, wrong = differences(store, spec, settings.fills(), days)
    print(f"second calculation: {looked - len({d.day for d in wrong})} of {looked} days agree")
    for d in wrong:
        print(f"  {d.day} {d.what}: {d.engine} here, {d.plain} there: {d.trades}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
