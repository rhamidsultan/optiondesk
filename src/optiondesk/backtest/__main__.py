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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m optiondesk.backtest")
    parser.add_argument("store", type=Path)
    parser.add_argument("--from", dest="first", type=parse_date, required=True)
    parser.add_argument("--to", dest="last", type=parse_date, required=True)
    parser.add_argument("--spec", type=Path, help="a spec file; without it the defaults of docs/STRATEGY.md")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        spec = read(args.spec) if args.spec else Spec()
        store, days = Store(args.store), []
        for day in Backtest(store, spec).run(args.first, args.last):
            days.append(day)
            print(line(day), flush=True)
    except (OSError, SpecError, RuleMissing) as e:
        print(f"Stopped: {e}", file=sys.stderr)
        return 1
    traded = [d for d in days if d.state == TRADED]
    print(f"{len(traded)} of {len(days)} days traded, net {sum(d.net for d in traded) / 100:,.2f} rupees after "
          f"{sum(d.charges for d in traded) / 100:,.2f} of charges")
    if args.out:
        args.out.write_text(as_text(days))
    looked, wrong = differences(store, spec, settings.fills(), days)
    print(f"second calculation: {looked - len({d.day for d in wrong})} of {looked} days agree")
    for d in wrong:
        print(f"  {d.day} {d.right}: {d.engine} here, {d.plain} there: {d.trades}")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
