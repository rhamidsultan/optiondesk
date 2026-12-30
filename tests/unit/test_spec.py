"""The straddle's settings as one checked spec (PBI B-01, #24)."""
import json
import re
from dataclasses import fields, replace
from datetime import UTC, time
from decimal import Decimal
from pathlib import Path

import pytest

from optiondesk import settings, spec
from optiondesk.spec import FIELDS, Spec, SpecError, load

ROOT = Path(__file__).parents[2]
pytestmark = pytest.mark.req("STR-01")


def text(**changes) -> str:
    return json.dumps({"strategy": "short_straddle", **changes})


@pytest.mark.tc("TC-B-01-1")
def test_the_spec_has_exactly_the_settings_of_the_strategy_page():
    names = set(re.findall(r"`([a-z]+(?:_[a-z]+)*)`", (ROOT / "docs" / "STRATEGY.md").read_text()))
    mentioned = {n for n in names if "_" in n or n in ("lots", "reentries", "underlying")}
    assert mentioned - {"intraday_strangle"} == set(FIELDS) == {f.name for f in fields(Spec)}
    assert all(f.label and f.unit for f in FIELDS.values())


@pytest.mark.tc("TC-B-01-2")
def test_a_full_spec_and_an_empty_one():
    s = load(text(lots=2, entry_time="09:50", leg_stop_pct=70, reentry_drop_pct=20, min_dte=1, stop_from_low=True))
    assert (s.lots, s.entry_time, s.leg_stop_pct, s.reentry_drop_pct, s.min_dte) == (2, time(9, 50), 70.0, 20.0, 1)
    assert s.exit_time == time(15, 15)  # not given, so the default
    assert load(text()) == Spec()


@pytest.mark.tc("TC-B-01-3")
def test_equal_specs_are_equal_text_and_nothing_is_lost():
    s = Spec(entry_time=time(10, 15), day_stop=3000.0)
    assert load(s.text()) == s and load(s.text()).text() == s.text()
    assert load(text(day_stop=3000, entry_time="10:15")).text() == s.text()  # 3000 and 3000.0 are one number
    assert set(json.loads(s.text())) == {"strategy", *FIELDS}


@pytest.mark.tc("TC-B-01-4")
def test_a_stop_or_target_says_who_watches_it_and_on_what():
    owned = {n: (f.owner, f.measured_in) for n, f in FIELDS.items() if f.owner}
    assert owned == {"leg_stop_pct": ("broker", "option premium"), "day_stop": ("app", "net rupees"),
                     "day_target": ("app", "net rupees")}


@pytest.mark.tc("TC-B-01-5")
@pytest.mark.parametrize("change, says", [
    ({"leg_stop": 30}, "leg_stop: there is no such setting"),
    ({"b": 1, "a": 2}, "a, b: there is no such setting"),
    ({"lots": 0}, "lots must be from 1 to 100"), ({"lots": 1.5}, "lots must be a whole number"),
    ({"lots": True}, "lots must be a whole number"), ({"lots": "1"}, "lots must be a whole number"),
    ({"leg_stop_pct": 0}, "leg_stop_pct must be from 1"), ({"leg_stop_pct": None}, "leg_stop_pct must be a number"),
    ({"leg_stop_pct": float("nan")}, "leg_stop_pct must be from 1"), ({"day_stop": -1}, "day_stop must be from 0"),
    ({"day_stop": float("inf")}, "day_stop must be from 0"), ({"trail_to_cost": 1}, "trail_to_cost must be true or"),
    ({"entry_time": "9:20"}, "entry_time must be a time like 09:20"),
    ({"entry_time": 920}, "entry_time must be a time"),
    ({"entry_time": "24:00"}, "entry_time must be a time"), ({"underlying": "nifty"}, "underlying must be the name"),
    ({"entry_time": "14:00"}, "entry_time (14:00) must be before last_entry_time (14:00)"),
    ({"last_entry_time": "15:16"}, "last_entry_time (15:16) must not be after exit_time (15:15)"),
    ({"vix_min": 25}, "vix_min must be below vix_max"),
    ({"reentry_drop_pct": 96}, "reentry_drop_pct must be from 0 to 95"),
])
def test_what_is_wrong_is_refused_by_name(change, says):
    with pytest.raises(SpecError, match=re.escape(says)):
        load(text(**change))


@pytest.mark.parametrize("content, says", [
    ("", "not a spec"), ("[]", '"strategy"'), ("{}", '"strategy"'), ('{"strategy": "iron_fly"}', '"strategy"'),
    ('{"strategy": "short_straddle", "lots": 1, "lots": 2}', "lots is there twice"), ("[" * 100_000, "not a spec")])
def test_what_is_no_spec_is_refused(content, says):
    with pytest.raises(SpecError, match=re.escape(says)):
        load(content)


@pytest.mark.parametrize("wrong", [
    {"entry_time": time(9, 20, 30)}, {"entry_time": time(9, 20, tzinfo=UTC)}, {"lots": 0}])
def test_a_spec_made_in_code_is_checked_too(wrong):
    with pytest.raises(SpecError):
        replace(Spec(), **wrong)


@pytest.mark.tc("TC-B-01-6")
@pytest.mark.req("STR-12")
def test_only_one_module_reads_spec_files():
    others = [p for p in (ROOT / "src").rglob("*.py") if p != Path(spec.__file__)]
    assert others and not [str(p) for p in others if ".spec.json" in p.read_text() or spec.STRATEGY in p.read_text()]


@pytest.mark.req("STR-03")
@pytest.mark.tc("TC-B-03-1", "TC-B-03-3")
@pytest.mark.parametrize("change, says", [
    ({}, "A leg stop and a day loss limit are required for paper and live"),
    ({"day_stop": 4000, "lots": 6}, r"lots \(6\) must not be more than 5 on paper and live")])
def test_what_may_not_run_on_paper_or_live(change, says):
    chosen = load(text(**change))  # for research it is allowed
    with pytest.raises(SpecError, match=says):
        spec.check_for_trading(chosen, 5)


@pytest.mark.req("STR-03")
@pytest.mark.tc("TC-B-03-1")
def test_what_may_run_on_paper():
    spec.check_for_trading(load(text(day_stop=4000)), settings.trading().most_lots)
    with pytest.raises(settings.SettingsError):
        settings.Trading(0, 1, Decimal(1))
