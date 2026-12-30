"""The bar store (PBI F-08, #8). Prices here are made up."""
import re
from datetime import UTC, date, datetime, timedelta

import duckdb
import pytest

from optiondesk import settings
from optiondesk.prices.store import INDIA, Bar, Instrument, Store, StoreError

EXPIRY = date(2026, 1, 27)
CALL = Instrument("options", "NIFTY", EXPIRY, 23_500, "CE")
INDEX = Instrument("index", "NIFTY")


def at(text: str) -> datetime:
    return datetime.fromisoformat(f"2026-01-{text}").replace(tzinfo=INDIA)


def bar(start, close=100.0, source="truedata", **more) -> Bar:
    return Bar(start, close, close + 1, close - 1, close, more.pop("volume", 65), more.pop("oi", 130), source)


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path)


@pytest.mark.req("DATA-12")
@pytest.mark.tc("TC-F-08-1")
@pytest.mark.parametrize("instrument, name", [(CALL, "2026-01-27.truedata.parquet"), (INDEX, "truedata.parquet")])
def test_round_trip_keeps_values_zone_and_source(store, instrument, name):
    bars = [Bar(at("22 09:15"), 101.05, 103.1, 99.95, 102.0, 650, 1300, "truedata"),
            Bar(at("22 09:16"), 102.0, 102.0, 102.0, 102.0, 0, 1300, "truedata"),
            Bar(at("22 09:17"), 12.8975, 12.9, 12.8975, 12.9, None, None, "truedata")]
    written = store.write(instrument, reversed(bars))
    day = date(2026, 1, 22)
    assert written == [store.root / "1m" / instrument.segment / "NIFTY" / "2026" / "01" / "2026-01-22" / name]
    back = store.read(instrument, day, day)
    assert back.bars == bars and back.files == written
    assert all(str(b.start.tzinfo) == "Asia/Kolkata" for b in back.bars)
    columns = duckdb.sql(f"SELECT column_name, column_type FROM (DESCRIBE SELECT * FROM '{written[0]}')").fetchall()
    assert [c for c, _ in columns] == ["expiry", "strike", "right", "start", "open", "high", "low", "close", "volume",
                                       "oi", "source"]
    assert dict(columns)["start"] == "TIMESTAMP WITH TIME ZONE"  # an instant, not a wall-clock time
    assert not list(store.root.rglob(".*"))  # no temporary file is left


@pytest.mark.req("DATA-06")
@pytest.mark.tc("TC-F-08-2")
def test_a_bar_is_not_known_before_it_ends(store):
    store.write(CALL, [bar(at("22 10:14")), bar(at("22 10:15")), bar(at("22 10:16"))])
    day = date(2026, 1, 22)

    def seen(moment):
        return [f"{b.start:%H:%M}" for b in store.read(CALL, day, day, as_of=moment).bars]

    assert bar(at("22 10:15")).known_at == at("22 10:16")
    assert seen(at("22 10:15")) == ["10:14"]
    assert seen(at("22 10:16") - timedelta(seconds=1)) == ["10:14"]
    assert seen(at("22 10:16")) == ["10:14", "10:15"]
    assert seen(datetime(2026, 1, 22, 4, 46, tzinfo=UTC)) == ["10:14", "10:15"]
    with pytest.raises(StoreError, match="no time zone"):
        store.read(CALL, day, day, as_of=datetime(2026, 1, 22, 10, 15))


@pytest.mark.req("DATA-07")
@pytest.mark.tc("TC-F-08-3")
def test_a_time_without_a_zone_is_refused_and_nothing_is_written(store):
    with pytest.raises(StoreError, match="no time zone"):
        store.write(CALL, [bar(at("22 09:15")), bar(datetime(2026, 1, 22, 9, 16))])
    assert not list(store.root.iterdir())


@pytest.mark.req("DATA-07")
@pytest.mark.tc("TC-F-08-6")
def test_other_zones_become_india_time_and_choose_the_india_day(store):
    store.write(CALL, [bar(datetime(2026, 1, 22, 3, 45, tzinfo=UTC)),
                       bar(datetime(2026, 1, 22, 20, 0, tzinfo=UTC))])
    back = store.read(CALL, date(2026, 1, 22), date(2026, 1, 22)).bars
    assert [b.start.isoformat() for b in back] == ["2026-01-22T09:15:00+05:30"]
    assert store.days("options", "NIFTY") == [date(2026, 1, 22), date(2026, 1, 23)]


@pytest.mark.req("DATA-12")
@pytest.mark.tc("TC-F-08-4")
def test_five_days_open_five_files_of_two_years(store, monkeypatch):
    first = datetime(2024, 10, 15, 9, 15, tzinfo=INDIA)
    days = [first + timedelta(days=7 * i) for i in range(104)]
    other = Instrument("options", "NIFTY", date(2026, 2, 3), 23_500, "CE")
    for i, d in enumerate(days):
        if i in (0, 49, 50, 51, 52, 53, 54, 103):
            store.write(CALL, [bar(d, 100 + i)])
            store.write(other, [bar(d, 500 + i)])
        else:  # only its place matters: a file that cannot be read shows that it is not opened
            path = store.folder("options", "NIFTY", d.date()) / f"{EXPIRY}.truedata.parquet"
            path.parent.mkdir(parents=True)
            path.write_text("not parquet")
    back = store.read(CALL, days[50].date(), days[54].date())
    assert [b.close for b in back.bars] == [150, 151, 152, 153, 154]
    assert [f.parent.name for f in back.files] == [str(d.date()) for d in days[50:55]]
    assert {f.name for f in back.files} == {f"{EXPIRY}.truedata.parquet"}  # not the other expiry's


