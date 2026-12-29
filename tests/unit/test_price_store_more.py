"""The bar store against a plain Python dictionary (PBI F-08, #8): the tester's cases, prices made up."""
import random
from datetime import UTC, date, datetime, timedelta

import pytest

from optiondesk.prices.store import INDIA, Bar, Instrument, Store

SOURCES = ("zerodha", "truedata", "from_1s")
tc = pytest.mark.tc
INDEX = Instrument("index", "NIFTY")
FUTURE = Instrument("futures", "NIFTY")
CALL = Instrument("options", "NIFTY", date(2027, 1, 5), 25_300, "CE")
PUT = Instrument("options", "NIFTY", date(2027, 1, 5), 25_300, "PE")
LATER = Instrument("options", "NIFTY", date(2027, 1, 12), 25_300, "CE")  # the same strike and right, another expiry
DAYS = [date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 4)]  # over the end of a year


def made_up(draw: random.Random, start: datetime, source: str) -> Bar:
    prices = sorted(round(draw.uniform(0.05, 900), 2) for _ in range(4))
    return Bar(start, prices[1], prices[3], prices[0], prices[2], draw.choice([None, 0, draw.randrange(10**10)]),
               draw.choice([None, draw.randrange(10**8)]), source)


@pytest.mark.req("DATA-12", "DATA-03", "DATA-06")
@tc("TC-F-08-1", "TC-F-08-2", "TC-F-08-4", "TC-F-08-5")
@pytest.mark.parametrize("seed", range(3))
def test_any_order_of_writes_reads_like_a_dictionary(tmp_path, seed):
    draw, store = random.Random(seed), Store(tmp_path)
    kept: dict[tuple, Bar] = {}  # (instrument, source, start) -> the last bar written
    for _ in range(14):
        instrument = draw.choice([INDEX, FUTURE, CALL, PUT, LATER])
        starts = {datetime.combine(draw.choice(DAYS), datetime.min.time(), INDIA) + timedelta(minutes=m)
                  for m in draw.sample([0, *range(555, 575), 1439], 12)}
        bars = [made_up(draw, s, draw.choice(SOURCES)) for s in starts]
        draw.shuffle(bars)
        store.write(instrument, bars)
        kept |= {(instrument, b.source, b.start): b for b in bars}

    for _ in range(25):
        instrument = draw.choice([INDEX, FUTURE, CALL, PUT, LATER])
        first, last = sorted(draw.choices(DAYS, k=2))
        order = draw.sample(SOURCES, draw.randint(1, 3))
        as_of = draw.choice([None, datetime.combine(last, datetime.min.time(), INDIA) +
                             timedelta(minutes=draw.randrange(550, 580), seconds=draw.choice([0, 1, 59]))])
        want = {}
        for source in reversed(order):  # so the first in the order is put last, on top
            want |= {start: b for (i, s, start), b in kept.items() if i == instrument and s == source
                     and first <= start.date() <= last
                     and (as_of is None or start + timedelta(minutes=1) <= as_of)}
        back = store.read(instrument, first, last, sources=order, as_of=as_of and as_of.astimezone(UTC))
        assert back.bars == [want[start] for start in sorted(want)]
        assert {(f.parent.name, f.name.split(".")[-2]) for f in back.files} == {
            (str(start.date()), s) for (i, s, start) in kept
            if s in order and first <= start.date() <= last and (i.segment, i.expiry) == (
                instrument.segment, instrument.expiry)}
        whole = Store(tmp_path, [*order, *(set(SOURCES) - set(order))]).read(instrument, first, last).bars
        assert [b.start for b in whole] == sorted({start for (i, _, start) in kept if i == instrument
                                                   and first <= start.date() <= last})


@pytest.mark.req("DATA-06")
@tc("TC-F-08-2")
def test_as_of_never_falls_back_to_another_source_or_a_later_bar(tmp_path):
    store, start = Store(tmp_path), datetime(2026, 12, 31, 23, 59, tzinfo=INDIA)
    store.write(INDEX, [Bar(start, 1, 1, 1, 1, source="zerodha"), Bar(start, 2, 2, 2, 2, source="from_1s")])
    ends = datetime(2027, 1, 1, tzinfo=INDIA)  # known only in the next year

    def seen(moment):
        return [b.close for b in store.read(INDEX, DAYS[1], DAYS[1], as_of=moment).bars]

    assert seen(ends - timedelta(microseconds=1)) == [] and seen(ends) == [1]


@pytest.mark.req("DATA-12")
@tc("TC-F-08-1")
def test_a_stop_while_writing_leaves_the_old_bars_readable(tmp_path, monkeypatch):
    store, start = Store(tmp_path), datetime(2026, 12, 30, 9, 15, tzinfo=INDIA)
    old = Bar(start, 1, 1, 1, 1, source="zerodha")
    store.write(INDEX, [old])

    def stopped(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr("optiondesk.prices.store.os.replace", stopped)
    with pytest.raises(KeyboardInterrupt):
        store.write(INDEX, [Bar(start, 2, 2, 2, 2, source="zerodha")])
    monkeypatch.undo()
    assert store.read(INDEX, DAYS[0], DAYS[0]).bars == [old] and store.days("index", "NIFTY") == [DAYS[0]]
    store.write(INDEX, [Bar(start, 2, 2, 2, 2, source="zerodha")])
    assert [b.close for b in store.read(INDEX, DAYS[0], DAYS[0]).bars] == [2]
