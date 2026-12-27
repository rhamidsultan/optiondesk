"""End-to-end tests run against a running test environment (PBI S0-03). CI sets OD_E2E_URL and OD_E2E_COMMIT."""
import os

import pytest


@pytest.fixture(scope="session")
def base_url() -> str:
    url = os.environ.get("OD_E2E_URL")
    if not url:
        pytest.fail("OD_E2E_URL is not set: run e2e tests against a test environment (see .github/workflows/ci.yml)")
    return url.rstrip("/")


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.fail(f"{name} is not set: run e2e tests against a test environment (see .github/workflows/ci.yml)")
    return value


@pytest.fixture(scope="session")
def expected_commit() -> str:
    return _required("OD_E2E_COMMIT")


@pytest.fixture(scope="session")
def expected_version() -> str:
    return _required("OD_E2E_VERSION")
