"""Backups (#116): what the page Health says of them. The scripts themselves run for real in CI (staging-sim)."""
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

from optiondesk.alerts import health
from optiondesk.backups import COLUMNS, Backups, State
from tests.unit.test_alerts import run, work  # noqa: F401  (fixture)
from tests.unit.test_paper import at, sessions, store  # noqa: F401  (fixtures)
from tests.unit.test_sign_in import url  # noqa: F401  (fixture)

pytestmark = pytest.mark.req("SEC-05")
tc = pytest.mark.tc
SCRIPT = (Path(__file__).parents[2] / "deploy/backup.sh").read_text()


def words(sql: str) -> str:
    return " ".join(sql.split())


@tc("TC-I116-01-1")
def test_the_app_reads_the_table_that_the_script_writes(url):  # noqa: F811
    made = re.search(r"CREATE TABLE IF NOT EXISTS \$OWN \((.*?)\)\"", SCRIPT, re.S)
    assert made and words(made[1]) == words(COLUMNS)
    backups = Backups(url)
    assert backups.state() is None
    with psycopg.connect(url) as con:
        con.execute(f"CREATE TABLE backups ({COLUMNS})")
    assert backups.state() is None
    with psycopg.connect(url) as con:
        con.execute("INSERT INTO backups VALUES ('a', '2027-01-01', 1, 'x', '2027-01-02', NULL), "
                    "('b', '2027-01-03', 1, 'x', NULL, NULL)")
    state = backups.state()
    assert state and (state.made.day, state.safe and state.safe.day, state.rehearsed) == (3, 1, None)


@tc("TC-I116-01-2")
def test_what_gives_access_is_never_in_a_backup():
    left_out = re.search(r"LEFT_OUT=\((.*?)\)", SCRIPT)
    source = "".join(p.read_text() for p in (Path(__file__).parents[2] / "src").rglob("*.py"))
    assert left_out and set(left_out[1].split()) == {"sessions", "passkey_links", "auth_challenges", "auth_attempts",
                                                     "auth_blocks", "feed_key"}
    for table in left_out[1].split():
        assert f"CREATE TABLE IF NOT EXISTS {table} " in source, f"{table} has another name now"


@tc("TC-I116-01-3")
def test_what_health_says():
    now = datetime(2027, 1, 30, 12, tzinfo=UTC)

    def check(made, safe, tried):
        days = [d if d is None else now - timedelta(days=d) for d in (made, safe, tried)]
        return health.backup(State(*days), now)
    assert health.backup(None, now).state == health.LATE
    assert check(0.5, 0.5, 30).state == health.GOOD
    assert check(0.5, 0.5, 30).text == "On your Mac up to Sat 30 Jan. Restoring was tried on Thu 31 Dec."
    assert check(1.6, 1.6, 1).state == health.BAD  # no backup last night
    assert check(0.5, 2.9, 1).state == health.GOOD
    assert check(0.5, 3.1, 1).state == health.LATE and check(0.5, 7.1, 1).state == health.BAD
    last_week = State(now, now, now - timedelta(days=36))
    assert health.backup_waits(None, now) and health.backup_waits(last_week, now)
    assert not health.backup_waits(State(now, now - timedelta(days=4), now), now)  # the Mac was off for some days
    assert check(0.5, None, None).text.startswith("None has reached your Mac.")
    assert check(0.5, 0.5, None).text.startswith("Never tried.") and check(0.5, 0.5, 36).state == health.LATE


@tc("TC-I116-01-3")
def test_a_missing_backup_is_told_once_a_week(work, url):  # noqa: F811
    work.backups = Backups(url)
    assert "The backup needs you\nNot set up" in run(work, at("16:00", day=date(2026, 1, 15)))[0]
    with psycopg.connect(url) as con:
        con.execute(f"CREATE TABLE backups ({COLUMNS})")
        con.execute("INSERT INTO backups VALUES ('a', %s, 1, 'x', NULL, NULL)", (at("16:00") - timedelta(days=3),))
    got = run(work, at("16:02"))
    assert len(got) == 1 and "The backup needs you\nThe last one is of Mon 19 Jan" in got[0]
    assert run(work, at("16:10")) == []
