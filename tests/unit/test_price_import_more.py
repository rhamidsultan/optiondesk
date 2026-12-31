"""Imports that are late, damaged, hostile or stopped (PBIs F-09a, #9, and F-09b, #10): the tester's cases.

The minutes are worked out a second time here with plain Python; every price is made up."""
import csv
import gzip
import io
import json
import os
import random
import re
import shutil
import subprocess
import tarfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from optiondesk.prices import importer, quality
from optiondesk.prices.__main__ import main
from optiondesk.prices.quality import Checker
from optiondesk.prices.store import INDIA, Bar, Instrument, Store
from tests.price_files import NOW, minutes, quiet, raw

tc = pytest.mark.tc
DAY, EXPIRY = date(2026, 12, 28), date(2026, 12, 29)
HEAD = "timestamp,open,high,low,close,volume,oi"
SECONDS = "time,open,high,low,close,bid,ask,volume,oi,ticks,day_open,day_high"
CALL = Instrument("options", "NIFTY", EXPIRY, 25_300, "CE")
INDEX = Instrument("index", "NIFTY")
NAMES = {"2026-12-29_25300CE.csv": CALL, "2026-12-29_25300PE.csv": Instrument("options", "NIFTY", EXPIRY, 25_300, "PE"),
         "2027-01-05_25900PE.csv": Instrument("options", "NIFTY", date(2027, 1, 5), 25_900, "PE"), "NIFTY.csv": INDEX}
Second = tuple[datetime, float, float, float, float, int | None, int | None]  # total so far today, open interest


@pytest.fixture
def incoming(tmp_path) -> Path:
    (tmp_path / "incoming").mkdir()
    return tmp_path / "incoming"


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "store")


def s(clock: str, price: float, total: int | None = None, oi: int | None = None) -> Second:
    return datetime.fromisoformat(f"{DAY} {clock}"), price, price, price, price, total, oi


def record(incoming: Path, files: dict[str, list[Second]], header: dict[str, str] | None = None) -> None:
    for name, rows in files.items():
        columns = (header or {}).get(name, SECONDS).split(",")
        out = io.StringIO()
        writer = csv.DictWriter(out, columns, restval="", extrasaction="ignore", lineterminator="\n")
        for at, o, h, lo, c, total, oi in rows:
            writer.writerow({"time": at, "open": o, "high": h, "low": lo, "close": c, "ticks": 1,
                             "volume": "" if total is None else total, "oi": "" if oi is None else oi})
        raw(incoming / "sec1" / str(DAY) / name, ",".join(columns), out.getvalue().splitlines())


def beat(first: str, last: str) -> list[Second]:
    """The index once in every ten seconds: the recording ran without a hole."""
    at, end, out = (*(datetime.fromisoformat(f"{DAY} {t}") for t in (first, last)), [])
    while at <= end:
        out.append((at, 25_300, 25_300, 25_300, 25_300, None, None))
        at += timedelta(seconds=10)
    return out


