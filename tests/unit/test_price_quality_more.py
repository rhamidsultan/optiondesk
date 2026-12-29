"""The check of a day against a second, plain count (PBI F-10, #11): the tester's cases. Prices are made up; days, hours
and expiries are written here from the NSE circulars named in the reference tables, not asked of the code."""
import json
import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pytest

from optiondesk.prices.__main__ import main
from optiondesk.prices.quality import Checker, check
from optiondesk.prices.store import COLUMNS, INDIA, Store
from tests.price_files import fill, minutes, raw

pytestmark = pytest.mark.req("DATA-08")
tc = pytest.mark.tc
D = date.fromisoformat
THURSDAY, EXPIRY = D("2026-01-22"), D("2026-01-27")
Contract = tuple[int, str]
SOURCES = ("zerodha", "truedata", "from_1s")
RANK = {s: i for i, s in enumerate(SOURCES)}


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "store")


def put(store: Store, scratch: Path, segment: str, rows: list[tuple]) -> None:
    """Rows of (expiry, strike, right, minute, close, source)."""
    path = scratch / f"{segment}.csv"
    path.write_text("\n".join(f"{e or ''},{k or ''},{r or ''},{m},{c},{c + 1},{max(c - 1, .05)},{c},,,{s}"
                              for e, k, r, m, c, s in rows))
    columns = COLUMNS.replace("TIMESTAMPTZ", "TIMESTAMP")
    kinds = ", ".join(f"'{n.strip(chr(34))}': '{t}'" for n, t in (c.rsplit(" ", 1) for c in columns.split(", ")))
    with store.connect() as con:
        con.execute(f"CREATE TABLE new_bars ({COLUMNS})")
        con.execute(f"INSERT INTO new_bars SELECT * REPLACE (start AT TIME ZONE 'Asia/Kolkata' AS start) "
                    f"FROM read_csv('{path}', header = false, columns = {{{kinds}}})")
        store.put(con, segment, "NIFTY")


def clock(day: date, *windows: str) -> list[datetime]:
    """Every minute of "09:15-10:00" and so on: the last one starts a minute before the end."""
    out = []
    for w in windows:
        at, end = (datetime.fromisoformat(f"{day} {t}") for t in w.split("-"))
        while at < end:
            out.append(at)
            at += timedelta(minutes=1)
    return out


def money(price: float) -> int:
    return int((Decimal(str(price)) / 50).quantize(Decimal(1), ROUND_HALF_UP)) * 50


def by_hand(minutes: list[datetime], index: dict[datetime, float], there: dict[Contract, set[datetime]],
            halted: set[datetime]) -> tuple[int, int, list[datetime], dict[Contract, list[datetime]]]:
    """(expected, present, minutes without any option, what each contract lacks), one price at a time."""
    first = {c: min(m for m in minutes if m in at) for c, at in there.items() if at & set(minutes)}
    begin = min(first.values())  # the day's first option trade
    expected, present, empty, gone, last = 0, 0, [], defaultdict(list), None
    for m in minutes:
        last = index.get(m, last)
        if last is None:
            continue  # the money is not known yet
        found = []
        for n in range(-6, 7):
            for contract in ((money(last) + 50 * n, "CE"), (money(last) + 50 * n, "PE")):
                if abs(n) > 1 and begin <= m < first.get(contract, begin):
                    continue  # not traded yet that day, while others were; at the money every price counts
                found.append(m in there.get(contract, ()))
                if not found[-1]:
                    gone[contract].append(m)
        if m not in halted:
            expected, present = expected + len(found), present + sum(found)
            if found and not any(found):
                empty.append(m)
    return expected, present, empty, gone


