"""python -m optiondesk.prices import <incoming> <store>: bring raw price files into the store."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from optiondesk.prices import importer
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
    store = Store(args.store)
    try:
        changed = importer.run(args.incoming, store, datetime.now(INDIA), lambda text: print(text, flush=True))
    except importer.ImportFailed as e:
        print(f"Import stopped: {e}", file=sys.stderr)
        return 1
    importer.settled(store)
    print(f"Done: {len(changed)} days changed." if changed else "Done: nothing new.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
