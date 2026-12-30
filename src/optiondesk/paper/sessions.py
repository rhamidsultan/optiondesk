"""Paper sessions in the database (PBI P-03, #90, with P-05, #92; TRD-01).

    sessions = Sessions(url)
    number = sessions.start("Straddle", spec, at=feed.now(), ...)
    sessions.close(number, ("CE",), at=feed.now())     # the owner closes the call
    sessions.stop(number, at=feed.now())

What the owner decided is stored: the settings, when it was started and stopped, what he closed by hand and when. What
the strategy did is worked out from that and from the stored prices (`runner`), again and again with the same outcome,
so a restart can neither lose nor repeat a trade. The outcome of each day is kept for the pages; once a day is over it
is never worked out again.
"""
from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row

from optiondesk.backtest.cycle import RIGHTS
from optiondesk.backtest.engine import ByHand, Day
from optiondesk.prices.store import INDIA
from optiondesk.spec import Spec, load

RUNNING, STOPPED = "running", "stopped"
MOST_SESSIONS = 10  # at the same time
SCHEMA = """
CREATE TABLE IF NOT EXISTS paper_sessions (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL,
  spec text NOT NULL,
  version text NOT NULL,
  commit_id text NOT NULL,
  started_at timestamptz NOT NULL,
  stopped_at timestamptz,
  fault text NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS paper_orders (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  session_id bigint NOT NULL REFERENCES paper_sessions ON DELETE CASCADE,
  at timestamptz NOT NULL,
  rights text NOT NULL);
CREATE TABLE IF NOT EXISTS paper_days (
  session_id bigint NOT NULL REFERENCES paper_sessions ON DELETE CASCADE,
  day date NOT NULL,
  until timestamptz NOT NULL,
  over boolean NOT NULL,
  left_out text NOT NULL,
  result text NOT NULL,
  legs text NOT NULL,
  build text NOT NULL,
  feed text NOT NULL,
  remark text NOT NULL,
  compared text NOT NULL DEFAULT '',
  compared_with text NOT NULL DEFAULT '',
  PRIMARY KEY (session_id, day));
CREATE TABLE IF NOT EXISTS paper_feed (
  only_row boolean PRIMARY KEY DEFAULT true CHECK (only_row),
  name text NOT NULL,
  began_at timestamptz NOT NULL,
  market_time timestamptz NOT NULL,
  until timestamptz,
  seen_at timestamptz NOT NULL);
"""


class Refused(ValueError):
    """What the owner asked is not possible; the message is for him."""


@dataclass(frozen=True)
class Session:
    id: int
    name: str
    spec: Spec
    version: str
    commit: str
    started_at: datetime
    stopped_at: datetime | None
    fault: str = ""  # why it could not be worked out just now

    @property
    def state(self) -> str:
        return STOPPED if self.stopped_at else RUNNING


@dataclass(frozen=True)
class OpenLeg:
    """An option that is sold right now."""
    right: str
    sold: Decimal
    stop: Decimal
    last: Decimal


@dataclass(frozen=True)
class PaperDay:
    session: int
    until: datetime  # worked out with the prices up to here
    over: bool
    day: Day
    legs: tuple[OpenLeg, ...]
    left_out: str  # why it does not count, or nothing
    build: str  # version and commit of the app that worked it out
    feed: str  # "live", or which stored day was shown again
    remark: str = ""  # how it came about, when not minute by minute
    compared: str = ""  # what the backtest of that day says, once its prices are checked


@dataclass(frozen=True)
class Seen:
    """The feed as the runner last saw it."""
    name: str
    began_at: datetime
    now: datetime
    until: datetime | None
    seen_at: datetime


def _session(r: dict[str, Any]) -> Session:
    return Session(r["id"], r["name"], load(r["spec"]), r["version"], r["commit_id"], _india(r["started_at"]),
                   r["stopped_at"] and _india(r["stopped_at"]), r["fault"])


def _india(moment: datetime) -> datetime:
    return moment.astimezone(INDIA)


def _day(r: dict[str, Any]) -> PaperDay:
    legs = tuple(OpenLeg(leg["right"], *(Decimal(leg[k]) for k in ("sold", "stop", "last")))
                 for leg in json.loads(r["legs"]))
    return PaperDay(r["session_id"], _india(r["until"]), r["over"], Day.from_json(json.loads(r["result"])), legs,
                    r["left_out"], r["build"], r["feed"], r["remark"], r["compared"])