ORDINARY = "09:15-15:30", "09:15-15:30"
DAYS = [  # day, nearest expiry, the index's hours, the options' hours
    ("2024-11-01", "2024-11-07", "18:00-19:00", "18:00-19:00"),  # Muhurat
    ("2025-10-21", "2025-10-28", "13:45-14:45", "13:45-14:45"),  # Muhurat; the expiry due that Tuesday was on Monday
    ("2024-03-02", "2024-03-07", "09:15-10:00 11:30-12:30", "09:15-10:00 11:30-12:30"),
    ("2025-02-01", "2025-02-06", *ORDINARY),  # Budget, a Saturday
    ("2026-02-01", "2026-02-03", *ORDINARY),  # Budget, a Sunday
    ("2025-08-28", "2025-08-28", *ORDINARY),  # the last expiry on a Thursday
    ("2025-09-01", "2025-09-02", *ORDINARY),  # expiries on Tuesday from now on
    ("2026-03-30", "2026-03-30", *ORDINARY),  # Monday, the Tuesday is a holiday
    ("2026-07-31", "2026-08-04", *ORDINARY),
    ("2026-08-03", "2026-08-04", "09:15-15:15", "09:15-15:40"),
    ("2026-08-04", "2026-08-04", "09:15-15:15", "09:15-15:40"),
    ("2026-12-04", "2026-12-08", "09:15-15:15", "09:15-15:40"),
    ("2026-12-07", "2026-12-08", "09:15-15:30", "09:15-15:45"),
    ("2026-12-08", "2026-12-08", "09:15-15:30", "09:15-15:30"),
]


