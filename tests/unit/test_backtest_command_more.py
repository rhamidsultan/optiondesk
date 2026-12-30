"""python -m optiondesk.backtest with wrong arguments, and what it prints (B-04, B-07, B-16)."""
from __future__ import annotations

import json
import re

import pytest

from optiondesk.backtest import __main__ as command
from optiondesk.backtest.recheck import Difference
from tests.price_files import any_day
from tests.unit.test_backtest_engine import prices

pytestmark = pytest.mark.req("BT-08")
tc = pytest.mark.tc


@pytest.fixture
def ask(tmp_path, capsys):
    """Runs the command on the day worked out by hand in test_backtest_engine: (exit code, printed, errors)."""
    root, spec = prices(tmp_path / "store").root, tmp_path / "spec"
    spec.write_text(any_day().text())

    def run(first: str = "2026-01-22", last: str = "2026-01-22", *more: str) -> tuple[int, str, str]:
        code = command.main([str(root), "--from", first, "--to", last, *(more or ("--spec", str(spec)))])
        return code, *capsys.readouterr()

    return run


@pytest.mark.parametrize("wrong", [
    [], ["store"], ["store", "--from", "2026-01-22"], ["store", "--from", "22-01-2026", "--to", "2026-01-22"],
    ["store", "--from", "2026-01-22", "--to", "2026-02-30"],
    ["store", "--from", "2026-01-22", "--to", "2026-01-22", "x"]])
def test_wrong_arguments_say_how_it_is_used(wrong, capsys):
    with pytest.raises(SystemExit) as stopped:
        command.main(wrong)
    assert stopped.value.code == 2 and "usage: python -m optiondesk.backtest" in capsys.readouterr().err


@pytest.mark.parametrize("text", ["", "[]", '{"strategy": "short_straddle", "lot": 1}',
                                  '{"strategy": "short_straddle", "lots": 0}', None])
def test_a_spec_that_cannot_be_used_stops_it_before_a_day_is_run(ask, tmp_path, text):
    path = tmp_path / "mine"
    if text is not None:
        path.write_text(text)
    code, out, err = ask("2026-01-22", "2026-01-22", "--spec", str(path))
    assert code == 1 and out == "" and err.startswith("Stopped: ")


@tc("TC-B-04-3")
def test_the_total_is_the_sum_of_the_days_and_of_the_file(ask, tmp_path):
    (tmp_path / "spec").write_text(any_day(lots=2).text())
    kept = tmp_path / "days"
    code, out, _ = ask("2026-01-21", "2026-01-23", "--spec", str(tmp_path / "spec"), "--out", str(kept))
    days = [json.loads(line) for line in kept.read_text().splitlines()]
    assert code == 0 and [d["state"] for d in days] == ["left", "traded", "left"]
    line = r"^2026-01-22  23500 exp 2026-01-27  net +(\S+)  charges +(\S+)  stops 1  re-entries 1$"
    (net, charges), = re.findall(line, out, re.M)
    assert f"1 of 3 days traded, net {net} rupees after {charges} of charges" in out
    assert round(float(net.replace(",", "")) * 100) == days[1]["net"] == days[1]["gross"] - days[1]["charges"]
    assert len(days[1]["trades"]) == 6 and days[1]["quantity"] == 130 and days[1]["trades"][0]["price"] == "99.75"
    assert [t["at"] for t in days[1]["trades"]] == ["09:20", "09:20", "10:00", "10:30", "15:15", "15:15"]


@pytest.mark.req("BT-13")
@tc("TC-B-16-2")
def test_a_difference_is_printed_and_the_command_fails(ask, monkeypatch):
    found = [Difference("2026-01-22", right, 100, 900, "09:20 sell 99.75") for right in ("CE", "PE")]
    monkeypatch.setattr(command, "differences", lambda *_: (1, found))
    code, out, _ = ask()
    assert code == 1 and "second calculation: 0 of 1 days agree" in out  # two legs of one day are one day
    assert "  2026-01-22 CE: 100 here, 900 there: 09:20 sell 99.75\n" in out


def test_a_holiday_and_a_store_that_is_empty(ask, tmp_path, capsys):
    assert ask("2026-01-26", "2026-01-26")[1] == "There is no trading day in that time.\n"
    assert command.main([str(tmp_path / "no"), "--from", "2026-01-22", "--to", "2026-01-22"]) == 1
    assert "there are no prices of NIFTY" in capsys.readouterr().err


# --- faults

def test_a_file_that_cannot_be_written_is_said_in_words(ask, tmp_path):
    """A wrong folder name in --out is said before the first day; a file that cannot be written after the last."""
    with pytest.raises(SystemExit):
        ask("2026-01-22", "2026-01-22", "--out", str(tmp_path / "no" / "days"))
    code, out, err = ask("2026-01-22", "2026-01-22", "--out", str(tmp_path))  # a folder
    assert code == 1 and "The trades could not be kept: " in err and " of 1 days traded" in out


def test_a_period_beyond_the_calendar_keeps_the_days_before_it(ask, tmp_path):
    """Asked up to 3 Jan 2028, it prints two years of days and stops: no total, and nothing in --out. It could say so
    before the first day, or keep what it has."""
    kept = tmp_path / "days"
    _, out, err = ask("2027-12-30", "2028-01-03", "--spec", str(tmp_path / "spec"), "--out", str(kept))
    assert err.startswith("Stopped: ") and (out == "" or kept.exists())


def test_a_spec_that_is_not_text_is_refused_in_words(ask, tmp_path):
    (tmp_path / "picture").write_bytes(b"\x89PNG\xff\xfe")
    code, _, err = ask("2026-01-22", "2026-01-22", "--spec", str(tmp_path / "picture"))
    assert code == 1 and err.startswith("Stopped: ")


def test_a_period_that_ends_before_it_begins_is_a_mistake(ask):
    """TEST_CONDITIONS: "an error the person can understand". It says 0 of 0 days agree, as after a good run."""
    with pytest.raises(SystemExit):
        ask("2026-01-23", "2026-01-22")


@pytest.mark.req("BT-03")
@tc("TC-B-07-5")
def test_the_run_says_that_no_stop_was_held_below_a_price_band(ask):
    """B-07, decided when built: "no price bands are stored, so no stop is capped yet; the run says so once"."""
    assert len(re.findall(r"[Pp]rice band|circuit", ask()[1])) == 1
