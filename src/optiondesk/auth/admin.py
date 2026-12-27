"""Passkeys from the server's command line (PBI B-19 AC2, AC7); deploy/passkey.sh runs it in the app container.

    python -m optiondesk.auth.admin add | list | remove <number>
"""
from __future__ import annotations

import sys
from zoneinfo import ZoneInfo

from optiondesk import env
from optiondesk.auth import settings
from optiondesk.auth.store import Store

OWNER = "owner"  # one user until B-20
_IST = ZoneInfo("Asia/Kolkata")
USAGE = "use: add | list | remove <number>"


def main(argv: list[str]) -> int:
    cfg = settings.load(env.current())
    if cfg is None:
        print("sign-in is not set up here (no database)", file=sys.stderr)
        return 1
    store = Store(cfg.database_url)
    store.create_schema()
    match argv:
        case ["add"]:
            print("Open this link on the device you want to add. It works once, for 15 minutes,\n"
                  "and cancels any earlier link:\n")
            print(f"  {cfg.origin}/enrol#{store.new_link(OWNER)}\n")
            print("Do not share it: whoever opens it first can sign in.")
        case ["list"]:
            keys = store.passkeys()
            for k in keys:
                print(f"{k.id}  {k.device}  added {k.created_at.astimezone(_IST):%d %b %Y %H:%M} IST, "
                      f"last used {k.last_used_at.astimezone(_IST):%d %b %Y %H:%M} IST")
            if not keys:
                print("No passkeys yet.")
        case ["remove", number] if number.isascii() and number.isdigit():
            if not store.remove_passkey(int(number)):
                print(f"There is no passkey {number}. See: list", file=sys.stderr)
                return 1
            print(f"Passkey {number} is removed, and every session made with it has ended.")
            print("A passkey saved in iCloud Keychain is shared by your Apple devices: they need a new link too (add).")
        case _:
            print(USAGE, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
