"""Where a paper day and its backtest part (PBI #220), on the day worked out by hand in test_backtest_engine."""
import json
import re
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D

import pytest

from optiondesk.backtest.engine import LEFT
from optiondesk.backtest.session import LAST_PRICE
from optiondesk.paper import runner
from optiondesk.web import parted
from tests.price_files import report
from tests.unit.test_backtest_engine import DAY, EXPIRY
from tests.unit.test_paper import Hand, at, new_prices, sessions, start, store  # noqa: F401  (fixtures)
from tests.unit.test_paper_page import Here, here  # noqa: F401  (fixture)
from tests.unit.test_sign_in import url  # noqa: F401  (fixture)

pytestmark = pytest.mark.req("BT-23")
tc = pytest.mark.tc


def finished(here: Here):  # noqa: F811
    number = start(here.sessions, at("09:05"))
    here.go(at("15:30"))
    return number, here.sessions.get(number), here.sessions.day(number, DAY)


def other(here: Here, session, kept, trades=None, **day) -> str:  # noqa: F811
    """The card for a paper day that went differently from its backtest."""
    changed = replace(kept, compared=f"{runner.OTHER} 1", day=replace(kept.day, **day | (
        {"trades": tuple(trades)} if trades is not None else {})))
    return parted.body(here.store, session, changed)


def text(body: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", body).replace("\u2060", "").split())


@tc("TC-I220-01-1", "TC-I220-01-2")
def test_a_stop_that_only_the_backtest_saw(here):  # noqa: F811
    _, session, kept = finished(here)
    sold, put, _, _, _, put_back = kept.day.trades
    body = other(here, session, kept, [sold, put, replace(put_back, right="CE", price=D("90.25")), put_back])
    told = text(body)
    assert "Where they part They part at 10:00: paper bought back the call at 15:15 at ₹90.25, the backtest at " \
           "10:00 at ₹135.50." in told
    assert body.count("<li") == 6 and body.count(">differs<") == 1 and told.count("only the backtest") == 2
    assert "Bought back the call differs Paper 15:15 at ₹90.25 Backtest 10:00 at ₹135.50 Paper: exit time. " \
           "Backtest: stop at ₹129.70; the minute began at ₹135.00." in told
    assert "Sold the call again only the backtest Paper – Backtest 10:30 at ₹89.75" in told
    heads = re.findall(r"<li.*?<p>(.*?)</p>", body)
    assert [h.split("<")[0].strip() for h in heads] == [
        "Sold the call", "Sold the put", "Bought back the call", "Sold the call again", "Bought back the call",
        "Bought back the put"]


@tc("TC-I220-01-2")
def test_the_first_difference_in_words(here):  # noqa: F811
    _, session, kept = finished(here)
    day = list(kept.day.trades)
    assert "They part at 15:15: only paper sold the put again, at ₹70.00." in text(other(here, session, kept, [
        *day, replace(day[3], right="PE", at=at("15:15"), price=D("70.00"))]))
    late = replace(day[2], at=day[2].at + timedelta(minutes=2))
    assert "They part at 10:00: paper bought back the call at 10:02 at ₹135.50, the backtest at 10:00" in text(
        other(here, session, kept, [*day[:2], late, *day[3:]]))
    assert "They part at 15:15: both bought back the call at the same price, for other reasons." in text(
        other(here, session, kept, [*day[:4], replace(day[4], reason=LAST_PRICE), day[5]]))
    said = text(other(here, session, kept, strike=23_450, index=D("23470.00")))
    assert "They part at the entry: paper sold the 23,450 that expires Tue 27 Jan, the backtest the 23,500 that " \
           "expires Tue 27 Jan. The index stood at 23470.00 for paper and at 23499.00 for the backtest." in said
    assert "Paper sold nothing: no &lt;price&gt;. The other one traded." in other(
        here, session, kept, [], state=LEFT, reason="no <price>")


@tc("TC-I220-01-3")
def test_nothing_of_it_on_other_days(here):  # noqa: F811
    number, session, kept = finished(here)
    for said in ("", runner.SAME, f"{runner.NEAR} 5", runner.BY_HAND, runner.STARTED_LATE, "left a reason"):
        assert parted.body(here.store, session, replace(kept, compared=said)) == ""
        here.sessions.compare(number, DAY, said, "p")
        assert "Where they part" not in here.page(id=number)[2]
    doubt = replace(kept, compared=f"{runner.OTHER} 1", left_out="in doubt")
    assert parted.body(here.store, session, doubt) == "" and parted.body(None, session, kept) == ""


@tc("TC-I220-01-4")
def test_when_the_prices_changed_since(here):  # noqa: F811
    number, session, kept = finished(here)
    here.sessions.compare(number, DAY, f"{runner.OTHER} 100", "p")
    assert "changed since this day was compared: the backtest now makes the same trades as paper." in (
        here.page(id=number)[2])
    report(here.store, DAY, expiry=EXPIRY, issues=[{"kind": "spike", "label": "fault", "instrument": "NIFTY",
                                                    "example": f"{DAY} 10:00", "count": 1}])
    new_prices(here.store, "2")
    assert "the backtest cannot use the day now: the index does not look right at 10:00." in here.page(id=number)[2]
    assert json.loads((here.store.root / "imports.json").read_text())