class Sessions:
    def __init__(self, url: str) -> None:
        self._url = url

    @contextmanager
    def _tx(self) -> Iterator[psycopg.Cursor[dict[str, Any]]]:
        with psycopg.connect(self._url, connect_timeout=5) as conn, conn.cursor(row_factory=dict_row) as cur:
            yield cur

    def create_schema(self) -> None:
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(90)")  # two at once would both try to create the tables
            cur.execute(SCHEMA)

    # --- what the owner decides

    def start(self, name: str, spec: Spec, *, at: datetime, version: str, commit: str) -> int:
        with self._tx() as cur:
            cur.execute("LOCK TABLE paper_sessions IN SHARE ROW EXCLUSIVE MODE")
            cur.execute("SELECT count(*) AS n FROM paper_sessions WHERE stopped_at IS NULL")
            if (cur.fetchone() or {"n": 0})["n"] >= MOST_SESSIONS:
                raise Refused(f"{MOST_SESSIONS} paper sessions are running already. Stop one first.")
            cur.execute("INSERT INTO paper_sessions (name, spec, version, commit_id, started_at) VALUES "
                        "(%s, %s, %s, %s, %s) RETURNING id", (name, spec.text(), version, commit, at))
            row = cur.fetchone()
            assert row
            return int(row["id"])

    def close(self, number: int, rights: Sequence[str], *, at: datetime) -> None:
        """Buy these options back at the next price and do not sell them again that day."""
        if not rights or not set(rights) <= set(RIGHTS):
            raise Refused("Choose the call, the put or both.")
        with self._tx() as cur:
            cur.execute("SELECT id FROM paper_sessions WHERE id = %s FOR NO KEY UPDATE", (number,))
            if cur.fetchone() is None:
                raise Refused("There is no such session.")
            self._order(cur, number, rights, at)

    def stop(self, number: int, *, at: datetime) -> bool:
        """Close what is open and sell nothing from tomorrow on; False if it was stopped before."""
        with self._tx() as cur:
            cur.execute("UPDATE paper_sessions SET stopped_at = %s WHERE id = %s AND stopped_at IS NULL", (at, number))
            if cur.rowcount != 1:
                return False
            self._order(cur, number, RIGHTS, at)
            return True

    @staticmethod
    def _order(cur: psycopg.Cursor[dict[str, Any]], number: int, rights: Sequence[str], at: datetime) -> None:
        """Never earlier than what was worked out already: an order changes only what comes after it."""
        cur.execute("SELECT max(until) AS until FROM paper_days WHERE session_id = %s", (number,))
        done = (cur.fetchone() or {"until": None})["until"]
        at = max(at, done) if done and done.astimezone(INDIA).date() == at.astimezone(INDIA).date() else at
        cur.execute("INSERT INTO paper_orders (session_id, at, rights) VALUES (%s, %s, %s)",
                    (number, at, " ".join(sorted(rights))))

    # --- looking

    def all(self) -> list[Session]:
        """The running ones first, the newest first."""
        with self._tx() as cur:
            cur.execute("SELECT * FROM paper_sessions ORDER BY stopped_at IS NOT NULL, id DESC")
            return [_session(r) for r in cur.fetchall()]

    def get(self, number: int) -> Session | None:
        with self._tx() as cur:
            cur.execute("SELECT * FROM paper_sessions WHERE id = %s", (number,))
            row = cur.fetchone()
            return _session(row) if row else None

    def days(self, number: int) -> list[PaperDay]:
        with self._tx() as cur:
            cur.execute("SELECT * FROM paper_days WHERE session_id = %s ORDER BY day", (number,))
            return [_day(r) for r in cur.fetchall()]

    def day(self, number: int, day: date) -> PaperDay | None:
        with self._tx() as cur:
            cur.execute("SELECT * FROM paper_days WHERE session_id = %s AND day = %s", (number, day))
            row = cur.fetchone()
            return _day(row) if row else None

    def orders(self, number: int, day: date) -> list[ByHand]:
        with self._tx() as cur:
            cur.execute("SELECT at, rights FROM paper_orders WHERE session_id = %s ORDER BY id", (number,))
            found = [ByHand(_india(r["at"]), tuple(r["rights"].split())) for r in cur.fetchall()]
        return [order for order in found if order.at.date() == day]

    # --- for the runner

    def unfinished(self) -> list[PaperDay]:
        with self._tx() as cur:
            cur.execute("SELECT * FROM paper_days WHERE NOT over ORDER BY day, session_id")
            return [_day(r) for r in cur.fetchall()]

    def to_compare(self, prices: str, most: int) -> list[PaperDay]:
        """Days that are over and were not yet compared with a backtest on these prices, the newest first."""
        with self._tx() as cur:
            cur.execute("SELECT * FROM paper_days WHERE over AND compared_with <> %s ORDER BY day DESC, session_id "
                        "LIMIT %s", (prices, most))
            return [_day(r) for r in cur.fetchall()]

    def signature(self) -> str:
        """Another one whenever a page has something new to show."""
        with self._tx() as cur:
            cur.execute("SELECT (SELECT concat(max(until), ' ', count(*), ' ', count(*) FILTER (WHERE over), ' ', "
                        "count(*) FILTER (WHERE compared <> '')) FROM paper_days) || ' ' || (SELECT concat(count(*), "
                        "' ', count(stopped_at), md5(string_agg(fault, ' ' ORDER BY id))) FROM paper_sessions) || ' ' "
                        "|| (SELECT count(*) FROM paper_orders) AS now")
            return str((cur.fetchone() or {"now": ""})["now"])

    @contextmanager
    def hold(self, number: int) -> Iterator[None]:
        """While a day is worked out, an order of the owner waits: it must not fall into minutes just being done."""
        with self._tx() as cur:
            cur.execute("SELECT id FROM paper_sessions WHERE id = %s FOR NO KEY UPDATE", (number,))
            yield

    def keep(self, d: PaperDay) -> None:
        """A day that is over stays as it is."""
        legs = json.dumps([{k: str(v) for k, v in vars(leg).items()} for leg in d.legs])
        with self._tx() as cur:
            cur.execute("INSERT INTO paper_days (session_id, day, until, over, left_out, result, legs, build, feed, "
                        "remark) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (session_id, day) DO "
                        "UPDATE SET until = excluded.until, over = excluded.over, left_out = excluded.left_out, "
                        "result = excluded.result, legs = excluded.legs, build = excluded.build, feed = excluded.feed, "
                        "remark = excluded.remark WHERE NOT paper_days.over",
                        (d.session, d.day.date, d.until, d.over, d.left_out,
                         json.dumps(d.day.as_json(), sort_keys=True), legs, d.build, d.feed, d.remark))

    def fault(self, number: int, text: str) -> None:
        with self._tx() as cur:
            cur.execute("UPDATE paper_sessions SET fault = %s WHERE id = %s AND fault <> %s", (text, number, text))

    def compare(self, number: int, day: date, text: str, prices: str) -> None:
        """`prices` names the prices it was compared on; with others it is compared again."""
        with self._tx() as cur:
            cur.execute("UPDATE paper_days SET compared = %s, compared_with = %s WHERE session_id = %s AND day = %s",
                        (text, prices, number, day))

    def look(self, seen: Seen) -> None:
        with self._tx() as cur:
            cur.execute("INSERT INTO paper_feed (name, began_at, market_time, until, seen_at) VALUES (%s, %s, %s, %s, "
                        "%s) ON CONFLICT (only_row) DO UPDATE SET name = excluded.name, began_at = excluded.began_at, "
                        "market_time = excluded.market_time, until = excluded.until, seen_at = excluded.seen_at",
                        (seen.name, seen.began_at, seen.now, seen.until, seen.seen_at))

    def feed(self) -> Seen | None:
        with self._tx() as cur:
            cur.execute("SELECT * FROM paper_feed")
            r = cur.fetchone()
        return Seen(r["name"], r["began_at"], _india(r["market_time"]), r["until"] and _india(r["until"]),
                    r["seen_at"]) if r else None

    @contextmanager
    def only_runner(self) -> Iterator[bool]:
        """False if another runner holds the place, for example the one of a version that is just being replaced."""
        with psycopg.connect(self._url, connect_timeout=5, autocommit=True) as conn:
            row = conn.execute("SELECT pg_try_advisory_lock(9090)").fetchone()
            yield bool(row and row[0])
