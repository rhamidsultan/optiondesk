"""The figures of a run (PBI B-14, #37), on days written by hand."""
import math
from datetime import date, datetime
from decimal import Decimal as D

import pytest

from optiondesk.backtest.__main__ import summary
from optiondesk.backtest.engine import Day
from optiondesk.backtest.results import Drawdown, Group, drawdown, figures, reentered_legs
from optiondesk.backtest.session import Trade

pytestmark = pytest.mark.req("BT-10", "BT-11")
tc = pytest.mark.tc


def trade(right: str, side: str, price: str, reason: str, charges: int = 100) -> Trade:
    return Trade(datetime(2026, 1, 1, 10, 0), right, side, D(price), D(price), None, reason, charges)


def day(on: str, rupees: float, expiry: str = "2026-01-27", again: int = 0, **more) -> Day:
    trades = tuple(trade("CE", "sell", "10", "sold again") for _ in range(again))
    return Day(date.fromisoformat(on), "traded", expiry=date.fromisoformat(expiry), net=round(rupees * 100),
               **({"trades": trades, "charges": 5_000, "slippage": 1_000, "gross": round(rupees * 100) + 5_000,
                   "sources": {"zerodha": 750}} | more))


RUN = [
    day("2025-12-30", 100, "2025-12-30"), day("2025-12-31", 200, "2026-01-06"),  # highest: 300
    Day(date(2026, 1, 1), "left", "India VIX 9.00 is below 10", True),
    day("2026-01-02", -350, "2026-01-06", again=1), Day(date(2026, 1, 5), "left", "its prices are not here"),
    day("2026-01-06", 50, "2026-01-06", again=2, sources={"truedata": 750}),
    day("2026-01-07", -150, "2026-01-13", both_crossed=1),  # lowest: -150
    day("2026-01-08", 0, "2026-01-13", events=("Union Budget",)),
]


@tc("TC-B-14-1")
def test_the_figures_by_hand():
    f = figures(RUN)
    assert (f.first, f.last, f.listed, f.traded, f.filtered, f.unusable) == (
        date(2025, 12, 30), date(2026, 1, 8), 8, 6, 1, 1)
    assert (f.net, f.gross, f.charges, f.slippage) == (-15_000, 15_000, 30_000, 6_000)
    assert (f.won, f.win_rate, f.average_win, f.average_loss, f.average) == (3, 50, 11_667, -25_000, -2_500)
    assert f.best == (date(2025, 12, 31), 20_000) and f.worst == (date(2026, 1, 2), -35_000)
    assert f.drawdown == Drawdown(45_000, date(2025, 12, 31), date(2026, 1, 7))
    assert [total for _, total in f.running] == [10_000, 30_000, -5_000, 0, -15_000, -15_000]
    # below zero: 350 and 150 of 6 days
    assert f.sortino == pytest.approx(-25 / math.sqrt((350**2 + 150**2) / 6) * math.sqrt(252))
    assert f.calmar == pytest.approx(-25 * 252 / 450)
    assert (f.guesses, f.narrow, f.reentries) == (1, 1, 3)


@tc("TC-B-14-1", "TC-B-14-2")
def test_the_groups():
    f = figures(RUN)
    assert f.by_year == {"2025": Group(2, 30_000), "2026": Group(4, -45_000)}
    assert f.by_month == {"2025-12": Group(2, 30_000), "2026-01": Group(4, -45_000)}
    assert list(f.by_weekday) == ["Tue", "Wed", "Thu", "Fri"] and f.by_weekday["Tue"] == Group(2, 15_000)
    assert f.by_expiry == {"0": Group(2, 15_000), "4": Group(1, -35_000), "5": Group(1, 0), "6": Group(2, 5_000)}
    assert f.by_reentries == {"0": Group(4, 15_000), "1": Group(1, -35_000), "2": Group(1, 5_000)}
    assert f.by_event == {"event": Group(1, 0), "no event": Group(5, -15_000)}
    for groups in (f.by_year, f.by_month, f.by_weekday, f.by_expiry, f.by_reentries, f.by_event):
        assert (sum(g.days for g in groups.values()), sum(g.net for g in groups.values())) == (f.traded, f.net)


@tc("TC-B-14-3")
def test_what_the_legs_sold_again_made():
    trades = (trade("CE", "sell", "100", "entry"), trade("PE", "sell", "80", "entry"),
              trade("CE", "buy", "130.50", "stopped"), trade("CE", "sell", "99.75", "sold again"),
              trade("PE", "buy", "80.50", "stopped"), trade("CE", "buy", "60.25", "square-off"))
    one = day("2026-01-07", 0, trades=trades, quantity=65)
    assert reentered_legs(one) == 65 * (9_975 - 6_025) - 200  # the second call, with the charges of its two orders
    assert reentered_legs(day("2026-01-07", 0, trades=trades[:3], quantity=65)) == 0


@tc("TC-B-14-1")
@pytest.mark.parametrize("totals, fall", [
    ([], Drawdown()), ([5, 9, 12], Drawdown()), ([-5, -9, -2], Drawdown(9, None, date(2026, 1, 2))),
    ([10, 4, 12, 3, 5], Drawdown(9, date(2026, 1, 3), date(2026, 1, 4))),
    ([10, 1, 12, 3], Drawdown(9, date(2026, 1, 1), date(2026, 1, 2)))])  # equally deep: the first
def test_the_deepest_fall(totals, fall):
    assert drawdown([(date(2026, 1, n), t) for n, t in enumerate(totals, 1)]) == fall


def test_a_run_without_trades_or_without_days():
    f = figures(RUN[2:3])
    assert (f.traded, f.net, f.win_rate, f.sortino, f.calmar, f.best) == (0, 0, None, None, None, None)
    assert len(summary(f)) == 2
    with pytest.raises(ValueError, match="no trading day"):
        figures([])


def test_the_summary_never_shows_gross_alone():
    text = "\n".join(summary(figures(RUN)))
    assert "6 of 8 days traded, net -150.00 rupees after 300.00 of charges" in text
    assert "won 3 days (50.0%)" in text and "deepest fall 450.00, from 2025-12-31 to 2026-01-07" in text
    assert "gross" not in text and "by month: 2025-12 300.00 (2), 2026-01 -450.00 (4)" in text
