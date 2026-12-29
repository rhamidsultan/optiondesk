"""Zerodha's minutes and minutes made from the 1-second recordings (PBI F-09b, #10). The prices are made up."""
import io
import tarfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from optiondesk.prices import importer
from optiondesk.prices.store import INDIA, Bar, Instrument, Store
from tests.price_files import NOW, minutes, quiet, raw

DAY, EXPIRY = date(2026, 12, 28), date(2026, 12, 29)
CALL = Instrument("options", "NIFTY", EXPIRY, 25_300, "CE")
LATE = Instrument("options", "NIFTY", date(2027, 1, 5), 25_900, "PE")
INDEX, VIX = Instrument("index", "NIFTY"), Instrument("index", "INDIAVIX")
SECONDS = "time,open,high,low,close,bid,ask,volume,oi,ticks,day_open,day_high"


def second(clock: str, price: float, high: float, low: float, close: float, total="", oi="", day=DAY,
           day_high="") -> str:
    return f"{day} {clock},{price},{high},{low},{close},,,{total},{oi},1,,{day_high}"


def heartbeat(day: date, first: str = "09:15:00", last: str = "09:20:01",
              but: tuple[str, str] = ("x", "x")) -> list[str]:
    """The index every second from `first` to `last`, with a hole from but[0] up to but[1]."""
    at, end = (datetime.fromisoformat(f"{day} {t}") for t in (first, last))
    out = []
    while at <= end:
        clock = f"{at:%H:%M:%S}"
        if not but[0] <= clock < but[1]:
            out.append(second(clock, *[25_300 + at.second] * 4, day=day))
        at += timedelta(seconds=1)
    return out


def recording(day: date = DAY, **beats) -> dict[str, list[str]]:
    call = [second("09:15:01", 74.1, 75, 73.3, 73.5, 1000, 500, day, 75),
            second("09:15:12", 78, 79, 78, 78.5, 1200, 510, day, 79)]
    call += [second(f"09:16:{s:02d}", 80 + s, 80.5 + s, 79.5 + s, 80.25 + s, 1300 + 10 * s, 520 + s, day, 80.5 + s)
             for s in range(60)]
    # 09:17 is silent; at 09:18 the exchange's high of the day rose to 141.7 between two ticks; it stops at 09:20:01
    call += [second("09:18:30", 90, 90, 90, 90, 2000, 600, day, 141.7), second("09:20:01", 7, 7, 7, 7, 2500, 700, day)]
    late = [second("09:18:02", 600, 601, 599, 600, 50_000, 9, day),
            second("09:18:40", 602, 602, 602, 602, 50_500, 9, day),
            second("09:19:05", 603, 603, 603, 603, 50_600, 8, day)]
    return {"2026-12-29_25300CE.csv": call, "2027-01-05_25900PE.csv": late, "NIFTY.csv": heartbeat(day, **beats),
            "INDIAVIX.csv": [second("09:15:11", 13.14, 13.14, 13.14, 13.14, day=day)]}


def folder(incoming: Path, files: dict[str, list[str]], day: date = DAY) -> None:
    for name, rows in files.items():
        raw(incoming / "sec1" / str(day) / name, SECONDS, rows)


def packed(incoming: Path, files: dict[str, list[str]], day: date = DAY) -> Path:
    path = incoming / "sec1" / f"{day}.tar.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tar:
        for name, rows in files.items():
            data = ("\n".join([SECONDS, *rows]) + "\n").encode()
            entry = tarfile.TarInfo(f"{day}/{name}")
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    return path


@pytest.fixture
def incoming(tmp_path) -> Path:
    (tmp_path / "incoming").mkdir()
    return tmp_path / "incoming"


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "store")


def bars(store: Store, instrument: Instrument, day: date = DAY) -> dict[str, Bar]:
    return {f"{b.start:%H:%M}": b for b in store.read(instrument, day, day).bars}