def by_hand(rows: list[Second], index: list[Second]) -> list[Bar]:
    """Open first, high max, low min, close last, open interest last; the volume is what the day's total rose by since
    the last second before. The recording has a hole in every ten seconds without the index: no minute with a hole has a
    bar, and no volume is known when there is one since the end of the last minute with a second."""
    slots = {r[0].replace(second=r[0].second // 10 * 10) for r in index}

    def heard(at: datetime, until: datetime) -> bool:
        return all(at + timedelta(seconds=n) in slots for n in range(0, int((until - at).total_seconds()), 10))

    rows, out, one = sorted(rows, key=lambda r: r[0]), [], timedelta(minutes=1)
    for minute in sorted({r[0].replace(second=0) for r in rows}):
        if not heard(minute, minute + one):
            continue
        part, earlier = [r for r in rows if minute <= r[0] < minute + one], [r for r in rows if r[0] < minute]
        total, volume = max((r[5] for r in part if r[5] is not None), default=None), None
        if (minute.hour, minute.minute) == (9, 15):
            volume = total
        elif earlier and total is not None and heard(earlier[-1][0].replace(second=50), minute):
            volume = total - earlier[-1][5]
        out.append(Bar(minute.replace(tzinfo=INDIA), part[0][1], max(r[2] for r in part), min(r[3] for r in part),
                       part[-1][4], volume, part[-1][6], "from_1s"))
    return out


# --- minutes from seconds

@pytest.mark.req("DATA-06", "DATA-01")
@tc("TC-F-09b-2")
@pytest.mark.parametrize("first, stop", [("09:15:00", "09:31:01"), ("09:15:40", "09:30:54"), ("09:18:07", "09:29:55"),
                                         ("09:22:59", "09:33:59")])
def test_random_seconds_make_the_minutes_a_second_calculation_makes(incoming, store, first, stop):
    draw = random.Random(first)
    begin, end = (datetime.fromisoformat(f"{DAY} {t}") for t in (first, stop))
    every = [begin + timedelta(seconds=n) for n in range(int((end - begin).total_seconds()) + 1)]
    files: dict[str, list[Second]] = {}
    for name, share, late in zip(NAMES, (0.5, 0.03, 0.2, 0.9), (0, 0, 200, 0), strict=True):
        total, oi, rows = draw.randrange(10**6), 10**5, []
        silent = set(draw.sample(range(9 * 60 + 15, 9 * 60 + 34), 2))
        for at in every[late:]:
            if draw.random() > share or at.hour * 60 + at.minute in silent:
                continue
            total, oi = total + draw.choice([0, 0, 65, 650, 65_000]), oi + draw.randrange(-65, 65)
            low, o, c, high = sorted(round(draw.uniform(50, 60), 2) for _ in range(4))
            rows.append((at, o, high, low, c, total, oi) if name != "NIFTY.csv" else (at, o, high, low, c, None, None))
        files[name] = rows
    files["NIFTY.csv"].append(s(stop, 55))  # the last thing recorded
    files["NIFTY.csv"] = list({r[0]: r for r in files["NIFTY.csv"]}.values())
    record(incoming, files)
    importer.run(incoming, store, NOW, quiet)
    for name, instrument in NAMES.items():
        assert store.read(instrument, DAY, DAY).bars == by_hand(files[name], files["NIFTY.csv"]), name
    assert len(store.read(INDEX, DAY, DAY).bars) >= 5


@pytest.mark.req("DATA-06")
@tc("TC-F-09b-2")
def test_a_second_recorded_twice_is_used_in_the_order_of_the_file(incoming, store):
    """The recorder writes a second again when a packet of it comes after it was written (SETTLE in Algo Lab)."""
    rows = [s("09:15:10", 70, 1000, 5), s("09:16:12", 78, 1200, 6), s("09:16:12", 81, 1300, 7),
            s("09:17:01", 80, 1400, 8)]
    record(incoming, {"2026-12-29_25300CE.csv": rows, "NIFTY.csv": beat("09:14:00", "09:30:00")})
    importer.run(incoming, store, NOW, quiet)
    bar = store.read(CALL, DAY, DAY).bars[1]
    assert (bar.open, bar.high, bar.low, bar.close, bar.volume, bar.oi) == (78, 81, 78, 81, 300, 7)


@pytest.mark.req("DATA-06")
@tc("TC-F-09b-2")
@pytest.mark.parametrize("rows, volumes", [
    # the last total of the day before still shows until the first trade
    ([s("09:14:50", 70, 900_000, 5), s("09:15:12", 78, 1200, 6), s("09:16:12", 80, 1400, 7)], [1200, 200]),
    # a second without a total between two that have one
    ([s("09:15:10", 70, 1000, 5), s("09:16:12", 78, 1200, 6), s("09:16:13", 79), s("09:17:12", 80, 1400, 7)],
     [1000, 200, 200]),
])
def test_an_odd_total_does_not_stop_the_import(incoming, store, rows, volumes):
    record(incoming, {"2026-12-29_25300CE.csv": rows, "NIFTY.csv": beat("09:14:00", "09:30:00")})
    importer.run(incoming, store, NOW, quiet)
    bars = [b for b in store.read(CALL, DAY, DAY).bars if f"{b.start:%H:%M}" >= "09:15"]
    assert [b.volume for b in bars] == volumes


@pytest.mark.req("DATA-06", "DATA-08")
@tc("TC-I211-01-1")
def test_a_total_past_the_recorders_largest_number_is_read_as_the_exchange_sent_it(incoming, store):
    """22 Dec 2026, 25300 PE: 2,147,417,675 was followed by -2,147,440,161, which is 2,147,527,135."""
    rows = [s("09:15:10", 0.65, 2_147_000_000, 5), s("09:16:12", 0.7, 2_147_417_675, 6),
            s("09:16:28", 0.7, -2_147_440_161, 7), s("09:17:12", 0.65, -2_147_440_096, 7)]
    record(incoming, {"2026-12-29_25300CE.csv": rows, "NIFTY.csv": beat("09:14:00", "09:30:00")})
    importer.run(incoming, store, NOW, quiet)
    bars = [b for b in store.read(CALL, DAY, DAY).bars if f"{b.start:%H:%M}" >= "09:15"]
    assert [b.volume for b in bars] == [2_147_000_000, 527_135, 65]


@pytest.mark.req("DATA-03")
@tc("TC-I211-01-1")
def test_only_recorded_days_are_read_again_after_the_change(tmp_path, monkeypatch):
    def units() -> dict[str, str]:
        return {u.key: importer.fingerprint(u) for u in
                (importer.Unit("minutes", "minutes", "zerodha", {}),
                 importer.Unit("day", "day", "from_1s", {}, day=DAY))}
    before = units()
    monkeypatch.setattr(importer, "RECORDED_FORMAT", 1)
    assert [k for k, v in units().items() if v != before[k]] == ["day"]


@pytest.mark.req("DATA-06")
@tc("TC-F-09b-2")
def test_the_end_of_the_recording_is_that_of_the_whole_day_not_of_files_with_the_same_columns(incoming, store):
    index = beat("09:15:00", "09:17:50")
    call = [s(f"09:{m}:59", 70, m, 5) for m in range(15, 25)]
    record(incoming, {"NIFTY.csv": index, "2026-12-29_25300CE.csv": call}, {"NIFTY.csv": "time,open,high,low,close"})
    importer.run(incoming, store, NOW, quiet)
    assert [f"{b.start:%H:%M}" for b in store.read(INDEX, DAY, DAY).bars] == ["09:15", "09:16", "09:17"]
    assert len(store.read(CALL, DAY, DAY).bars) == 3


# --- raw files that are odd

def spot(incoming: Path, rows: list[str]) -> Path:
    return raw(incoming / "truedata" / "underlying" / "NIFTY_50_1min.csv.gz", HEAD, rows)


@pytest.mark.req("DATA-08", "DATA-01")
@tc("TC-F-10-1")
def test_a_minute_that_is_twice_in_a_raw_file_reaches_the_report(incoming, store):
    spot(incoming, [*minutes("2026-01-22", 5, 23_500), "2026-01-22 09:17:00,23502,23504,23501,23503,0,0"])
    assert main(["import", str(incoming), str(store.root)]) == 0
    report = json.loads((store.root / "dq" / "NIFTY" / "2026-01-22.json").read_text())
    assert [(i["count"], i["example"]) for i in report["issues"] if i["kind"] == "duplicate"] == [
        (1, "2026-01-22 09:17")]


@pytest.mark.req("DATA-01")
@tc("TC-F-09a-3")
@pytest.mark.parametrize("damage", [
    lambda b: b[:12] + bytes(40) + b[52:], lambda b: b[:30], lambda b: b"<html>Sign in</html>",
    lambda b: gzip.compress(gzip.decompress(b) + b"2026-01-22 15:30:00,,,,,0,0\n")],
    ids=["damaged", "cut short", "not packed", "a price is empty"])
def test_a_raw_file_that_cannot_be_used_is_named_not_a_crash(incoming, store, capsys, damage):
    path = spot(incoming, [f"2026-01-22 09:{m}:00,{23_500 + m},23600,23400,{23_510 + m},0,0" for m in range(15, 18)])
    path.write_bytes(damage(path.read_bytes()))
    assert main(["import", str(incoming), str(store.root)]) == 1
    assert "Import stopped: " in (err := capsys.readouterr().err) and "NIFTY_50_1min" in err
    assert importer.read_log(store)["units"] == {}


@pytest.mark.req("DATA-01")
@tc("TC-F-09a-3")
@pytest.mark.parametrize("copy", ["2026-01-27 2", "2026-01-27 copy"])  # what a Mac calls a second copy
def test_two_folders_of_one_expiry_do_not_lose_contracts(incoming, store, copy):
    folder = incoming / "truedata" / "options" / "NIFTY"
    raw(folder / "2026-01-27" / "23500CE.csv.gz", HEAD, minutes("2026-01-22", 5, 100))
    raw(folder / "2026-01-27" / "23600CE.csv.gz", HEAD, minutes("2026-01-22", 5, 50))
    raw(folder / copy / "23500CE.csv.gz", HEAD, minutes("2026-01-22", 5, 100))
    day, call = date(2026, 1, 22), Instrument("options", "NIFTY", date(2026, 1, 27), 23_600, "CE")
    try:
        importer.run(incoming, store, NOW, quiet)
    except importer.ImportFailed:
        return  # refusing it, as for two recordings of one day, is fine too
    assert len(store.read(call, day, day).bars) == 5


@pytest.mark.req("DATA-01")
@tc("TC-F-09a-3")
@pytest.mark.parametrize("name", ["25300XX.csv.gz", "-25300CE.csv.gz", "25300.5CE.csv.gz", "25300CE.csv.gz.exe",
                                  "25300CE'; DROP TABLE bars; --.csv.gz"])
def test_a_file_name_that_is_no_contract_stops_the_import(incoming, store, name):
    raw(incoming / "truedata" / "options" / "NIFTY" / "2026-01-27" / name, HEAD, minutes("2026-01-22", 5, 100))
    with pytest.raises(importer.ImportFailed):
        importer.run(incoming, store, NOW, quiet)
    assert not (store.root / "1m").exists()


@pytest.mark.req("DATA-07")
@tc("TC-F-08-6", "TC-F-09a-3")
def test_odd_places_and_a_time_that_names_its_zone(tmp_path):
    incoming, store = tmp_path / "the owner's [prices] 100%", Store(tmp_path / "the 'store'")
    spot(incoming, [r.replace(":00,", ":00+05:30,", 1) for r in minutes("2026-01-22", 5, 23_500)])
    importer.run(incoming, store, NOW, quiet)
    assert [f"{b.start:%H:%M}" for b in store.read(INDEX, date(2026, 1, 22), date(2026, 1, 22)).bars] == [
        "09:15", "09:16", "09:17", "09:18", "09:19"]


@pytest.mark.req("DATA-01")
@tc("TC-F-09b-2")
@pytest.mark.parametrize("member", [
    {"name": "/tmp/od-escaped.csv"}, {"name": "../../../od-escaped.csv"},
    {"name": f"{DAY}/../../od-escaped.csv"},
    {"name": f"{DAY}/NIFTY.csv", "type": tarfile.SYMTYPE, "linkname": "/etc/passwd"},
    {"name": f"{DAY}/NIFTY.csv", "type": tarfile.SYMTYPE, "linkname": "../../../imports.json"},
    {"name": f"{DAY}/NIFTY.csv", "type": tarfile.LNKTYPE, "linkname": "/etc/passwd"},
    {"name": f"{DAY}", "type": tarfile.SYMTYPE, "linkname": "../.."},
    {"name": f"{DAY}/NIFTY.csv", "type": tarfile.FIFOTYPE},
])
def test_a_hostile_archive_writes_nothing_outside(incoming, store, member):
    path = incoming / "sec1" / f"{DAY}.tar.gz"
    path.parent.mkdir()
    entry = tarfile.TarInfo(member["name"])
    for key, value in member.items():
        setattr(entry, key, value)
    data = f"{SECONDS}\n{DAY} 09:15:00,1,1,1,1,,,,,1,,\n".encode() if "type" not in member else b""
    entry.size = len(data)
    with tarfile.open(path, "w:gz") as tar:
        tar.addfile(entry, io.BytesIO(data))
    with pytest.raises(importer.ImportFailed):
        importer.run(incoming, store, NOW, quiet)
    assert not list(incoming.parent.rglob("od-escaped*")) and not Path("/tmp/od-escaped.csv").exists()
    assert not [p for p in store.root.rglob("*") if p.is_file() or p.name.startswith(".unpack")]


# --- stopped and run again

def a_day(incoming: Path) -> None:
    for strike in range(23_000, 24_400, 50):
        for right in ("CE", "PE"):
            raw(incoming / "truedata" / "options" / "NIFTY" / "2026-01-27" / f"{strike}{right}.csv.gz", HEAD,
                minutes("2026-01-22", 375, 900))


@pytest.mark.req("DATA-08", "DATA-03")
@tc("TC-F-09a-4", "TC-F-09b-5")
@pytest.mark.parametrize("how", ["another file is wrong", "stopped before the check"])
def test_after_a_stop_the_next_run_checks_the_days_that_changed(incoming, store, monkeypatch, how):
    """docs/STAGING.md: "Stopping it at any point is safe; run it again to go on.\""""
    command = ["import", str(incoming), str(store.root)]
    spot(incoming, minutes("2026-01-22", 375, 23_500))
    assert main(command) == 0  # the index only: the day is reported as without options
    a_day(incoming)
    if how == "stopped before the check":
        def stopped(*_):
            raise KeyboardInterrupt
        with monkeypatch.context() as m:
            m.setattr(quality, "check", stopped)
            with pytest.raises(KeyboardInterrupt):
                main(command)
    else:
        wrong = raw(incoming / "truedata" / "options" / "NIFTY" / "2026-02-03" / "23500CE.csv.gz", "what,is,this", [])
        assert main(command) == 1
        wrong.unlink()
    assert main(command) == 0
    saved = json.loads((store.root / "dq" / "NIFTY" / "2026-01-22.json").read_text())
    assert saved["coverage"]["options"]["present"] == 9_750  # all there, as a check of the stored bars says too
    assert saved == Checker(store).day("NIFTY", date(2026, 1, 22))


@pytest.mark.req("DATA-03")
@tc("TC-F-09a-2")
@pytest.mark.parametrize("after", [0, 1, 3])
def test_a_stop_while_files_are_written_is_made_good_by_the_next_run(incoming, store, monkeypatch, after):
    folder = incoming / "truedata" / "options" / "NIFTY" / "2026-01-27"
    raw(folder / "23500CE.csv.gz", HEAD, [r for d in range(19, 24) for r in minutes(f"2026-01-{d}", 5, 100 + d)])
    clean = Store(store.root.with_name("clean"))
    importer.run(incoming, clean, NOW, quiet)
    honest, left = os.replace, [after]

    def replace(a, b):
        if not left[0]:
            raise KeyboardInterrupt
        left[0] -= 1
        honest(a, b)

    with monkeypatch.context() as m:
        m.setattr(os, "replace", replace)
        with pytest.raises(KeyboardInterrupt):
            importer.run(incoming, store, NOW, quiet)
    assert importer.run(incoming, store, NOW, quiet) == {date(2026, 1, d) for d in range(19, 24)}
    call = Instrument("options", "NIFTY", date(2026, 1, 27), 23_500, "CE")
    span = date(2026, 1, 1), date(2026, 1, 31)
    assert store.read(call, *span).bars == clean.read(call, *span).bars and len(clean.read(call, *span).bars) == 25
    importer.settled(store)
    assert importer.run(incoming, store, NOW, quiet) == set()


@pytest.mark.req("DATA-03")
@tc("TC-F-09a-2")
def test_a_raw_file_that_shrank_leaves_what_it_says_now(incoming, store):
    folder = incoming / "truedata" / "options" / "NIFTY" / "2026-01-27"
    raw(folder / "23500CE.csv.gz", HEAD, minutes("2026-01-22", 9, 100))
    gone = raw(folder / "23600CE.csv.gz", HEAD, minutes("2026-01-22", 9, 50))
    importer.run(incoming, store, NOW, quiet)
    raw(folder / "23500CE.csv.gz", HEAD, minutes("2026-01-22", 4, 100))
    gone.unlink()
    importer.run(incoming, store, NOW, quiet)
    day = date(2026, 1, 22)
    assert [len(store.read(Instrument("options", "NIFTY", date(2026, 1, 27), k, "CE"), day, day).bars)
            for k in (23_500, 23_600)] == [4, 0]


# --- the server's script, with stand-ins for root and Docker

DOCKER = """#!/bin/bash
case "$1" in
  run) echo 'docker: the name "/optiondesk-import" is already in use' >&2; exit 125 ;;
  inspect) echo image ;;
  *) echo 0123456789ab ;;  # the app, and the import that is still running
esac
"""


@pytest.mark.req("DATA-09")
@tc("TC-F-11-1")
@pytest.mark.skipif(not shutil.which("flock"), reason="needs flock")
def test_running_it_again_leaves_an_import_that_still_runs_alone(tmp_path):
    """When the Mac's connection drops, `docker run` dies with it and frees the lock, but its container goes on."""
    text = (Path(__file__).parents[2] / "deploy" / "prices.sh").read_text()
    text, changed = re.subn(r"(?m)^ROOT=.*$", f"ROOT='{tmp_path}/root'", text)
    assert changed == 1
    (tmp_path / "prices.sh").write_text(text)
    stubs = {"id": "echo 0", "install": 'mkdir -p "${@: -1}"', "rsync": ":", "apt-get": ":"}
    (tmp_path / "bin").mkdir()
    for name, body in (stubs | {"docker": DOCKER}).items():
        (tmp_path / "bin" / name).write_text(body if body.startswith("#!") else f"#!/bin/bash\n{body}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    (tmp_path / "root" / "incoming").mkdir(parents=True)
    in_use = tmp_path / "root" / "prices" / ".unpack-abc" / "2026-12-28" / "NIFTY.csv"
    in_use.parent.mkdir(parents=True)
    in_use.write_text("being read")
    r = subprocess.run(["bash", str(tmp_path / "prices.sh"), "import"], capture_output=True, text=True,
                       env=os.environ | {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"})
    assert r.returncode != 0  # one import at a time
    assert in_use.exists(), "the running import lost the files it was reading"
