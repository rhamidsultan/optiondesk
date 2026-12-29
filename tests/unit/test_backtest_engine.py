"""The straddle on stored prices (PBI B-04, #27). Prices are made up and simple enough to work the day out by hand;
days, hours, expiries, lots and charges come from the real tables."""
import json
from datetime import date, time
from decimal import Decimal as D

import pytest

from optiondesk.backtest.__main__ import main
from optiondesk.backtest.engine import Backtest, as_text
from optiondesk.prices.store import Store
from tests.price_files import any_day, fill, report

pytestmark = pytest.mark.req("BT-08", "NFR-05")
tc = pytest.mark.tc
DAY, EXPIRY = date(2026, 1, 22), date(2026, 1, 27)
STRIKES = range(23_400, 23_650, 50)
# Every bar opens and closes at this price, with its high ₹1 above and its low ₹1 below.
STORY = ("CASE WHEN \"right\" = 'CE' THEN CASE WHEN clock < '10:00' THEN 100 WHEN clock < '10:30' THEN 135 ELSE 90 END "
         "ELSE CASE WHEN clock < '10:00' THEN 100 ELSE 60 END END + abs(strike - 23500)")


def prices(root, *, story: str = STORY, index: str = "23490 + hour(start)", but: str = "TRUE") -> Store:
    store = Store(root)
    fill(store, DAY, price=index)
    fill(store, DAY, expiry=EXPIRY, strikes=STRIKES, price=story, but=but)
    report(store, DAY, expiry=EXPIRY)
    return store


def costs(orders: list[tuple[str, str]], units: int) -> float:
    """Rupees, from the rates of 22 Jan 2026: Rs 20 an order; STT 0.1% of sales; NSE 0.03553% and SEBI Rs 10 a crore;
    stamp 0.003% of purchases; GST 18% of brokerage and fees."""
    out = 0.0
    for side, price in orders:
        amount = float(price) * units
        fees = amount * (0.0003553 + 0.000001)
        out += 20 + fees + 0.18 * (20 + fees) + amount * (0.001 if side == "sell" else 0.00003)
    return out


@tc("TC-B-04-1", "TC-B-04-3")
def test_a_day_worked_out_by_hand(tmp_path):
    day = Backtest(prices(tmp_path), any_day()).day(DAY)
    assert (day.state, day.expiry, day.strike, day.index, day.quantity) == ("traded", EXPIRY, 23_500, D("23499.00"), 65)
    told = [(f"{t.at:%H:%M}", t.side, t.right, str(t.price), t.reason) for t in day.trades]
    # Sold at 100 - 0.25; stops at 129.675 -> 129.70. At 10:00 the call opens at 135: bought there, 0.50 worse; from
    # 10:01 on the put's stop is at its sold price. At 10:30 the call opens at 90, below its first price: sold at
    # 90 - 0.25. The rest at 15:15, 0.25 above the price.
    assert told == [("09:20", "sell", "CE", "99.75", "entry"), ("09:20", "sell", "PE", "99.75", "entry"),
                    ("10:00", "buy", "CE", "135.50", "stopped"), ("10:30", "sell", "CE", "89.75", "sold again"),
                    ("15:15", "buy", "CE", "90.25", "square-off"), ("15:15", "buy", "PE", "60.25", "square-off")]
    assert [(f"{m.at:%H:%M}", m.right, m.kind, str(m.price)) for m in day.moves] == [
        ("10:00", "PE", "stop moved", "99.75")]
    assert day.gross == 65 * (9975 + 9975 - 13550 + 8975 - 9025 - 6025) == 21_125
    by_hand = costs([(side, price) for _, side, _, price, _ in told], 65)
    assert day.charges == pytest.approx(by_hand * 100, abs=12) and day.net == day.gross - day.charges
    assert day.slippage == 65 * (25 + 25 + 50 + 25 + 25 + 25)
    assert {t.source for t in day.trades} == {"truedata"} and day.trades[2].high == 136
    assert all(type(n) is int for n in (day.gross, day.charges, day.slippage, day.net))
    assert (day.waited, day.unseen, day.both_crossed, day.only_touched) == (0, 0, 0, 0)
    assert day.sources == {"truedata": 750}


