"""The key of the server that sends today's prices (PBI P-01, #88); deploy/feed.sh runs it in the app container.

    python -m optiondesk.paper.admin new | show | remove

There is one key at a time. It opens one door only: handing in minutes of prices (`/api/feed`).
"""
from __future__ import annotations

import hashlib
import re
import secrets
import sys
from datetime import UTC, datetime

import psycopg

from optiondesk import env
from optiondesk.auth import settings
from optiondesk.prices.store import INDIA

SCHEMA = """CREATE TABLE IF NOT EXISTS feed_key (
  only_row boolean PRIMARY KEY DEFAULT true CHECK (only_row),
  key_hash bytea NOT NULL,
  made_at timestamptz NOT NULL,
  used_at timestamptz)"""
USAGE = "use: new | show | remove"


def _hash(key: str) -> bytes:
    return hashlib.sha256(key.encode("utf-8", "surrogatepass")).digest()


class FeedKey:
    def __init__(self, url: str) -> None:
        self._url = url

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self._url, connect_timeout=5)

    def create_schema(self) -> None:
        with self._connect() as con:
            con.execute("SELECT pg_advisory_xact_lock(88)")
            con.execute(SCHEMA)

    def new(self) -> str:
        """A new key; the one before stops working. Only its hash is kept."""
        key = secrets.token_urlsafe(32)
        with self._connect() as con:
            con.execute("INSERT INTO feed_key (key_hash, made_at) VALUES (%s, %s) ON CONFLICT (only_row) DO UPDATE SET "
                        "key_hash = excluded.key_hash, made_at = excluded.made_at, used_at = NULL",
                        (_hash(key), datetime.now(UTC)))
        return key

    def opens(self, key: str) -> bool:
        if not re.fullmatch(r"[\w-]{43}", key, re.ASCII):
            return False  # without asking the database
        with self._connect() as con:
            return con.execute("UPDATE feed_key SET used_at = %s WHERE key_hash = %s",
                               (datetime.now(UTC), _hash(key))).rowcount == 1

    def remove(self) -> bool:
        with self._connect() as con:
            return con.execute("DELETE FROM feed_key").rowcount == 1

    def times(self) -> tuple[datetime, datetime | None] | None:
        """(made, last used) of the key there is."""
        try:
            with self._connect() as con:
                row = con.execute("SELECT made_at, used_at FROM feed_key").fetchone()
        except psycopg.errors.UndefinedTable:  # a new server: its table is made when the app has started
            return None
        return (row[0], row[1]) if row else None


def main(argv: list[str]) -> int:
    cfg = settings.load(env.current())
    if cfg is None:
        print("there is no database here", file=sys.stderr)
        return 1
    key = FeedKey(cfg.database_url)
    key.create_schema()
    match argv:
        case ["new"]:
            print(key.new())  # nothing else: deploy/forward-prices.command passes it on without showing it
        case ["show"]:
            times = key.times()
            if not times:
                print("No key: nobody can send prices.")
            else:
                made, used = (t and f"{t.astimezone(INDIA):%d %b %Y %H:%M} IST" for t in times)
                print(f"Key made {made}, last used {used or 'never'}.")
        case ["remove"]:
            print("The key is removed: nobody can send prices." if key.remove() else "There was no key.")
        case _:
            print(USAGE, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