@pytest.mark.req("DATA-03")
@pytest.mark.tc("TC-F-08-5")
def test_both_sources_are_kept_and_the_order_picks(store):
    minute = at("22 09:15")
    store.write(CALL, [bar(minute, 100, "truedata"), bar(minute + timedelta(minutes=1), 101, "truedata"),
                       bar(minute, 200, "zerodha"), bar(minute + timedelta(minutes=2), 302, "from_1s")])
    day = date(2026, 1, 22)

    def picked(s, **more):
        return [(b.close, b.source) for b in s.read(CALL, day, day, **more).bars]

    assert picked(Store(store.root, ["zerodha", "truedata", "from_1s"])) == [
        (200, "zerodha"), (101, "truedata"), (302, "from_1s")]
    assert picked(Store(store.root, ["truedata", "zerodha", "from_1s"]))[0] == (100, "truedata")
    assert picked(store, sources=["truedata"]) == [(100, "truedata"), (101, "truedata")]  # one source, never mixed
    assert [f.name for f in store.read(CALL, day, day, sources=["zerodha"]).files] == [f"{EXPIRY}.zerodha.parquet"]
    assert picked(store) == picked(Store(store.root, settings.prices().source_order))
    with pytest.raises(StoreError, match="paper"):
        store.read(CALL, day, day, sources=["paper"])
    with pytest.raises(StoreError, match="none"):
        store.read(CALL, day, day, sources=[])


@pytest.mark.req("DATA-12")
def test_writing_again_replaces_the_same_bars_and_keeps_the_others(store):
    put = Instrument("options", "NIFTY", EXPIRY, 23_500, "PE")
    store.write(CALL, [bar(at("22 09:15"), 100), bar(at("22 09:16"), 101)])
    store.write(put, [bar(at("22 09:15"), 50)])
    store.write(CALL, [bar(at("22 09:16"), 111), bar(at("22 09:17"), 112)])
    day = date(2026, 1, 22)
    assert [b.close for b in store.read(CALL, day, day).bars] == [100, 111, 112]
    assert [b.close for b in store.read(put, day, day).bars] == [50]


@pytest.mark.req("DATA-12")
def test_nothing_stored_is_an_empty_answer(store):
    back = store.read(CALL, date(2026, 1, 22), date(2026, 1, 23))
    assert back.bars == [] and back.files == [] and store.days("index", "NIFTY") == []
    assert store.write(CALL, []) == []


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("wrong, message", [
    (lambda: Instrument("options", "NIFTY"), "needs an expiry"),
    (lambda: Instrument("options", "NIFTY", EXPIRY, 23_500, "C"), "CE or PE"),
    (lambda: Instrument("options", "NIFTY", EXPIRY, 0, "CE"), "strike"),
    (lambda: Instrument("options", "NIFTY", at("27 09:15"), 23_500, "CE"), "expiry"),
    (lambda: Instrument("index", "NIFTY", EXPIRY), "only options"),
    (lambda: Instrument("cash", "NIFTY"), "segment"),
    (lambda: Instrument("index", "../etc"), "underlying"),
])
def test_an_instrument_that_makes_no_sense_is_refused(wrong, message):
    with pytest.raises(StoreError, match=message):
        wrong()


@pytest.mark.req("DATA-12", "DATA-03")
@pytest.mark.parametrize("bars, message", [
    ([bar(at("22 09:15:30"))], "whole minute"),
    ([bar(at("22 09:15"), source="")], "source"),
    ([bar(at("22 09:15")), bar(at("22 09:15"), 7)], "two bars"),
])
def test_a_bar_that_does_not_fit_is_refused(store, bars, message):
    with pytest.raises(StoreError, match=message):
        store.write(CALL, bars)


@pytest.mark.req("DATA-03")
@pytest.mark.parametrize("line, instead, message", [
    ("source_order = .*", 'source_order = ["zerodha", "truedata"]', "from_1s"),
    ("source_order = .*", 'source_order = ["zerodha", "truedata", "from_1s", "zerodha"]', "once"),
    ("source_order = .*", "", "source_order"),
    ("zerodha_index_from = .*", 'zerodha_index_from = "22 Oct"', "must be a day"),
])
def test_wrong_settings_stop_the_start(tmp_path, line, instead, message):
    text, changed = re.subn(line, instead, settings.FILE.read_text())
    assert changed == 1
    (tmp_path / "settings.toml").write_text(text)
    with pytest.raises(settings.SettingsError, match=message):
        settings.load(tmp_path / "settings.toml")
