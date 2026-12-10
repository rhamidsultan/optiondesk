"""S0-03 (#17) AC1, AC3: the PR's test environment answers /health and reports what it runs."""
import json
import re
import urllib.request

import pytest


def get(url: str) -> tuple[int, dict]:
    with urllib.request.urlopen(url, timeout=5) as r:
        return r.status, json.loads(r.read())


@pytest.mark.tc("TC-S0-03-1")
def test_health_answers_200(base_url):
    status, body = get(f"{base_url}/health")
    assert status == 200 and body == {"ok": True}


@pytest.mark.tc("TC-S0-03-1")
def test_version_reports_test_env_full_commit_and_version(base_url, expected_commit, expected_version):
    _, body = get(f"{base_url}/version")
    assert body["env"] == "test"
    assert re.fullmatch(r"[0-9a-f]{40}", body["commit"])
    assert body["commit"] == expected_commit
    assert body["version"] == expected_version


@pytest.mark.tc("TC-S0-03-1")
def test_page_carries_the_not_live_bar(base_url):
    with urllib.request.urlopen(f"{base_url}/", timeout=5) as r:
        assert 'data-env-bar="not-live"' in r.read().decode()
