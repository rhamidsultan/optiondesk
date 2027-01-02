"""Alerts in the database: each event once, by its key; when it was sent, and when the owner had seen it (#229)."""
from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import psycopg
from psycopg.rows import dict_row

INFO, WARNING, CRITICAL = "info", "warning", "critical"
MUTABLE = {"trade": "Sales and purchases", "day": "Result of each day", "ready": "Ready for the next trading day"}
AGAIN = timedelta(minutes=2)  # a critical one that was not seen
LATE = timedelta(minutes=30)  # an older one that could not be sent says nothing new any more
WAITS = (0, 10, 30, 60, 120, 300)  # seconds between two tries
KEPT = timedelta(days=90)
SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  key text NOT NULL UNIQUE,
  kind text NOT NULL,
  level text NOT NULL,
  title text NOT NULL,
  text text NOT NULL,
  made_at timestamptz NOT NULL,
  sent_at timestamptz,
  tried_at timestamptz,
  tries integer NOT NULL DEFAULT 0,
  seen_at timestamptz);
CREATE TABLE IF NOT EXISTS alert_mutes (kind text PRIMARY KEY);
CREATE TABLE IF NOT EXISTS alert_channels (
  name text PRIMARY KEY,
  label text NOT NULL,
  ok_at timestamptz,
  error text NOT NULL DEFAULT '',
  error_at timestamptz);
"""


@dataclass(frozen=True)
class Event:
    """Something worth a message. The same event has the same key whenever it is looked at."""
    key: str
    kind: str
    level: str
    title: str
    text: str


@dataclass(frozen=True)
class Alert:
    id: int
    kind: str
    level: str
    title: str
    text: str
    made_at: datetime
    sent_at: datetime | None
    tries: int
    seen_at: datetime | None


@dataclass(frozen=True)
class Channel:
    name: str
    label: str  # who it reaches; empty = not connected
    ok_at: datetime | None
    error: str
    error_at: datetime | None


def _alert(r: dict[str, Any]) -> Alert:
    return Alert(**{name: r[name] for name in Alert.__dataclass_fields__})


class Alerts:
    def __init__(self, url: str) -> None:
        self._url = url

    @contextmanager
    def _tx(self) -> Iterator[psycopg.Cursor[dict[str, Any]]]:
        with psycopg.connect(self._url, connect_timeout=5) as conn, conn.cursor(row_factory=dict_row) as cur:
            yield cur

    def create_schema(self) -> None:
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(230)")
            cur.execute(SCHEMA)

    def note(self, events: Sequence[Event], now: datetime) -> int:
        """Keeps those that are new; how many were."""
        new = 0
        with self._tx() as cur:
            for e in events:
                cur.execute("INSERT INTO alerts (key, kind, level, title, text, made_at) VALUES "
                            "(%s, %s, %s, %s, %s, %s) ON CONFLICT (key) DO NOTHING",
                            (e.key, e.kind, e.level, e.title, e.text, now))
                new += cur.rowcount
        return new

    def due(self, now: datetime) -> list[Alert]:
        """What is to be sent now, the urgent first."""
        with self._tx() as cur:
            cur.execute("SELECT * FROM alerts WHERE seen_at IS NULL AND kind NOT IN (SELECT kind FROM alert_mutes) AND "
                        "(sent_at IS NULL AND (level = %s OR made_at > %s) OR level = %s AND sent_at <= %s) "
                        "ORDER BY level <> %s, id", (CRITICAL, now - LATE, CRITICAL, now - AGAIN, CRITICAL))
            return [_alert(r) for r in cur.fetchall()
                    if not r["tries"]
                    or now - r["tried_at"] >= timedelta(seconds=WAITS[min(r["tries"], len(WAITS) - 1)])]

    def sent(self, number: int, now: datetime) -> None:
        with self._tx() as cur:
            cur.execute("UPDATE alerts SET sent_at = %s, tries = 0 WHERE id = %s", (now, number))

    def failed(self, number: int, now: datetime) -> None:
        with self._tx() as cur:
            cur.execute("UPDATE alerts SET tries = tries + 1, tried_at = %s WHERE id = %s", (now, number))

    def seen(self, number: int, now: datetime) -> bool:
        with self._tx() as cur:
            cur.execute("UPDATE alerts SET seen_at = %s WHERE id = %s AND seen_at IS NULL", (now, number))
            return cur.rowcount == 1

    def latest(self, most: int = 50) -> list[Alert]:
        with self._tx() as cur:
            cur.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT %s", (most,))
            return [_alert(r) for r in cur.fetchall()]

    def tidy(self, now: datetime) -> None:
        with self._tx() as cur:
            cur.execute("DELETE FROM alerts WHERE made_at < %s", (now - KEPT,))

    # --- what the owner does not want to hear

    def muted(self) -> set[str]:
        with self._tx() as cur:
            cur.execute("SELECT kind FROM alert_mutes")
            return {r["kind"] for r in cur.fetchall()}

    def mute(self, kind: str, on: bool) -> None:
        if kind not in MUTABLE:
            raise ValueError("This cannot be switched off.")
        with self._tx() as cur:
            cur.execute("DELETE FROM alert_mutes WHERE kind = %s", (kind,))
            if on:
                cur.execute("INSERT INTO alert_mutes VALUES (%s)", (kind,))

    # --- the ways to the owner

    def channel(self, name: str, label: str, now: datetime, error: str | None = None) -> None:
        """`error`: what went wrong just now, "" when it worked, None when it was not used."""
        with self._tx() as cur:
            cur.execute("INSERT INTO alert_channels (name, label) VALUES (%s, %s) ON CONFLICT (name) DO UPDATE SET "
                        "label = excluded.label", (name, label))
            if error == "":
                cur.execute("UPDATE alert_channels SET ok_at = %s, error = '' WHERE name = %s", (now, name))
            elif error:
                cur.execute("UPDATE alert_channels SET error = %s, error_at = %s WHERE name = %s", (error, now, name))

    def channels(self) -> dict[str, Channel]:
        with self._tx() as cur:
            cur.execute("SELECT * FROM alert_channels")
            return {r["name"]: Channel(**r) for r in cur.fetchall()}