@tc("TC-F-10-1", "TC-F-10-6", "TC-F-10-7")
@pytest.mark.parametrize("day, expiry, index_hours, option_hours", DAYS, ids=[d[0] for d in DAYS])
def test_the_counts_equal_a_plain_count_of_random_prices(store, tmp_path, day, expiry, index_hours, option_hours):
    draw, on, due = random.Random(day), D(day), D(expiry)
    cash, trading = clock(on, *index_hours.split()), clock(on, *option_hours.split())
    halt = set(trading[len(trading) // 2:len(trading) // 2 + 7])
    late = draw.choice([0, 3, 15])  # the recording of the options began this many minutes late

    price, index, rows = 24_000.0, {}, []
    for m in [cash[0] - timedelta(minutes=8), *cash, cash[-1] + timedelta(minutes=1)]:
        price = draw.choice([round(price + draw.uniform(-30, 30), 2), money(price) + draw.choice([25.0, 24.95, -25.0])])
        price = min(max(price, 23_800), 24_200)
        if draw.random() < .04 or m in cash[:draw.choice([0, 2])]:
            continue
        if m >= cash[0]:
            index[m] = price
        chosen = sorted(draw.sample(SOURCES, draw.choice([1, 1, 2])), key=RANK.__getitem__)
        rows += [(None, None, None, m, price if s == chosen[0] else 1_000, s) for s in chosen]  # another is wrong
    put(store, tmp_path, "index", rows)

    there: dict[Contract, set[datetime]] = {}
    rows = []
    for strike in range(23_400, 24_650, 50):
        for right in ("CE", "PE"):
            kind = draw.choice(["busy", "busy", "busy", "busy", "late", "never"])
            begin = max(late, draw.randrange(len(trading)) if kind == "late" else 0)
            traded = [m for m in trading[begin:] if draw.random() > .02] if kind != "never" else []
            there[strike, right] = set(traded)
            around = [trading[0] - timedelta(minutes=9), trading[-1] + timedelta(minutes=1)]  # must not count
            for m in traded + around:
                chosen = draw.sample(SOURCES, draw.choice([1, 1, 2]))
                rows += [(due, strike, right, m, 1_000.0, s) for s in chosen]
            rows += [(due + timedelta(days=7), strike, right, m, 1_000.0, "zerodha") for m in trading]  # next expiry
    put(store, tmp_path, "options", rows)

    events = tmp_path / "events.csv"
    ends = max(halt) + timedelta(minutes=1)
    events.write_text(f"date,exchange,start,end,kind,source\n{day},NSE,{min(halt):%H:%M},{ends:%H:%M},halt,made up\n")
    report = Checker(store, events=events).day("NIFTY", on)
    expected, present, empty, gone = by_hand(trading, index, there, halt)
    options, spot = report["coverage"]["options"], report["coverage"]["spot"]
    assert report["expiry"] == expiry and expected > 1_000
    assert (options["expected"], options["present"]) == (expected, present)
    open_cash = [m for m in cash if m not in halt]
    assert (spot["expected"], spot["present"]) == (len(open_cash), len([m for m in open_cash if m in index]))

    def listed(ranges, hours):
        return [m for a, b in ranges for m in hours if a <= f"{m:%H:%M}" <= b]

    assert listed(options["empty"], trading) == empty
    assert listed(spot["empty"], cash) == [m for m in open_cash if m not in index]
    want = {}
    for (strike, right), times in gone.items():
        for label, part in (("market_event", [m for m in times if m in halt]),
                            ("fault", [m for m in times if m not in halt])):
            if part:
                want[f"NIFTY {expiry} {strike} {right}", label] = (len(part), f"{min(part):%Y-%m-%d %H:%M}")
    assert want == {(i["instrument"], i["label"]): (i["count"], i["example"]) for i in report["issues"]
                    if i["kind"] == "missing" and i["instrument"].endswith((" CE", " PE"))}
    assert json.dumps(report) == json.dumps(Checker(store, events=events).day("NIFTY", on))


@tc("TC-F-10-1")
def test_the_sources_say_whose_price_was_used(store):
    fill(store, THURSDAY)
    fill(store, THURSDAY, expiry=EXPIRY, source="from_1s")
    fill(store, THURSDAY, expiry=EXPIRY, but="strike >= 23500")
    fill(store, THURSDAY, expiry=EXPIRY, but="strike >= 23600 AND clock < '10:00'", source="zerodha")
    options = Checker(store).day("NIFTY", THURSDAY)["coverage"]["options"]  # the money is 23500: 23200 to 23800
    assert options["sources"] == {"zerodha": 5 * 2 * 45, "truedata": 7 * 2 * 375 - 450, "from_1s": 6 * 2 * 375}


@tc("TC-F-10-1")
@pytest.mark.parametrize("price", ["0", "1", "299"])
def test_an_index_price_of_nothing_is_reported_and_the_other_days_are_checked(tmp_path, price):
    incoming, store = tmp_path / "in", tmp_path / "store"
    rows = minutes("2026-01-21", 375, 23_500) + minutes("2026-01-22", 375, 23_500)
    rows[100] = f"2026-01-21 10:55:00,{price},{price},{price},{price},0,0"
    raw(incoming / "truedata" / "underlying" / "NIFTY_50_1min.csv.gz", "timestamp,open,high,low,close,volume,oi", rows)
    assert main(["import", str(incoming), str(store)]) == 0
    assert sorted(p.name for p in (store / "dq" / "NIFTY").iterdir()) == ["2026-01-21.json", "2026-01-22.json"]
    report = json.loads((store / "dq" / "NIFTY" / "2026-01-21.json").read_text())
    issues = {i["kind"]: i["example"] for i in report["issues"]}
    assert issues["spike"] == "2026-01-21 10:55" and ("not_positive" in issues) == (price == "0")


@tc("TC-F-10-2")
@pytest.mark.parametrize("still, count, label", [
    ("clock BETWEEN '10:00' AND '10:08'", 0, None),  # 9 minutes, and the setting is 10
    ("clock BETWEEN '10:00' AND '10:09'", 10, "fault"),
    ("clock BETWEEN '11:00' AND '11:29'", 30, "market_event"),  # the halt
    ("clock >= '11:00'", 240, "fault"),  # the halt ended at 11:30 and the index never moved again
])
def test_an_index_that_stands_still_only_a_halt_explains(store, tmp_path, still, count, label):
    events = tmp_path / "events.csv"
    events.write_text("date,exchange,start,end,kind,source\n2026-01-22,NSE,11:00,11:30,halt,made up\n")
    fill(store, THURSDAY, price=f"CASE WHEN {still} THEN 23000 ELSE 23500 + minute(start) END")
    found = [i for i in Checker(store, events=events).day("NIFTY", THURSDAY)["issues"] if i["kind"] == "flat"]
    if label is None:
        assert found == []
    elif label == "fault":
        assert [i["count"] for i in found if i["label"] == "fault"] == [count]
    else:
        assert [(i["label"], i["count"]) for i in found] == [(label, count)]


@tc("TC-F-10-1", "TC-F-10-2")
@pytest.mark.parametrize("day, expiry, at, what, label", [
    ("2026-12-29", "2026-12-29", "15:45", "options", "fault"),  # it stopped at 15:30, on its last day
    ("2026-12-29", "2027-01-05", "15:45", "options", "market_event"),  # the last trade, stamped with the close
    ("2026-12-29", "2027-01-05", "15:46", "options", "fault"),
    ("2026-08-04", "2026-08-04", "15:40", "options", "market_event"),
    ("2026-08-04", "2026-08-04", "15:41", "options", "fault"),
    ("2024-11-01", "2024-11-07", "15:29", "options", "fault"),  # Muhurat is in the evening
    ("2024-11-01", "2024-11-07", "19:01", "options", "fault"),
    ("2026-01-22", "2026-01-27", "15:39", "index", "market_event"),  # the closing value
    ("2026-01-22", "2026-01-27", "15:41", "index", "fault"),
    ("2026-01-22", "2026-01-27", "08:59", "index", "fault"),
    ("2026-01-22", "2026-01-27", "09:00", "index", "market_event"),  # pre-open
    ("2026-12-04", "2026-12-08", "15:15", "index", "market_event"),  # frozen from 15:15 until 4 Dec
    ("2026-12-07", "2026-12-08", "15:30", "index", "market_event"),  # from 15:30 since 7 Dec
])
def test_a_price_outside_the_hours_at_the_limits(store, day, expiry, at, what, label):
    fill(store, D(day), first=at, last=at, expiry=D(expiry) if what == "options" else None,
         strikes=range(23_500, 23_550, 50))
    found = [i for i in Checker(store).day("NIFTY", D(day))["issues"] if i["kind"] == "outside_session"]
    assert [(i["label"], i["example"][11:]) for i in found] == [(label, at)]


@tc("TC-F-10-3")
@pytest.mark.parametrize("below, found", [("5.0", 0), ("5.05", 1)])
def test_below_intrinsic_starts_just_past_the_tolerance(store, below, found):
    # index 23510 all minute (low 23509); the pair at the money says the forward is the index; a 23300 call is worth 209
    fill(store, THURSDAY, price="23510")
    worth = "greatest(CASE \"right\" WHEN 'CE' THEN 23510 - strike ELSE strike - 23510 END, 0) + 6"
    fill(store, THURSDAY, expiry=EXPIRY, price=f"CASE WHEN strike = 23300 AND \"right\" = 'CE' AND clock = '10:15' "
                                               f"THEN 209 - {below} - 1 ELSE {worth} END")  # its high is 1 above
    issues = Checker(store).day("NIFTY", THURSDAY)["issues"]
    assert [i["example"][11:] for i in issues if i["kind"] == "below_intrinsic"] == ["10:15"] * found


@tc("TC-F-10-1")
def test_the_last_days_of_the_last_holiday_list_are_not_known_not_a_crash(store):
    # no expiry is left in the list on 30 Dec 2027, and 2028 has no list yet: what to expect is not known
    fill(store, D("2027-12-30"))
    assert "unknown" in Checker(store).day("NIFTY", D("2027-12-30"))
    fill(store, D("2028-01-03"))
    assert D("2028-01-03") in check(Checker(store), "NIFTY", set(), lambda _: None)


@tc("TC-F-10-2")
def test_an_empty_holiday_and_a_mock_saturday(store):
    fill(store, D("2026-01-24"), first="10:00", last="10:59")
    checker = Checker(store)
    assert checker.day("NIFTY", D("2026-01-26"))["issues"] == []
    assert [(i["kind"], i["count"]) for i in checker.day("NIFTY", D("2026-01-24"))["issues"]] == [("closed_day", 60)]


def test_the_minutes_are_india_time(store):
    fill(store, THURSDAY)
    with store.connect() as con:
        start = con.execute(f"SELECT min(start) FROM '{store.files('index', 'NIFTY', THURSDAY, THURSDAY)[0]}'")
        assert start.fetchall()[0][0] == datetime(2026, 1, 22, 9, 15, tzinfo=INDIA)
