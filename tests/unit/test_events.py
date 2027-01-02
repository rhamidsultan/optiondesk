"""The event calendar (PBI F-16, #48)."""
import csv
from datetime import date, timedelta

import pytest

from optiondesk import calendar, events
from optiondesk.reference import TableError

pytestmark = pytest.mark.req("MKT-08")
tc = pytest.mark.tc
D = date.fromisoformat
HEAD = "date,exchange,kind,title,source"
KNOWN = "first_day,last_day,kinds,source\n2026-01-01,2026-12-31,all,made up\n"


def table(tmp_path, *rows: str, known: str = KNOWN) -> events.Events:
    (tmp_path / "scheduled.csv").write_text("\n".join([HEAD, *rows]) + "\n")
    (tmp_path / "known.csv").write_text(known)
    return events.Events(tmp_path)


@tc("TC-F-16-1")
def test_the_events_of_a_day():
    assert [e.title for e in events.on(D("2026-12-04"))] == ["RBI policy decision"]
    assert [e.kind for e in events.on(D("2026-02-01"))] == ["budget"]
    assert events.on(D("2026-12-29")) == []
    assert events.on(D("2025-08-07")) == [] and events.on(D("2025-08-06"))  # the meeting was moved by a day


@tc("TC-F-16-1")
def test_the_table_has_six_decisions_a_year_all_on_trading_days():
    with (events.DATA / "scheduled.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    decisions = [D(r["date"]) for r in rows if r["kind"] == "rbi_policy"]
    for year in (2025, 2026):
        assert len([d for d in decisions if d.year == year]) == 6
        assert len([r for r in rows if r["kind"] == "budget" and r["date"].startswith(str(year))]) == 1
    assert all(35 < (b - a).days < 77 for a, b in zip(decisions, decisions[1:], strict=False))
    assert all(calendar.is_trading("NSE", D(r["date"])) for r in rows)


@tc("TC-F-16-2")
@pytest.mark.parametrize("row", [
    "2026-04-08,ALL,rbi_policy,RBI,", "2026-04-08,ALL,rain,It rains,made up", "2026-04-08,ALL,budget,,made up",
    "2027-04-08,ALL,budget,Budget,made up", "8 April,ALL,budget,Budget,made up",
    "2026-04-08,NSE,budget,Budget,made up"])
def test_a_row_that_cannot_be_right_stops_the_table(tmp_path, row):
    with pytest.raises(TableError):
        table(tmp_path, row)


def test_the_same_event_twice_and_a_wrong_time_known(tmp_path):
    with pytest.raises(TableError, match="twice"):
        table(tmp_path, *["2026-04-08,ALL,budget,Budget,made up"] * 2)
    with pytest.raises(TableError, match="known"):
        table(tmp_path, known=KNOWN.replace("2026-12-31", "2025-12-31"))
    assert len(table(tmp_path, "2026-04-08,ALL,budget,B,x", "2026-04-08,ALL,rbi_policy,R,x").on(D("2026-04-08"))) == 2


@tc("TC-F-16-3")
def test_a_day_outside_the_table_is_not_a_quiet_day():
    for day in (events.current().first - timedelta(days=1), events.current().last + timedelta(days=1)):
        with pytest.raises(events.NotCovered, match="the event calendar goes from"):
            events.on(day)


@tc("TC-I223-01-1", "TC-I223-01-2")
def test_february_2027():
    assert [e.title for e in events.on(date(2027, 2, 5))] == ["RBI policy decision"]
    assert "expected day; not announced yet" in events.on(date(2027, 2, 1))[0].title
    assert events.on(date(2027, 2, 3)) == [] and events.current().last == date(2027, 3, 31)
