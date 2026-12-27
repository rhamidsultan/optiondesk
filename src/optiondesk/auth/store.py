"""Everything sign-in keeps, in Postgres (PBI B-19, #42).

Links, sessions and challenges are stored only as SHA-256 hashes of random values, so a copy of the database
cannot be used to sign in. Every "use once" step is a single UPDATE or DELETE that returns the row, so two at
once cannot both win.
"""
from __future__ import annotations

import hashlib
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import psycopg
from psycopg.rows import dict_row

LINK_LIFE = timedelta(minutes=15)
CHALLENGE_LIFE = timedelta(minutes=5)
MAX_FAILURES = 10
FAILURE_WINDOW = timedelta(minutes=5)
BLOCK_LIFE = timedelta(minutes=15)
MAX_CHALLENGES = 60  # started and not finished, per address, within CHALLENGE_LIFE

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL UNIQUE,
  handle bytea NOT NULL UNIQUE,
  created_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS passkeys (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  credential_id bytea NOT NULL UNIQUE,
  public_key bytea NOT NULL,
  sign_count bigint NOT NULL,
  device text NOT NULL,
  created_at timestamptz NOT NULL,
  last_used_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS passkey_links (
  code_hash bytea PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  expires_at timestamptz NOT NULL,
  used_at timestamptz);
CREATE TABLE IF NOT EXISTS auth_challenges (
  id_hash bytea PRIMARY KEY,
  purpose text NOT NULL,
  challenge bytea NOT NULL,
  address text NOT NULL,
  expires_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash bytea PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
  passkey_id bigint NOT NULL REFERENCES passkeys ON DELETE CASCADE,
  created_at timestamptz NOT NULL,
  expires_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS auth_attempts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  address text NOT NULL,
  at timestamptz NOT NULL);
CREATE INDEX IF NOT EXISTS auth_attempts_address ON auth_attempts (address, at);
CREATE TABLE IF NOT EXISTS auth_blocks (
  address text PRIMARY KEY,
  until timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS auth_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  at timestamptz NOT NULL,
  event text NOT NULL,
  address text NOT NULL,
  detail text NOT NULL);
"""


@dataclass(frozen=True)
class Session:
    user: str
    device: str
    expires_at: datetime


@dataclass(frozen=True)
class Passkey:
    id: int
    user_id: int
    credential_id: bytes
    public_key: bytes
    sign_count: int
    device: str
    created_at: datetime
    last_used_at: datetime


def _hash(value: str) -> bytes:
    return hashlib.sha256(value.encode("utf-8", "surrogatepass")).digest()


class Store:
    def __init__(self, url: str, now: Callable[[], datetime] | None = None) -> None:
        self._url = url
        self.now = now or (lambda: datetime.now(UTC))

    @contextmanager
    def _tx(self) -> Iterator[psycopg.Cursor[dict[str, Any]]]:
        with psycopg.connect(self._url, connect_timeout=5) as conn, conn.cursor(row_factory=dict_row) as cur:
            yield cur

    def create_schema(self) -> None:
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(42019)")
            cur.execute(SCHEMA)

    def log(self, event: str, address: str, detail: str = "") -> None:
        with self._tx() as cur:
            self._log(cur, event, address, detail)

    def _log(self, cur: psycopg.Cursor[dict[str, Any]], event: str, address: str, detail: str = "") -> None:
        cur.execute("INSERT INTO auth_log (at, event, address, detail) VALUES (%s, %s, %s, %s)",
                    (self.now(), event, address, detail[:200]))

    # ---- too many failures (AC3)
    def begin_attempt(self, address: str) -> int | None:
        """Count a try as failed before it is checked, so many at once cannot slip through; None = refused."""
        now = self.now()
        with self._tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(42020, hashtext(%s))", (address,))
            cur.execute("DELETE FROM auth_attempts WHERE at <= %s", (now - FAILURE_WINDOW - BLOCK_LIFE,))
            cur.execute("SELECT at FROM auth_attempts WHERE address = %s ORDER BY at DESC, id DESC LIMIT %s",
                        (address, MAX_FAILURES))
            at = [r["at"] for r in cur.fetchall()]
            # worked out from the failures themselves, so a pause before the next try does not avoid it
            if len(at) == MAX_FAILURES and at[0] - at[-1] < FAILURE_WINDOW and now < at[0] + BLOCK_LIFE:
                cur.execute("INSERT INTO auth_blocks (address, until) VALUES (%s, %s) "
                            "ON CONFLICT (address) DO UPDATE SET until = excluded.until "
                            "WHERE auth_blocks.until <> excluded.until RETURNING 1 AS new",
                            (address, at[0] + BLOCK_LIFE))
                if cur.fetchone():
                    self._log(cur, "blocked", address, f"{MAX_FAILURES} failures in 5 minutes; refused for 15 minutes")
                return None
            cur.execute("INSERT INTO auth_attempts (address, at) VALUES (%s, %s) RETURNING id", (address, now))
            row = cur.fetchone()
            assert row
            return int(row["id"])

    def attempt_succeeded(self, attempt: int) -> None:
        with self._tx() as cur:
            cur.execute("DELETE FROM auth_attempts WHERE id = %s", (attempt,))

    # ---- challenges: one per try, used once
    def new_challenge(self, purpose: str, challenge: bytes, address: str) -> str | None:
        now, token = self.now(), secrets.token_urlsafe(32)
        with self._tx() as cur:
            cur.execute("DELETE FROM auth_challenges WHERE expires_at <= %s", (now,))
            cur.execute("SELECT count(*) AS n FROM auth_challenges WHERE address = %s", (address,))
            row = cur.fetchone()
            if row and row["n"] >= MAX_CHALLENGES:
                return None
            cur.execute("INSERT INTO auth_challenges VALUES (%s, %s, %s, %s, %s)",
                        (_hash(token), purpose, challenge, address, now + CHALLENGE_LIFE))
        return token

    def take_challenge(self, purpose: str, token: str) -> bytes | None:
        with self._tx() as cur:
            cur.execute("DELETE FROM auth_challenges WHERE id_hash = %s AND purpose = %s AND expires_at > %s "
                        "RETURNING challenge", (_hash(token), purpose, self.now()))
            row = cur.fetchone()
        return bytes(row["challenge"]) if row else None

    # ---- links that add a passkey (AC2)
    def new_link(self, user: str) -> str:
        """A new link; earlier ones stop working."""
        now, code = self.now(), secrets.token_urlsafe(32)
        with self._tx() as cur:
            cur.execute("INSERT INTO users (name, handle, created_at) VALUES (%s, %s, %s) "
                        "ON CONFLICT (name) DO NOTHING",
                        (user, secrets.token_bytes(32), now))
            cur.execute("SELECT 1 FROM users WHERE name = %s FOR UPDATE", (user,))  # one new link at a time
            cur.execute("DELETE FROM passkey_links WHERE user_id = (SELECT id FROM users WHERE name = %s)", (user,))
            cur.execute("INSERT INTO passkey_links (code_hash, user_id, expires_at) "
                        "SELECT %s, id, %s FROM users WHERE name = %s", (_hash(code), now + LINK_LIFE, user))
            self._log(cur, "link made", "server", user)
        return code

    def link_user(self, code: str) -> dict[str, Any] | None:
        with self._tx() as cur:
            cur.execute("SELECT u.id, u.name, u.handle FROM passkey_links l JOIN users u ON u.id = l.user_id "
                        "WHERE l.code_hash = %s AND l.used_at IS NULL AND l.expires_at > %s", (_hash(code), self.now()))
            return cur.fetchone()

    def add_passkey(self, code: str, credential_id: bytes, public_key: bytes, sign_count: int, device: str,
                    address: str) -> int | None:
        """Use the link and store its passkey together; None if the link was used or ran out meanwhile."""
        now = self.now()
        with self._tx() as cur:
            cur.execute("UPDATE passkey_links SET used_at = %s WHERE code_hash = %s AND used_at IS NULL "
                        "AND expires_at > %s RETURNING user_id", (now, _hash(code), now))
            row = cur.fetchone()
            if not row:
                return None
            cur.execute("INSERT INTO passkeys (user_id, credential_id, public_key, sign_count, device, created_at, "
                        "last_used_at) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                        (row["user_id"], credential_id, public_key, sign_count, device, now, now))
            row = cur.fetchone()
            assert row
            self._log(cur, "passkey added", address, device)
            return int(row["id"])

    # ---- passkeys
    def passkeys(self, user_id: int | None = None) -> list[Passkey]:
        with self._tx() as cur:
            cur.execute("SELECT * FROM passkeys WHERE %s::bigint IS NULL OR user_id = %s ORDER BY id",
                        (user_id, user_id))
            return [_passkey(r) for r in cur.fetchall()]

    def passkey(self, credential_id: bytes) -> Passkey | None:
        with self._tx() as cur:
            cur.execute("SELECT * FROM passkeys WHERE credential_id = %s", (credential_id,))
            row = cur.fetchone()
        return _passkey(row) if row else None

    def remove_passkey(self, passkey_id: int) -> bool:
        """Its sessions go with it (AC7), and any link not used yet."""
        with self._tx() as cur:
            cur.execute("DELETE FROM passkeys WHERE id = %s RETURNING device, user_id", (passkey_id,))
            row = cur.fetchone()
            if row:
                cur.execute("DELETE FROM passkey_links WHERE user_id = %s", (row["user_id"],))
                self._log(cur, "passkey removed", "server", row["device"])
        return row is not None

    # ---- sessions
    def new_session(self, passkey_id: int, sign_count: int, hours: float, address: str) -> str | None:
        """None if the passkey was removed meanwhile."""
        now, token = self.now(), secrets.token_urlsafe(32)
        with self._tx() as cur:
            cur.execute("DELETE FROM sessions WHERE expires_at <= %s", (now,))
            cur.execute("UPDATE passkeys SET sign_count = %s, last_used_at = %s WHERE id = %s "
                        "RETURNING user_id, device",
                        (sign_count, now, passkey_id))
            row = cur.fetchone()
            if not row:
                return None
            cur.execute("INSERT INTO sessions VALUES (%s, %s, %s, %s, %s)",
                        (_hash(token), row["user_id"], passkey_id, now, now + timedelta(hours=hours)))
            self._log(cur, "signed in", address, row["device"])
        return token

    def session(self, token: str) -> Session | None:
        with self._tx() as cur:
            cur.execute("SELECT u.name, p.device, s.expires_at FROM sessions s JOIN users u ON u.id = s.user_id "
                        "JOIN passkeys p ON p.id = s.passkey_id WHERE s.token_hash = %s AND s.expires_at > %s",
                        (_hash(token), self.now()))
            row = cur.fetchone()
        return Session(row["name"], row["device"], row["expires_at"]) if row else None

    def end_session(self, token: str, address: str) -> None:
        with self._tx() as cur:
            cur.execute("DELETE FROM sessions WHERE token_hash = %s RETURNING 1 AS gone", (_hash(token),))
            if cur.fetchone():
                self._log(cur, "signed out", address)


def _passkey(r: dict[str, Any]) -> Passkey:
    return Passkey(r["id"], r["user_id"], bytes(r["credential_id"]), bytes(r["public_key"]), r["sign_count"],
                   r["device"], r["created_at"], r["last_used_at"])
