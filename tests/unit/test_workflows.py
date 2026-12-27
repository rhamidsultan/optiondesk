"""No workflow may hand broker credentials to a job (S0-03 AC5): no KITE_* key and no KITE secret or variable."""
import re
from pathlib import Path

import pytest
import yaml

_DIR = Path(__file__).resolve().parents[2] / ".github" / "workflows"
WORKFLOWS = sorted([*_DIR.glob("*.yml"), *_DIR.glob("*.yaml")])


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
    assert not [ln for ln in text.splitlines() if "KITE_" in ln and "GITHUB_ENV" in ln]


def secret_uses(text):
    """Every reference to the secrets context inside ${{ }}, plus any `secrets:` key (e.g. `secrets: inherit`)."""
    found = []
    for expr in re.findall(r"\$\{\{(.*?)\}\}", text, re.S):
        found += [m.group(0) for m in re.finditer(r"\bsecrets\b(\.[A-Za-z0-9_]+|\s*\[[^\]]*\])?", expr)]
    found += [f"secrets: {m.group(1)}" for m in re.finditer(r"^\s*secrets:\s*(\S.*)$", text, re.M)]
    return found


@pytest.mark.tc("TC-S0-03-4")
@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_workflows_use_no_secret_but_the_github_token(path):
    assert [u for u in secret_uses(path.read_text(encoding="utf-8")) if u != "secrets.GITHUB_TOKEN"] == []


@pytest.mark.parametrize("text", [
    "env:\n  A: ${{ secrets.KITE_API_KEY }}\n", "env:\n  A: ${{ secrets['KITE_API_KEY'] }}\n",
    "env:\n  A: ${{ toJSON(secrets) }}\n", "jobs:\n  x:\n    secrets: inherit\n",
])
def test_secret_uses_are_found(text):
    assert secret_uses(text)


def test_there_are_workflows():
    assert {p.name for p in WORKFLOWS} >= {"ci.yml", "release.yml"}
