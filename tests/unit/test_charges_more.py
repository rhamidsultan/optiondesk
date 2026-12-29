"""F-05 (#5), independent checks: an integer oracle with its own copy of the rates, not read from the tables."""
import random
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal, localcontext
from itertools import pairwise

import pytest

from optiondesk.charges import Charges, Order, expiry_charges, order_charges
from optiondesk.rules import RuleMissing

pytestmark = pytest.mark.req("MKT-05")
tc = pytest.mark.tc
D = date.fromisoformat

# Percent x 10**7, from the test brief: (last day, rate). None is open ended.
E7 = 10**7
STT_SELL = (("2023-03-31", 500_000), ("2024-09-30", 625_000), ("2026-03-31", 1_000_000), (None, 1_500_000))
STT_EXERCISE = (("2026-03-31", 1_250_000), (None, 1_500_000))
EXCHANGE = (("2023-03-31", 530_000), ("2024-03-31", 500_000), ("2024-09-30", 495_000), ("2026-02-28", 350_300),
            (None, 355_299))
IPFT = (("2023-03-31", 1), ("2026-02-28", 5_000), (None, 1))
SEBI, STAMP, BROKERAGE = 1_000, 30_000, 2_000
FIRST, LAST = D("2023-01-01"), D("2026-12-27")
STARTS = [D(d) for d in ("2023-01-01", "2023-04-01", "2024-04-01", "2024-10-01", "2026-03-01", "2026-04-01")]


def rate(table, on):
    return next(r for last, r in table if last is None or on <= D(last))


def half_up(top, bottom):
    return (2 * top + bottom) // (2 * bottom)


def oracle(side, on, trades):
    """trades: (price in paise, units). Rates are percent x 10**7, so a part is premium x rate / 10**9 paise."""
    unit = 100 * E7
    premium = sum(p * q for p, q in trades)
    exchange, ipft, sebi = premium * rate(EXCHANGE, on), premium * rate(IPFT, on), premium * SEBI
    parts = {"brokerage": BROKERAGE, "exchange": half_up(exchange, unit), "ipft": half_up(ipft, unit),
             "sebi": half_up(sebi, unit), "stt": 0, "stamp": 0,
             "gst": half_up((BROKERAGE * unit + exchange + ipft + sebi) * 18, unit * 100)}
    if side == "sell":
        parts["stt"] = half_up(premium * rate(STT_SELL, on), unit)
    else:
        parts["stamp"] = half_up(premium * STAMP, unit)
    return parts


def rupees(paise):
    return Decimal(paise).scaleb(-2)


def charged(side, on, trades):
    return order_charges(Order("NFO", side, on, tuple((rupees(p), q) for p, q in trades)))


def check(side, on, trades):
    got, want = charged(side, on, trades), oracle(side, on, trades)
    assert got == Charges(**want), (side, on, trades)
    assert got.total == sum(want.values())
    assert all(type(getattr(got, name)) is int for name in want)


@tc("TC-F-05-1")
def test_random_orders_match_the_oracle():
    rng = random.Random(5)
    for _ in range(6_000):
        start = rng.randrange(len(STARTS))
        end = [*STARTS[1:], LAST][start]
        on = STARTS[start] + timedelta(rng.randrange((end - STARTS[start]).days))
        count = rng.choice((1, 1, 2, 3, 40))
        trades = [(5 * rng.randint(1, 10 ** rng.randint(1, 5)), rng.choice((1, 25, 50, 65, 75)) * rng.randint(1, 30))
                  for _ in range(count)]
        check(rng.choice(("buy", "sell")), on, trades)


@tc("TC-F-05-1")
def test_every_day_uses_that_days_rates():
    for n in range((LAST - FIRST).days + 1):
        for side in ("buy", "sell"):
            check(side, FIRST + timedelta(n), [(1_234_565, 1_950)])


@tc("TC-F-05-1")
@pytest.mark.parametrize("side, on, premium, part, paise", [
    # half a paisa exactly, worked by hand: premium in paise x rate
    ("sell", "2023-03-31", 1_000, "stt", 1),       # 1,000 x 0.05% = 0.5
    ("sell", "2023-04-03", 800, "stt", 1),         # 800 x 0.0625% = 0.5
    ("sell", "2024-10-01", 1_500, "stt", 2),       # 1,500 x 0.1% = 1.5
    ("sell", "2026-04-01", 1_000, "stt", 2),       # 1,000 x 0.15% = 1.5
    ("buy", "2026-04-01", 50_000, "stamp", 2),     # 50,000 x 0.003% = 1.5
    ("buy", "2023-04-03", 1_000, "exchange", 1),   # 1,000 x 0.05% = 0.5
    ("buy", "2023-04-03", 100_000, "ipft", 1),     # 1,00,000 x 0.0005% = 0.5
    ("buy", "2026-04-01", 2_500_000, "sebi", 3),   # 25,00,000 x 0.0001% = 2.5
])
def test_exactly_half_a_paisa_rounds_up_and_just_under_does_not(side, on, premium, part, paise):
    assert getattr(charged(side, D(on), [(premium, 1)]), part) == paise
    assert getattr(charged(side, D(on), [(premium - 5, 1)]), part) == paise - 1
    check(side, D(on), [(premium, 1)])