@pytest.mark.req("DATA-01", "DATA-03")
@pytest.mark.tc("TC-F-09b-1")
def test_zerodha_minutes_keep_their_source_with_and_without_volume(incoming, store):
    options = incoming / "options_1min" / "NIFTY" / "2026-12-29"
    raw(options / "25300CE.csv", "time,open,high,low,close,volume,oi", minutes("2026-12-28", 5, 100))
    raw(options / "25300PE.csv", "time,open,high,low,close", minutes("2026-12-28", 5, 70, ""))  # the first ones saved
    raw(incoming / "spot" / "NIFTY_minute.csv", "datetime,open,high,low,close,vix",
        minutes("2026-10-21", 3, 22_800, "15.7") + minutes("2026-10-22", 3, 22_900, "15.5"))
    importer.run(incoming, store, NOW, quiet)
    start = datetime(2026, 12, 28, 9, 15, tzinfo=INDIA)
    put = Instrument("options", "NIFTY", EXPIRY, 25_300, "PE")
    assert bars(store, CALL)["09:15"] == Bar(start, 100, 101.5, 99.05, 100.05, 65, 130, "zerodha")
    assert bars(store, put)["09:15"] == Bar(start, 70, 71.5, 69.05, 70.05, None, None, "zerodha")
    assert store.days("index", "NIFTY") == [date(2026, 10, 22)]  # up to 21 Oct that file is TrueData's
    assert {b.source for b in bars(store, INDEX, date(2026, 10, 22)).values()} == {"zerodha"}


@pytest.mark.req("DATA-06", "DATA-01")
@pytest.mark.tc("TC-F-09b-2")
@pytest.mark.parametrize("put_in", [folder, packed])
def test_seconds_become_minutes(incoming, store, put_in):
    put_in(incoming, recording())
    importer.run(incoming, store, NOW, quiet)
    start = datetime(2026, 12, 28, 9, 15, tzinfo=INDIA)
    minute = timedelta(minutes=1)
    assert bars(store, CALL) == {
        "09:15": Bar(start, 74.1, 79, 73.3, 78.5, 1200, 510, "from_1s"),  # all volume since the open is this minute's
        "09:16": Bar(start + minute, 80, 139.5, 79.5, 139.25, 690, 579, "from_1s"),  # 1890 - 1200
        "09:18": Bar(start + 3 * minute, 90, 141.7, 90, 90, 110, 600, "from_1s"),  # nothing at 09:17, so no bar
    }  # and none for 09:20, the minute in which the recording stopped
    assert list(bars(store, INDEX)) == ["09:15", "09:16", "09:17", "09:18", "09:19"]
    assert bars(store, INDEX)["09:19"].close == 25_359 and bars(store, INDEX)["09:19"].volume is None
    assert bars(store, VIX)["09:15"].close == 13.14
    late = bars(store, LATE)
    assert (late["09:18"].volume, late["09:19"].volume) == (None, 100)  # first seen at 09:18: that minute is not known
    assert not [p for p in store.root.iterdir() if p.name.startswith(".")]  # the unpacked day is gone


@pytest.mark.req("DATA-06")
@pytest.mark.parametrize("beats, index, call", [
    ({"first": "09:15:10"}, ["09:16", "09:17", "09:18", "09:19"], {"09:16": 690, "09:18": 110}),  # the usual start
    ({"but": ("09:17:20", "09:17:40")}, ["09:15", "09:16", "09:18", "09:19"],  # a hole of 20 seconds: how much was
     {"09:15": 1200, "09:16": 690, "09:18": None}),                            # traded in 09:18 alone is not known
    ({"but": ("09:16:50", "09:18:00")}, ["09:15", "09:18", "09:19"], {"09:15": 1200, "09:18": None}),
    ({"last": "09:19:55"}, ["09:15", "09:16", "09:17", "09:18", "09:19"], {"09:15": 1200, "09:16": 690, "09:18": 110}),
])
def test_a_minute_the_recording_did_not_cover_is_left_out(incoming, store, beats, index, call):
    folder(incoming, recording(**beats))
    importer.run(incoming, store, NOW, quiet)
    assert list(bars(store, INDEX)) == index
    assert {clock: b.volume for clock, b in bars(store, CALL).items()} == call


