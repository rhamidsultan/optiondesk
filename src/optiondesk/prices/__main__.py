"""python -m optiondesk.prices import <incoming> <store>: bring raw price files into the store and check the days."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from optiondesk.prices import importer, quality
from optiondesk.prices.store import INDIA, Store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m optiondesk.prices")
    commands = parser.add_subparsers(dest="command", required=True)
    bring = commands.add_parser("import", help="bring new raw files into the store and check them")
    bring.add_argument("incoming", type=Path)
    bring.add_argument("store", type=Path)
    args = parser.parse_args(argv)
    if not args.incoming.is_dir():
        print(f"There is no folder {args.incoming}.", file=sys.stderr)
        return 2
    store, now = Store(args.store), datetime.now(INDIA)

    def say(text: str) -> None:
        print(text, flush=True)

    try:
        changed = importer.run(args.incoming, store, now, say)
    except importer.ImportFailed as e:
        print(f"Import stopped: {e}", file=sys.stderr)
        return 1
    checked = quality.check(quality.Checker(store), importer.UNDERLYING, changed, say)
    importer.settled(store)  # only now: an import stopped before this checks its days the next time
    if changed or checked:
        log = importer.read_log(store)
        log["last_change"] = {"at": now.isoformat(timespec="seconds"), "days_changed": len(changed),
                              "days_checked": len(checked), "reports": f"dq/{importer.UNDERLYING}"}
        importer.write_json(importer.log_path(store), log)
    say(f"Done: {len(changed)} days changed, {len(checked)} days checked." if changed or checked else
        "Done: nothing new.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
