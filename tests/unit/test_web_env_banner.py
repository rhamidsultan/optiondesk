"""S0-04 AC7 (#18): /version and every base-template page show the environment; non-live pages carry a bar.

The e2e versions (TC-S0-04-6, -9) run in the test environment once S0-03 builds it; these unit tests prove the same
behaviour through the app in-process.
"""
import pytest
from fastapi.testclient import TestClient

from optiondesk import env
from optiondesk.web.app import create_app

pytestmark = pytest.mark.req("SEC-09")


@pytest.mark.tc("TC-S0-04-6")
@pytest.mark.parametrize("name", ["dev", "test", "staging", "live"])
def test_version_shows_environment(name):
    client = TestClient(create_app(environment=env.Environment(name), commit="a" * 40, version="0.0.0"))
    body = client.get("/version").json()
    assert body == {"env": name, "commit": "a" * 40, "version": "0.0.0"}


@pytest.mark.tc("TC-S0-04-9")
@pytest.mark.parametrize("name", ["dev", "test", "staging"])
def test_non_live_pages_carry_not_live_bar(name):
    html = TestClient(create_app(environment=env.Environment(name))).get("/").text
    assert 'data-env-bar="not-live"' in html and name.upper() in html


def test_live_page_has_no_not_live_bar():
    html = TestClient(create_app(environment=env.Environment("live"))).get("/").text
    assert 'data-env-bar="not-live"' not in html and "LIVE" in html


def test_health():
    assert TestClient(create_app(environment=env.Environment("test"))).get("/health").json() == {"ok": True}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_not_served(path):
    assert TestClient(create_app(environment=env.Environment("staging"))).get(path).status_code in (404, 503)