@tc("TC-B-04-4")
def test_the_same_prices_give_the_same_bytes(tmp_path):
    spec, first, last = any_day(reentries=3), date(2026, 1, 20), date(2026, 1, 27)
    store = prices(tmp_path / "a")
    other = Store(tmp_path / "b")
    fill(other, DAY, expiry=EXPIRY, strikes=STRIKES, price=STORY)  # written in another order
    fill(other, DAY, price="23490 + hour(start)")
    report(other, DAY, expiry=EXPIRY)
    texts = {as_text(list(Backtest(s, spec).run(first, last))) for s in (store, store, other)}
    assert len(texts) == 1
    days = [json.loads(line) for line in texts.pop().splitlines()]
    assert [d["date"][8:] for d in days] == ["20", "21", "22", "23", "27"]  # the 26th was a holiday


@tc("TC-B-04-1")
def test_only_one_minute_at_a_time_reaches_the_strategy(tmp_path, monkeypatch):
    seen = []
    from optiondesk.backtest import session
    monkeypatch.setattr(session.Session, "minute", lambda self, at, bars: seen.append((at, bars)))
    Backtest(prices(tmp_path, but="clock != '11:11'"), any_day()).day(DAY)
    assert len(seen) == 375 and [f"{at:%H:%M}" for at, _ in seen[::374]] == ["09:15", "15:29"]
    assert all(a < b for (a, _), (b, _) in zip(seen, seen[1:], strict=False))
    assert seen[116][1] == {"CE": None, "PE": None} and seen[60][1]["CE"].open == 135


@tc("TC-B-04-5")
@pytest.mark.parametrize("expiry, last", [("2026-12-29", "15:29"), ("2027-01-05", "15:44")])
def test_a_contract_is_followed_to_its_own_close(tmp_path, expiry, last):
    """Since 7 Dec 2026 an expiring contract stops 15 minutes before the others; the index stands still from 15:30."""
    store, day = Store(tmp_path), date(2026, 12, 29)
    fill(store, day, price="25250")
    for e in ("2026-12-29", "2027-01-05"):
        fill(store, day, expiry=date.fromisoformat(e), last="15:44", strikes=range(25_250, 25_300, 50), price="100",
             but="clock < '15:26' OR clock > '15:28'")
    report(store, day)
    spec = any_day(min_dte=0 if expiry == "2026-12-29" else 1, exit_time=time(15, 28))
    found = Backtest(store, spec).day(day)
    assert str(found.expiry) == expiry and found.trades[-1].reason == "square-off"
    assert f"{found.trades[-1].at:%H:%M}" == "15:29"
    assert sum(found.sources.values()) == 2 * (372 if last == "15:29" else 387)


@tc("TC-B-04-3")
def test_an_order_above_the_exchanges_limit_goes_out_in_parts(tmp_path):
    store = prices(tmp_path)
    one, many = (Backtest(store, any_day(lots=n)).day(DAY) for n in (1, 28))  # 1,820 units; at most 1,800 in one order
    assert many.quantity == 1_820 and many.gross == 28 * one.gross
    brokerage = 2 * 20 * 1.18  # rupees of an order: one more for each of the 6
    assert many.charges - 28 * one.charges == pytest.approx(-100 * 6 * (28 - 2) * brokerage / 2, abs=200)


def test_the_command_line(tmp_path, capsys):
    prices(tmp_path / "store")
    out, spec = tmp_path / "days.jsonl", tmp_path / "mine"
    spec.write_text(any_day(reentries=0).text())
    asked = [str(tmp_path / "store"), "--from", "2026-01-21", "--to", "2026-01-22"]
    assert main([*asked, "--out", str(out), "--spec", str(spec)]) == 0
    printed = capsys.readouterr().out
    assert "2026-01-21  left: its prices are not here, or not checked" in printed and "1 of 2 days traded" in printed
    assert "second calculation: 1 of 1 days agree" in printed
    assert "stops 1  re-entries 0" in printed and len(out.read_text().splitlines()) == 2
    spec.write_text("{}")
    assert main([*asked, "--spec", str(spec)]) == 1 and "Stopped" in capsys.readouterr().err


def test_a_wrong_folder_is_a_fault(tmp_path, capsys):
    assert main([str(tmp_path / "nothing"), "--from", "2026-01-20", "--to", "2026-01-27"]) == 1
    assert "there are no prices of NIFTY" in capsys.readouterr().err
