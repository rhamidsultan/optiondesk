"""S0-07 (#21): the backlog agents and /refine say what the PBI asks.

The behaviour itself (TC-S0-07-1 to -4) is checked by hand: running the agents and /refine. These tests stop the
written instructions from drifting away from the acceptance criteria.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def front_matter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    head = text.split("---", 2)[1]
    return dict(line.split(":", 1) for line in head.strip().splitlines())


@pytest.mark.parametrize("agent", ["backlog-reviewer", "test-designer"])
def test_agents_cannot_edit_files(agent):
    tools = {t.strip() for t in front_matter(ROOT / ".claude/agents" / f"{agent}.md")["tools"].split(",")}
    assert not tools & {"Edit", "Write", "NotebookEdit"}


def test_reviewer_has_three_verdicts_and_one_line_per_failure():
    text = (ROOT / ".claude/agents/backlog-reviewer.md").read_text(encoding="utf-8")
    for verdict in ("READY", "NEEDS CHANGES", "SPLIT"):
        assert f"**{verdict}**" in text
    assert "`<check>: <what> → <fix>`" in text
    assert re.search(r"never mark a PBI Ready", text, re.I)


def test_test_designer_table_has_the_five_fields():
    header = next(ln for ln in (ROOT / ".claude/agents/test-designer.md").read_text().splitlines()
                  if ln.startswith("| ID"))
    cols = [c.strip() for c in header.strip("|").split("|")]
    for field in ("ID", "Proves", "Level", "Setup", "Expected"):
        assert field in cols


def test_refine_uses_rest_and_one_comment_per_issue():
    text = (ROOT / ".claude/commands/refine.md").read_text(encoding="utf-8")
    assert "gh api" in text
    assert not re.search(r"`gh (issue|project) ", text)
    assert "status:new" in text and "status:refining" in text
    assert "exactly **one** comment per issue" in text


def test_refine_never_moves_a_pbi_to_ready():
    text = (ROOT / ".claude/commands/refine.md").read_text(encoding="utf-8")
    assert "Never add or remove `status:ready`" in text
    adds = re.findall(r"`status:[a-z-]+`", text.split("Never add or remove")[0])
    assert "`status:ready`" not in adds


def test_only_the_tester_may_write_and_only_in_tests():
    agents = {p.stem: p for p in (ROOT / ".claude/agents").glob("*.md")}
    writers = {n for n, p in agents.items() if re.search(r"\b(Write|Edit)\b", front_matter(p)["tools"])}
    assert writers == {"tester"}
    assert "Write only under `tests/`" in agents["tester"].read_text(encoding="utf-8")


def test_check_pr_uses_agents_and_conditions_that_exist():
    text = (ROOT / ".claude/commands/check-pr.md").read_text(encoding="utf-8")
    for name in ("test-designer", "functional-reviewer", "tester"):
        agent = ROOT / ".claude/agents" / f"{name}.md"
        assert f"`{name}`" in text and "docs/TEST_CONDITIONS.md" in agent.read_text(encoding="utf-8")
    assert (ROOT / "docs/TEST_CONDITIONS.md").exists()


def test_the_ui_reviewer_is_part_of_every_update_with_a_screen():
    text = (ROOT / ".claude/agents/ui-reviewer.md").read_text(encoding="utf-8")
    assert "**PASS**" in text and "**BLOCK**" in text and "390×844" in text
    for f in (".claude/commands/check-pr.md", ".claude/commands/release-candidate.md", "docs/DELIVERY.md"):
        assert "ui-reviewer" in (ROOT / f).read_text(encoding="utf-8"), f
