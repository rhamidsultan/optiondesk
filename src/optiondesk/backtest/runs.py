"""Stored runs of the backtest over many days (PBI B-18, #41, with B-02, #25; BT-09, BT-14).

    runs = Runs(url)
    number = runs.ask(Spec(), first, last, prices=..., version=..., commit=...)
    runs.get(number).state, runs.days(number)

The page asks for a run; the worker (`optiondesk.backtest.worker`) takes the oldest one and stores it day by day, so a
run that was interrupted goes on after its last finished day. A run keeps the settings, the prices and the version it
was made with. Nothing in it changes afterwards: another setting is another run.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row

from optiondesk.backtest.engine import Day
from optiondesk.build import build_info
from optiondesk.prices import importer
from optiondesk.prices.quality import basis
from optiondesk.prices.store import Store
from optiondesk.spec import Spec, load

WAITING, RUNNING, DONE, FAILED, STOPPED = "waiting", "running", "done", "failed", "stopped"
MOST_WAITING = 5
MOST_TRIES = 3  # of one day; after that the run has failed
STUCK = f"The worker ended {MOST_TRIES} times in the same place without saying why."
DIFFERENT = "; different: "  # in the note of a run that is done: "18 of 20; different: 2026-10-07, 2026-11-12"
SCHEMA = """
CREATE TABLE IF NOT EXISTS backtest_runs (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  spec text NOT NULL,
  first_day date NOT NULL,
  last_day date NOT NULL,
  prices text NOT NULL,
  version text NOT NULL,
  commit_id text NOT NULL,
  state text NOT NULL,
  note text NOT NULL DEFAULT '',
  asked_at timestamptz NOT NULL,
  started_at timestamptz,
  ended_at timestamptz,
  days_all integer,
  days_done integer NOT NULL DEFAULT 0,
  tries integer NOT NULL DEFAULT 0,
  net bigint NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS backtest_days (
  run_id bigint NOT NULL REFERENCES backtest_runs ON DELETE CASCADE,
  day date NOT NULL,
  result text NOT NULL,
  PRIMARY KEY (run_id, day));
ALTER TABLE backtest_runs ADD COLUMN IF NOT EXISTS series bigint;
ALTER TABLE backtest_runs ADD COLUMN IF NOT EXISTS varied text NOT NULL DEFAULT '';
"""


class CannotRun(ValueError):
    """The run is refused; the message is for the owner."""


@dataclass(frozen=True)
class Run:
    id: int
    spec_text: str
    first: date
    last: date
    prices: str  # names the stored prices and the check they went through
    version: str
    commit: str
    state: str
    note: str  # why it failed, or how the second calculation came out
    asked_at: datetime
    started_at: datetime | None
    ended_at: datetime | None
    days_all: int | None  # trading days in it; known once it has started
    days_done: int
    net: int  # paise so far
    series: int | None = None  # runs that try values of one setting together: the number of the first of them
    varied: str = ""  # that setting

    @property
    def spec(self) -> Spec:
        return load(self.spec_text)

    @property
    def second(self) -> tuple[int, list[date]]:
        """Of a run that is done: how many days were calculated a second time, and those that came out differently."""
        counts, _, days = self.note.partition(DIFFERENT)
        return int(counts.split(" of ")[1]), [date.fromisoformat(d) for d in days.split(", ") if d]


def price_version(store: Store) -> str:
    """Changes whenever other prices were imported, they were checked in another way, or days that waited for their
    check got it."""
    log = importer.read_log(store)
    units = {key: unit["sha256"] for key, unit in log["units"].items()}
    return hashlib.sha256(json.dumps([basis(), units, log.get("to_check", [])], sort_keys=True).encode()
                          ).hexdigest()[:16]


def outdated(run: Run, store: Store) -> bool:
    """Whether the same question could be answered differently now."""
    return (run.prices, run.version, run.commit) != (price_version(store), *build_info())


def _run(row: dict[str, Any]) -> Run:
    return Run(row["id"], row["spec"], row["first_day"], row["last_day"], row["prices"], row["version"],
               row["commit_id"], row["state"], row["note"], row["asked_at"], row["started_at"], row["ended_at"],
               row["days_all"], row["days_done"], row["net"], row["series"], row["varied"])


class Runs:
    def __init__(self, url: str, now: Callable[[], datetime] | None = None) -> None:
        self._url, self.now = url, now or (lambda: datetime.now(UTC))

    @contextmanager
    def _tx(self) -> Iterator[psycopg.Cursor[dict[str, Any]]]:
        with psycopg.connect(self._url, connect_timeout=5) as conn, conn.cursor(row_factory=dict_row) as cur:
            yield cur

    def create_schema(self) -> None:
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(41)")  # two at once would both try to create the tables
            cur.execute(SCHEMA)

    # --- for the page

    def ask(self, spec: Spec, first: date, last: date, *, prices: str, version: str, commit: str) -> int:
        return self.ask_several([spec], "", first, last, prices=prices, version=version, commit=commit)

    def ask_several(self, specs: list[Spec], varied: str, first: date, last: date, *, prices: str, version: str,
                    commit: str) -> int:
        """Runs over the same days that differ in the setting `varied` (#215); the number of the first. They
        count as one in the queue."""
        if first > last:
            raise CannotRun("The first day must not be after the last day.")
        with self._tx() as cur:
            cur.execute("LOCK TABLE backtest_runs IN SHARE ROW EXCLUSIVE MODE")
            cur.execute("SELECT count(DISTINCT coalesce(series, id)) AS n FROM backtest_runs WHERE state = %s",
                        (WAITING,))
            if (cur.fetchone() or {"n": 0})["n"] >= MOST_WAITING:
                raise CannotRun(f"{MOST_WAITING} runs are waiting already. Let one end first, or stop one.")
            numbers: list[int] = []
            for spec in specs:
                cur.execute("INSERT INTO backtest_runs (spec, first_day, last_day, prices, version, commit_id, state, "
                            "asked_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                            (spec.text(), first, last, prices, version, commit, WAITING, self.now()))
                row = cur.fetchone()
                assert row
                numbers.append(int(row["id"]))
            if varied:
                cur.execute("UPDATE backtest_runs SET series = %s, varied = %s WHERE id = ANY(%s)",
                            (numbers[0], varied, numbers))
            return numbers[0]

    def series(self, number: int) -> list[Run]:
        """In the order in which their values were asked for."""
        with self._tx() as cur:
            cur.execute("SELECT * FROM backtest_runs WHERE series = %s ORDER BY id", (number,))
            return [_run(r) for r in cur.fetchall()]

    def stop_series(self, number: int) -> bool:
        with self._tx() as cur:
            cur.execute("UPDATE backtest_runs SET state = %s, ended_at = %s WHERE series = %s "
                        "AND state IN (%s, %s)",
                        (STOPPED, self.now(), number, WAITING, RUNNING))
            return cur.rowcount > 0

    def delete_series(self, number: int) -> bool:
        """Only when all of them have ended."""
        with self._tx() as cur:
            cur.execute("DELETE FROM backtest_runs WHERE series = %s AND NOT EXISTS (SELECT 1 FROM backtest_runs "
                        "WHERE series = %s AND state IN (%s, %s))", (number, number, WAITING, RUNNING))
            return cur.rowcount > 0

    def all(self, most: int = 50) -> list[Run]:
        """The newest first; those of a series count as one of the `most`."""
        with self._tx() as cur:
            cur.execute("SELECT * FROM backtest_runs WHERE coalesce(series, id) IN (SELECT coalesce(series, id) FROM "
                        "backtest_runs GROUP BY 1 ORDER BY max(id) DESC LIMIT %s) ORDER BY id DESC", (most,))
            return [_run(r) for r in cur.fetchall()]

    def last_done(self) -> Run | None:
        """The newest finished one that was asked for alone."""
        with self._tx() as cur:
            cur.execute("SELECT * FROM backtest_runs WHERE state = %s AND series IS NULL ORDER BY id DESC LIMIT 1",
                        (DONE,))
            row = cur.fetchone()
            return _run(row) if row else None

    def get(self, number: int) -> Run | None:
        with self._tx() as cur:
            cur.execute("SELECT * FROM backtest_runs WHERE id = %s", (number,))
            row = cur.fetchone()
            return _run(row) if row else None

    def ahead(self, number: int) -> int:
        """Runs that come before this one."""
        with self._tx() as cur:
            cur.execute("SELECT count(*) AS n FROM backtest_runs WHERE state IN (%s, %s) AND id < %s",
                        (WAITING, RUNNING, number))
            return int((cur.fetchone() or {"n": 0})["n"])

    def days(self, number: int) -> list[Day]:
        with self._tx() as cur:
            cur.execute("SELECT result FROM backtest_days WHERE run_id = %s ORDER BY day", (number,))
            return [Day.from_json(json.loads(r["result"])) for r in cur.fetchall()]

    def stop(self, number: int) -> bool:
        with self._tx() as cur:
            cur.execute("UPDATE backtest_runs SET state = %s, ended_at = %s WHERE id = %s AND state IN (%s, %s)",
                        (STOPPED, self.now(), number, WAITING, RUNNING))
            return cur.rowcount == 1

    def delete(self, number: int) -> bool:
        with self._tx() as cur:
            cur.execute("DELETE FROM backtest_runs WHERE id = %s", (number,))
            return cur.rowcount == 1

    # --- for the worker

    @contextmanager
    def only_worker(self) -> Iterator[bool]:
        """False if another worker holds the place, for example the one of a version that is just being replaced."""
        with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn:
            row = conn.execute("SELECT pg_try_advisory_lock(4118)").fetchone()
            yield bool(row and row[0])

    def take(self) -> Run | None:
        """The run to work on: one that was interrupted, or the oldest that waits. One that ends the worker again and
        again in the same place has failed, or it would keep the others waiting for ever."""
        with self._tx() as cur:
            cur.execute("UPDATE backtest_runs SET state = %s, note = %s, ended_at = %s WHERE state = %s "
                        "AND tries >= %s", (FAILED, STUCK, self.now(), RUNNING, MOST_TRIES))
            cur.execute("UPDATE backtest_runs SET state = %s, tries = tries + 1, started_at = coalesce(started_at, %s) "
                        "WHERE id = (SELECT id FROM backtest_runs WHERE state IN (%s, %s) ORDER BY state = %s DESC, id "
                        "LIMIT 1 FOR UPDATE) RETURNING *", (RUNNING, self.now(), RUNNING, WAITING, RUNNING))
            row = cur.fetchone()
            return _run(row) if row else None

    def begin_again(self, number: int, *, prices: str, version: str, commit: str) -> None:
        """Forget the days of a run that was interrupted: its prices or the app changed meanwhile, and one run must
        not mix two of either."""
        with self._tx() as cur:
            cur.execute("DELETE FROM backtest_days WHERE run_id = %s", (number,))
            cur.execute("UPDATE backtest_runs SET days_done = 0, net = 0, prices = %s, version = %s, commit_id = %s "
                        "WHERE id = %s", (prices, version, commit, number))

    def finished(self, number: int) -> set[date]:
        with self._tx() as cur:
            cur.execute("SELECT day FROM backtest_days WHERE run_id = %s", (number,))
            return {r["day"] for r in cur.fetchall()}

    def expect(self, number: int, days: int) -> None:
        with self._tx() as cur:
            cur.execute("UPDATE backtest_runs SET days_all = %s WHERE id = %s", (days, number))

    def add(self, number: int, day: Day) -> bool:
        """Store a day; False if the run was stopped or deleted meanwhile, and nothing is stored."""
        with self._tx() as cur:
            cur.execute("UPDATE backtest_runs SET days_done = days_done + 1, tries = 0, net = net + %s "
                        "WHERE id = %s AND state = %s", (day.net, number, RUNNING))
            if cur.rowcount != 1:
                return False
            cur.execute("INSERT INTO backtest_days (run_id, day, result) VALUES (%s, %s, %s)",
                        (number, day.date, json.dumps(day.as_json(), sort_keys=True)))
            return True

    def end(self, number: int, state: str, note: str) -> None:
        with self._tx() as cur:
            cur.execute("UPDATE backtest_runs SET state = %s, note = %s, ended_at = %s WHERE id = %s AND state = %s",
                        (state, note, self.now(), number, RUNNING))
