"""What is known about the backups (P-27, #116). deploy/backup.sh makes them and writes this table; the app reads it."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import psycopg

COLUMNS = ("name text PRIMARY KEY, made_at timestamptz NOT NULL DEFAULT now(), bytes bigint NOT NULL, "
           "sha256 text NOT NULL, sent_at timestamptz, rehearsed_at timestamptz")  # as in deploy/backup.sh


@dataclass(frozen=True)
class State:
    """When the newest backup was made, when the newest of those on the Mac was made, and the last rehearsal."""
    made: datetime
    safe: datetime | None
    rehearsed: datetime | None


class Backups:
    def __init__(self, url: str) -> None:
        self._url = url

    def state(self) -> State | None:
        """None: no backup was ever made here."""
        with psycopg.connect(self._url, connect_timeout=5) as con:
            there = con.execute("SELECT to_regclass('public.backups')").fetchone()
            if not there or not there[0]:
                return None
            row = con.execute("SELECT max(made_at), max(made_at) FILTER (WHERE sent_at IS NOT NULL), max(rehearsed_at) "
                              "FROM backups").fetchone()
        return State(*row) if row and row[0] else None
