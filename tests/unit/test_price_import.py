"""Importing raw price files (PBI F-09a, #9). The files here are made up, in the shape the owner's files have."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from optiondesk.prices import importer
from optiondesk.prices.__main__ import main
from optiondesk.prices.store import INDIA, Bar, Instrument, Store
from tests.price_files import NOW, minutes, quiet, raw

EXPIRY = date(2026, 1, 27)
CALL = Instrument("options", "NIFTY", EXPIRY, 23_500, "CE")
INDEX, VIX = Instrument("index", "NIFTY"), Instrument("index", "INDIAVIX")
FUTURE = Instrument("futures", "NIFTY")


HEAD = "timestamp,open,high,low,close,volume,oi"


@pytest.fixture
def incoming(tmp_path) -> Path:
    root = tmp_path / "incoming"
    under, options = root / "truedata" / "underlying", root / "truedata" / "options" / "NIFTY"
    raw(under / "NIFTY_50_1min.csv.gz", HEAD,
        minutes("2024-10-15", 3, 25_000, "0,0") + minutes("2026-01-22", 3, 23_500))
    raw(under / "INDIA_VIX_1min.csv.gz", HEAD, minutes("2024-10-15", 3, 12.8975, "0,0"))
    raw(under / "NIFTY-I_1min.csv.gz", HEAD, minutes("2026-01-22", 3, 23_550))
    raw(under / "NIFTY_BANK_1min.csv.gz", HEAD, minutes("2026-01-22", 3, 50_000))  # not NIFTY: left alone for now
    raw(options / "2024-10-17" / "25000PE.csv.gz", HEAD, minutes("2024-10-15", 5, 90))
    raw(options / "2026-01-27" / "23500CE.csv.gz", HEAD, minutes("2026-01-22", 5, 100) + minutes("2026-01-23", 5, 110))
    raw(options / "2026-01-27" / "23500PE.csv.gz", HEAD, minutes("2026-01-22", 5, 80))
    (options / "2026-01-27" / ".DS_Store").write_text("the Mac's own file")
    return root


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "store")


def contents(store: Store) -> dict[str, bytes]:
    return {str(p.relative_to(store.root)): p.read_bytes() for p in store.root.rglob("*") if p.is_file()}


@pytest.mark.req("DATA-01", "DATA-03")
@pytest.mark.tc("TC-F-09a-1")
def test_every_kind_of_truedata_file_lands_with_its_source(incoming, store):
    changed = importer.run(incoming, store, NOW, quiet)
    assert changed == {date(2024, 10, 15), date(2026, 1, 22), date(2026, 1, 23)}
    first, last = date(2024, 1, 1), date(2026, 12, 31)
    assert store.days("index", "NIFTY") == [date(2024, 10, 15), date(2026, 1, 22)]
    assert store.days("options", "NIFTY") == [date(2024, 10, 15), date(2026, 1, 22), date(2026, 1, 23)]
    assert [len(store.read(i, date(2026, 1, 22), date(2026, 1, 23)).bars) for i in (INDEX, FUTURE, CALL)] == [3, 3, 10]
    bar = store.read(CALL, date(2026, 1, 22), date(2026, 1, 22)).bars[1]
    assert bar == Bar(datetime(2026, 1, 22, 9, 16, tzinfo=INDIA), 101, 102.5, 100.05, 101.05, 65, 130, "truedata")
    assert store.read(VIX, date(2024, 10, 15), date(2024, 10, 15)).bars[0].open == 12.8975
    log = json.loads((store.root / "imports.json").read_text())["units"]
    assert log["truedata/options/2024-10-17"]["first_day"] == "2024-10-15"  # how far back the options go
    assert log["truedata/options/2026-01-27"] | {"sha256": ""} == {
        "sha256": "", "source": "truedata", "files": 2, "bars": 15, "first_day": "2026-01-22",
        "last_day": "2026-01-23", "samples_compared": log["truedata/options/2026-01-27"]["samples_compared"],
        "imported_at": "2026-12-29T21:00:00+05:30"}
    assert not (store.root / "1m" / "index" / "BANKNIFTY").exists() and first < last


@pytest.mark.req("DATA-03")
@pytest.mark.tc("TC-F-09a-2")
def test_the_same_files_again_change_nothing(incoming, store):
    importer.run(incoming, store, NOW, quiet)
    importer.settled(store)
    before = contents(store)
    said = []
    assert importer.run(incoming, store, NOW + timedelta(days=1), said.append) == set()
    assert contents(store) == before and said == ["0 new or changed parts to import"]


@pytest.mark.req("DATA-03")
def test_a_file_that_grew_is_imported_again_and_only_that_part(incoming, store):
    importer.run(incoming, store, NOW, quiet)
    importer.settled(store)
    folder = incoming / "truedata" / "options" / "NIFTY" / "2026-01-27"
    raw(folder / "23500CE.csv.gz", HEAD, minutes("2026-01-22", 4, 100) + minutes("2026-01-27", 5, 5))
    said = []
    changed = importer.run(incoming, store, NOW, said.append)
    assert changed == {date(2026, 1, 22), date(2026, 1, 23), date(2026, 1, 27)}
    assert store.days("options", "NIFTY") == [date(2024, 10, 15), date(2026, 1, 22), date(2026, 1, 27)]  # 23 is gone
    assert len(said) == 2 and "2026-01-27" in said[1]
    assert len(store.read(CALL, date(2026, 1, 22), date(2026, 1, 22)).bars) == 4  # as the file says now


@pytest.mark.req("DATA-01")
@pytest.mark.tc("TC-F-09a-3")
def test_twenty_samples_of_each_kind_are_compared_with_the_raw_files(incoming, store, monkeypatch):
    importer.run(incoming, store, NOW, quiet)
    log = importer.read_log(store)["units"]
    kinds = {}
    for key, entry in log.items():
        kind = "truedata/options" if "options" in key else key
        kinds[kind] = kinds.get(kind, 0) + entry["samples_compared"]
    assert kinds == {"truedata/options": 20, "truedata/NIFTY_50_1min.csv.gz": 20,
                     "truedata/INDIA_VIX_1min.csv.gz": 20, "truedata/NIFTY-I_1min.csv.gz": 20}

    honest = Store.put
    def wrong_by_one_paisa(self, con, *place, **more):
        con.execute("UPDATE new_bars SET low = low - 0.01")
        return honest(self, con, *place, **more)
    monkeypatch.setattr(Store, "put", wrong_by_one_paisa)
    other = Store(store.root.with_name("other"))
    with pytest.raises(importer.ImportFailed, match="the file has"):
        importer.run(incoming, other, NOW, quiet)
    assert importer.read_log(other)["units"] == {}  # so the next run tries it again


@pytest.mark.req("DATA-03")
def test_an_import_stopped_half_way_remembers_the_days_it_changed(incoming, store):
    importer.run(incoming, store, NOW, quiet)
    importer.settled(store)
    under, options = incoming / "truedata" / "underlying", incoming / "truedata" / "options" / "NIFTY"
    raw(under / "NIFTY_50_1min.csv.gz", HEAD, minutes("2024-10-15", 2, 25_000) + minutes("2026-01-22", 3, 23_500))
    broken = raw(options / "2026-01-27" / "23500PE.csv.gz", HEAD, ["2026-01-22 09:15:00,1,1,1,abc,0,0"])
    with pytest.raises(importer.ImportFailed):
        importer.run(incoming, store, NOW, quiet)
    raw(broken, HEAD, minutes("2026-01-22", 5, 80))
    assert date(2024, 10, 15) in importer.run(incoming, store, NOW, quiet)
    importer.settled(store)
    assert importer.run(incoming, store, NOW, quiet) == set()


@pytest.mark.req("DATA-01")
@pytest.mark.parametrize("name, header, rows, message", [
    ("notes.csv.gz", HEAD, [], "not the name of a contract"),
    ("23600CE.csv.gz", "time,price", ["2026-01-22 09:15:00,5"], "unexpected columns"),
    ("23600CE.csv.gz", HEAD, ["2026-01-22 09:15:00,abc,1,1,1,0,0"], "23600CE"),
    ("23600CE.csv.gz", HEAD, ["2026-01-22 09:15:00,1,1"], "23600CE"),
    ("23600CE.csv.gz", HEAD, ["2026-01-22 09:15:00,1,1,1,,0,0"], "without a price"),
    ("23600CE.csv.gz", HEAD, ["2026-01-22 09:15:00,1,nan,1,1,0,0"], "without a price"),
])
def test_a_file_that_cannot_be_read_stops_the_import(incoming, store, name, header, rows, message):
    raw(incoming / "truedata" / "options" / "NIFTY" / "2026-01-27" / name, header, rows)
    with pytest.raises(importer.ImportFailed, match=message):
        importer.run(incoming, store, NOW, quiet)
    assert "truedata/options/2026-01-27" not in importer.read_log(store)["units"]


@pytest.mark.req("DATA-01")
def test_the_command_says_what_it_did(incoming, store, tmp_path, capsys):
    assert main(["import", str(incoming), str(store.root)]) == 0
    out = capsys.readouterr().out
    assert "5 new or changed parts" in out and "15 bars of 2 files, 2026-01-22 to 2026-01-23" in out
    trading_days = len(list((store.root / "dq" / "NIFTY").iterdir()))  # the empty ones in between too
    assert trading_days > 300 and out.endswith(f"Done: 3 days changed, {trading_days} days checked.\n")
    assert importer.read_log(store)["last_change"]["reports"] == "dq/NIFTY"
    assert main(["import", str(incoming), str(store.root)]) == 0
    assert capsys.readouterr().out.endswith("Done: nothing new.\n")
    assert main(["import", str(tmp_path / "nowhere"), str(store.root)]) == 2
    raw(incoming / "truedata" / "options" / "NIFTY" / "2026-01-27" / "x.csv", HEAD, [])
    assert main(["import", str(incoming), str(store.root)]) == 1
    assert "Import stopped: " in capsys.readouterr().err
