"""S0-01 (#15): the repo states its rules and the delivery process in one place.

AC4 (main is protected) is checked by hand: TC-S0-01-2 and TC-S0-01-5 in docs/DELIVERY.md.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def read(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


@pytest.mark.tc("TC-S0-01-1")
def test_claude_md_states_branch_pr_and_no_push_rules():
    text = read("CLAUDE.md")
    assert "pbi/<issue>-<slug>" in text
    assert re.search(r"one pull request", text, re.I)
    assert re.search(r"never push to `?main`?", text, re.I)


@pytest.mark.tc("TC-S0-01-3")
@pytest.mark.parametrize("heading", [
    "Life of a PBI", "Definition of Ready", "Definition of Done", "Risk classes", "Environments and gates",
])
def test_delivery_md_has_heading(heading):
    headings = {m.group(1).strip() for m in re.finditer(r"^#{2,3}\s+(.+)$", read("docs/DELIVERY.md"), re.M)}
    assert heading in headings


DECISIONS_30_NOV = {
    "issues + project": r"GitHub Issues \+ a GitHub Project",
    "repo optiondesk, public": r"`optiondesk`, public",
    "one-week sprints sun-sat": r"one week, Sunday to Saturday",
    "seed must/nn first": r"Seed PBIs for MUST and NN",
    "only the owner moves to ready": r"Only the owner moves a PBI to Ready",
    "algo lab fixes only": r"Algo Lab keeps trading, fixes only",
}


@pytest.mark.tc("TC-S0-01-4")
@pytest.mark.parametrize("decision", sorted(DECISIONS_30_NOV))
def test_decisions_md_has_the_six_decisions_dated_30_nov(decision):
    lines = [ln for ln in read("docs/DECISIONS.md").splitlines() if ln.startswith("- 2026-11-30 ")]
    assert any(re.search(DECISIONS_30_NOV[decision], ln, re.I) for ln in lines), decision