@pytest.mark.req("DATA-03")
def test_an_expiry_that_a_corrected_recording_no_longer_has_is_removed(incoming, store):
    folder(incoming, recording())
    importer.run(incoming, store, NOW, quiet)
    assert bars(store, LATE)
    (incoming / "sec1" / str(DAY) / "2027-01-05_25900PE.csv").unlink()
    importer.run(incoming, store, NOW, quiet)
    assert not bars(store, LATE) and bars(store, CALL)


@pytest.mark.req("DATA-03")
@pytest.mark.tc("TC-F-09b-3")
def test_the_same_recording_again_changes_nothing(incoming, store):
    packed(incoming, recording())
    raw(incoming / "sec1" / f"{DAY}.sha256sums", "x", [])
    assert importer.run(incoming, store, NOW, quiet) == {DAY}
    importer.settled(store)
    before = {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()}
    assert importer.run(incoming, store, NOW, quiet) == set()
    assert {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()} == before


@pytest.mark.req("DATA-01")
@pytest.mark.tc("TC-F-09b-4")
def test_twenty_samples_are_worked_out_a_second_time(incoming, store, monkeypatch):
    packed(incoming, recording())
    packed(incoming, recording(date(2026, 12, 24)), date(2026, 12, 24))
    raw(incoming / "options_1min" / "NIFTY" / "2026-12-29" / "25300CE.csv", "time,open,high,low,close,volume,oi",
        minutes("2026-12-28", 5, 100))
    importer.run(incoming, store, NOW, quiet)
    log = importer.read_log(store)["units"]
    seconds = [e["samples_compared"] for k, e in log.items() if k.startswith("from_1s/")]
    assert len(seconds) == 2 and sum(seconds) == 20
    assert log["zerodha/options/2026-12-29"]["samples_compared"] == 20

    honest = importer._minutes
    monkeypatch.setattr(importer, "_minutes", lambda *a: honest(*a).replace("arg_max(close", "arg_min(close"))
    other = Store(store.root.with_name("other"))
    with pytest.raises(importer.ImportFailed, match="the file has"):
        importer.run(incoming, other, NOW, quiet)


@pytest.mark.req("DATA-01")
@pytest.mark.parametrize("damage, message", [
    (lambda p: p.write_bytes(p.read_bytes()[:200]), "cannot be unpacked"),
    (lambda p: p.rename(p.with_name("monday.tar.gz")), "does not start with a day"),
    (lambda p: p.rename(p.with_name("2026-12-27.tar.gz")), "holds no prices"),  # a Sunday, and another day inside
    (lambda p: (p.parent / "2026-12-28").mkdir(), "there twice"),
    (lambda p: (p.parent / "readme.txt").write_text(""), "not a recorded day"),
    (lambda p: packed(p.parents[1], {k: v for k, v in recording().items() if k != "NIFTY.csv"}), "no NIFTY.csv"),
])
def test_a_damaged_recording_stops_the_import(incoming, store, damage, message):
    damage(packed(incoming, recording()))
    with pytest.raises(importer.ImportFailed, match=message):
        importer.run(incoming, store, NOW, quiet)
    assert store.days("options", "NIFTY") == []


@pytest.mark.req("DATA-03")
def test_a_recording_of_another_day_inside_the_folder_is_left_out(incoming, store):
    files = recording()
    files["NIFTY.csv"] = [second("15:29:59", 5, 5, 5, 5, day=date(2026, 12, 24)), *files["NIFTY.csv"]]
    folder(incoming, files)
    importer.run(incoming, store, NOW, quiet)
    assert store.days("index", "NIFTY") == [DAY]
