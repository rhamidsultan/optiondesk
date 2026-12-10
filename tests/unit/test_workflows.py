"""No workflow may hand broker credentials to a job (S0-03 AC5): no KITE_* key and no KITE secret or variable."""
import re
from pathlib import Path

import pytest
import yaml

WORKFLOWS = sorted((Path(__file__).resolve().parents[2] / ".github" / "workflows").glob("*.yml"))


def env_keys(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "env" and isinstance(v, dict):
                yield from v
            yield from env_keys(v)
    elif isinstance(node, list):
        for v in node:
            yield from env_keys(v)


@pytest.mark.tc("TC-S0-03-4")
@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_workflow_sets_or_reads_broker_credentials(path):
    text = path.read_text(encoding="utf-8")
    assert not [k for k in env_keys(yaml.safe_load(text)) if str(k).upper().startswith("KITE")]
    assert not re.search(r"\b(secrets|vars)\.KITE", text, re.I)


def test_there_are_workflows():
    assert {p.name for p in WORKFLOWS} >= {"ci.yml", "release.yml"}
