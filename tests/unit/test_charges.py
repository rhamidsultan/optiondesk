"""F-05 (#5): charges by date. Expected paise are worked by hand, in the comments."""
from datetime import date
from decimal import Decimal

import pytest

from optiondesk.charges import Charges, Order, expiry_charges, order_charges
from optiondesk.reference import DATA, TableError, load_table
from optiondesk.rules import COLUMNS, RuleMissing, Rules

pytestmark = pytest.mark.req("MKT-05")
tc = pytest.mark.tc
D = date.fromisoformat
RATES = {"brokerage_order_rs": "20", "brokerage_expiry_rs": "20", "stt_sell_pct": "0.1", "stt_exercise_pct": "0.125",
         "exchange_pct": "0.0325", "ipft_pct": "0", "sebi_pct": "0.0001", "stamp_buy_pct": "0.003", "gst_pct": "18"}


def order(side, on, *trades, segment="NFO"):
    return Order(segment, side, D(on), tuple((Decimal(p), q) for p, q in trades or (("100", 65),)))


@pytest.fixture
def make(tmp_path):
    def make(**changed):
        rows = [f"{n},TX,{v},decimal,trade_date,2025-01-01,,,,s" for n, v in {**RATES, **changed}.items() if v]
        (tmp_path / "a.csv").write_text("\n".join([",".join(COLUMNS), *rows]) + "\n")
        return Rules(tmp_path)
    return make


@tc("TC-F-05-1")
def test_one_lot_sold_and_bought_today():
    # premium 6,500: STT 9.75; exchange 2.3094; IPFT 0.0000065; SEBI 0.0065; GST 18% of 22.3159 = 4.0169
    sold = order_charges(order("sell", "2026-12-24"))
    assert sold == Charges(brokerage=2000, stt=975, exchange=231, ipft=0, sebi=1, stamp=0, gst=402)
    assert sold.total == 3609
    # stamp 0.195 rounds up to 0.20
    bought = order_charges(order("buy", "2026-12-24"))
    assert bought == Charges(brokerage=2000, stt=0, exchange=231, ipft=0, sebi=1, stamp=20, gst=402)
    assert bought.total == 2654


@tc("TC-F-05-1")
def test_another_segment_with_made_up_rates(make):
    # premium 10,000: STT 10; exchange 3.25; SEBI 0.01; GST 18% of 23.26 = 4.1868
    got = order_charges(order("sell", "2025-06-02", ("500", 20), segment="TX"), make())
    assert got == Charges(brokerage=2000, stt=1000, exchange=325, ipft=0, sebi=1, stamp=0, gst=419)


@tc("TC-F-05-2")
def test_stt_on_both_sides_of_every_change():
    for on, paise in (("2023-03-31", 325), ("2023-04-03", 406), ("2024-09-30", 406), ("2024-10-01", 650),
                      ("2026-03-30", 650), ("2026-04-01", 975)):
        assert order_charges(order("sell", on)).stt == paise, on
        assert order_charges(order("buy", on)).stt == 0, on


def test_exchange_charge_and_ipft_on_both_sides_of_every_change():
    # premium 10,00,000, in paise
    for on, exchange, ipft in (("2023-03-31", 53000, 0), ("2023-04-03", 50000, 500), ("2024-03-28", 50000, 500),
                               ("2024-04-01", 49500, 500), ("2024-09-30", 49500, 500), ("2024-10-01", 35030, 500),
                               ("2026-02-27", 35030, 500), ("2026-03-02", 35530, 0)):
        got = order_charges(order("buy", on, ("100", 10_000)))
        assert (got.exchange, got.ipft) == (exchange, ipft), on


@tc("TC-F-05-3")
def test_a_long_option_exercised_pays_stt_on_its_value():
    def held(position, on, intrinsic):
        return expiry_charges("NFO", position, D(on), intrinsic=Decimal(intrinsic), quantity=65)

    # 40 x 65 = 2,600: 0.125% = 3.25, 0.15% = 3.90; brokerage 20 and its GST 3.60
    assert held("long", "2026-03-30", "40") == Charges(brokerage=2000, stt=325, gst=360)
    assert held("long", "2026-04-07", "40") == Charges(brokerage=2000, stt=390, gst=360)
    assert held("short", "2026-04-07", "40") == Charges(brokerage=2000, gst=360)
    assert held("long", "2026-04-07", "0") == Charges(brokerage=2000, gst=360)


@tc("TC-F-05-5")
def test_no_rates_no_answer(make):
    for on, segment in (("2022-12-30", "NFO"), ("2026-12-24", "BFO"), ("2026-12-24", "NSE")):
        with pytest.raises(RuleMissing):
            order_charges(order("buy", on, segment=segment))
        with pytest.raises(RuleMissing):
            expiry_charges(segment, "short", D(on), intrinsic=Decimal(0), quantity=65)
    for name in RATES:
        side = "sell" if name.startswith("stt") else "buy"
        with pytest.raises(RuleMissing):
            order_charges(order(side, "2025-06-02", segment="TX"), make(**{name: ""}))
            expiry_charges("TX", "long", D("2025-06-02"), intrinsic=Decimal(1), quantity=1, table=make(**{name: ""}))


def test_part_fills_are_one_order():
    parts = order_charges(order("sell", "2026-12-24", ("100", 65), ("101", 65)))
    assert parts == order_charges(order("sell", "2026-12-24", ("100.5", 130)))
    assert parts.brokerage == 2000


def test_each_part_rounds_half_up_once(make):
    table = make(stt_sell_pct="0.5", exchange_pct="0", sebi_pct="0")
    # 0.5% of 1.00 is exactly half a paisa; of 0.99 just less
    assert order_charges(order("sell", "2025-06-02", ("1", 1), segment="TX"), table).stt == 1
    assert order_charges(order("sell", "2025-06-02", ("0.99", 1), segment="TX"), table).stt == 0


def test_what_is_not_a_trade_is_refused(make):
    day = D("2026-12-24")
    for trades, error in (((), ValueError), (((100.5, 65),), TypeError), (((Decimal("NaN"), 65),), TypeError),
                          (((Decimal(100), 65.0),), TypeError), (((Decimal(100), True),), TypeError),
                          (((Decimal(0), 65),), ValueError), (((Decimal(-5), 65),), ValueError),
                          (((Decimal(100), 0),), ValueError), (((Decimal(100), -65),), ValueError)):
        with pytest.raises(error):
            order_charges(Order("NFO", "sell", day, trades))
    with pytest.raises(ValueError):
        order_charges(order("SELL", "2026-12-24"))
    with pytest.raises(ValueError):
        expiry_charges("NFO", "sell", day, intrinsic=Decimal(1), quantity=65)
    with pytest.raises(ValueError):
        expiry_charges("NFO", "long", day, intrinsic=Decimal(-1), quantity=65)
    with pytest.raises(TableError, match="0 or more"):
        order_charges(order("sell", "2025-06-02", segment="TX"), make(stt_sell_pct="-0.1"))


def test_the_total_rate_matches_what_nse_says():
    rows = load_table(DATA / "rules/charges.csv", ["valid_from"])
    now = {r["name"]: Decimal(r["value"]) for r in rows if not r["valid_to"]}
    assert now["exchange_pct"] + now["ipft_pct"] == Decimal("0.03553")  # 3,553 a crore, NSE/FA/73061
    assert all("zerodha.com" not in r["source"] for r in rows)