@tc("TC-F-05-1")
def test_gst_is_taken_on_the_exact_parts_not_the_rounded_ones():
    rng, differs = random.Random(6), 0
    for _ in range(3_000):
        on, trades = D("2024-01-10"), [(5 * rng.randint(1, 40_000), 50)]
        want = oracle("buy", on, trades)
        rounded = half_up(18 * sum(want[n] for n in ("brokerage", "exchange", "ipft", "sebi")), 100)
        differs += rounded != want["gst"]
        assert charged("buy", on, trades).gst == want["gst"]
    assert differs > 20  # the two ways differ often enough for this test to tell them apart


@tc("TC-F-05-1")
def test_thousands_of_part_fills_cost_one_order():
    # 5 paise x 1 unit, 1,800 times: each fill's own charges would round to nothing
    for side in ("buy", "sell"):
        check(side, D("2026-04-01"), [(5, 1)] * 1_800)
        assert charged(side, D("2026-04-01"), [(5, 1)] * 1_800) == charged(side, D("2026-04-01"), [(5, 1_800)])


@tc("TC-F-05-1")
def test_the_order_of_fills_threads_and_decimal_settings_change_nothing():
    trades = [(5 * n, 65 * n) for n in range(1, 200)]
    want = Charges(**oracle("sell", D("2026-04-01"), trades))
    assert charged("sell", D("2026-04-01"), trades[::-1]) == want
    with ThreadPoolExecutor(8) as pool:
        assert set(pool.map(lambda _: charged("sell", D("2026-04-01"), trades), range(64))) == {want}
    exact = tuple((rupees(p), q) for p, q in trades)
    with localcontext() as context:
        context.prec = 3
        assert order_charges(Order("NFO", "sell", D("2026-04-01"), exact)) == want


@tc("TC-F-05-2")
def test_the_same_sell_before_and_after_april_2026():
    # 100 x 65 = 6,500 rupees: 0.1% = 6.50, 0.15% = 9.75
    assert charged("sell", D("2026-03-30"), [(10_000, 65)]).stt == 650
    assert charged("sell", D("2026-03-31"), [(10_000, 65)]).stt == 650
    assert charged("sell", D("2026-04-01"), [(10_000, 65)]).stt == 975


@tc("TC-F-05-3")
def test_random_expiries_match_the_oracle():
    rng = random.Random(7)
    for _ in range(3_000):
        on = FIRST + timedelta(rng.randrange((LAST - FIRST).days))
        value, units = rng.choice((0, 5 * rng.randint(1, 200_000))), 65 * rng.randint(1, 60)
        for position in ("long", "short"):
            got = expiry_charges("NFO", position, on, intrinsic=rupees(value), quantity=units)
            stt = half_up(value * units * rate(STT_EXERCISE, on), 100 * E7) if position == "long" else 0
            assert got == Charges(brokerage=2_000, stt=stt, gst=360), (position, on, value, units)
            assert got.total == 2_360 + stt


@tc("TC-F-05-3")
def test_exercise_changes_rate_on_the_first_of_april_2026_and_rounds_half_up():
    def stt(on, paise, units=1):
        return expiry_charges("NFO", "long", D(on), intrinsic=rupees(paise), quantity=units).stt

    assert (stt("2026-03-31", 4_000, 65), stt("2026-04-01", 4_000, 65)) == (325, 390)
    assert (stt("2026-03-31", 400), stt("2026-03-31", 395)) == (1, 0)      # 400 x 0.125% = 0.5
    assert (stt("2026-04-01", 1_000), stt("2026-04-01", 995)) == (2, 1)    # 1,000 x 0.15% = 1.5


@tc("TC-F-05-5")
@pytest.mark.parametrize("segment", ["BFO", "nfo", "NSE", ""])
def test_a_segment_without_rates_raises_on_every_period(segment):
    for on in [*STARTS, LAST]:
        for side in ("buy", "sell"):
            with pytest.raises(RuleMissing):
                order_charges(Order(segment, side, on, ((Decimal(100), 65),)))
        for position in ("long", "short"):
            with pytest.raises(RuleMissing):
                expiry_charges(segment, position, on, intrinsic=Decimal(1), quantity=65)


@tc("TC-F-05-5")
def test_the_day_before_the_first_rate_raises_and_the_first_day_does_not():
    before = FIRST - timedelta(1)
    for side in ("buy", "sell"):
        with pytest.raises(RuleMissing):
            charged(side, before, [(10_000, 65)])
        check(side, FIRST, [(10_000, 65)])
    for position in ("long", "short"):
        with pytest.raises(RuleMissing):
            expiry_charges("NFO", position, before, intrinsic=Decimal(1), quantity=65)


def test_a_bad_fill_among_good_ones_is_refused():
    good = (Decimal(100), 65)
    for bad in ((Decimal("Infinity"), 65), (Decimal("sNaN"), 65), (100, 65), ("100", 65), (Decimal(100), "65")):
        with pytest.raises(TypeError):
            order_charges(Order("NFO", "buy", LAST, (good, bad, good)))
    for bad in ((Decimal("-0.05"), 65), (Decimal(0), 65), (Decimal(100), -65)):
        with pytest.raises(ValueError):
            order_charges(Order("NFO", "buy", LAST, (good, bad, good)))


def test_more_premium_never_costs_less():
    for start in STARTS:
        for side in ("buy", "sell"):
            totals = [charged(side, start, [(price, 65)]).total for price in range(5, 30_000, 145)]
            assert all(low <= high for low, high in pairwise(totals))
