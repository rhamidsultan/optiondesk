"""Each program of the product says regularly that it is there (#101, #104): `Beats(url).tell("backtest")`."""
from __future__ import annotations

from datetime import UTC, datetime

import psycopg

SCHEMA = "CREATE TABLE IF NOT EXISTS beats (part text PRIMARY KEY, at timestamptz NOT NULL)"


class Beats:
    def __init__(self, url: str) -> None:
        self._url = url

    def create_schema(self) -> None:
        with psycopg.connect(self._url, connect_timeout=5) as con:
            con.execute("SELECT pg_advisory_xact_lock(229)")
            con.execute(SCHEMA)

    def tell(self, part: str) -> None:
        with psycopg.connect(self._url, connect_timeout=5) as con:
            con.execute("INSERT INTO beats VALUES (%s, %s) ON CONFLICT (part) DO UPDATE SET at = excluded.at",
                        (part, datetime.now(UTC)))

    def all(self) -> dict[str, datetime]:
        with psycopg.connect(self._url, connect_timeout=5) as con:
            return {part: at for part, at in con.execute("SELECT part, at FROM beats").fetchall()}
