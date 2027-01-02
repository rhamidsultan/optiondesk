"""Paper results (#217) in a real Chrome. There is no finished day on a new server; with OD_E2E_RESULTS there are."""
import os
from pathlib import Path

import pytest

from tests.e2e.test_runs_browser import fits
from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("PAP-07")
SHOTS = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))


@pytest.mark.tc("TC-I217-01-6")
@pytest.mark.parametrize("width, scheme", [(320, "dark"), (390, "light"), (1280, "light")])
def test_the_results_page(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    page.goto(page.url.rstrip("/") + "/results")
    assert page.inner_text("h1") == "Paper results" and page.locator("[data-env-bar]").inner_text() == BAR
    assert page.locator(".tabs [aria-current]").inner_text().strip() == "Paper"
    fits(page)
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / f"results-{width}-{scheme}.png"), full_page=True)
    if os.environ.get("OD_E2E_RESULTS"):
        assert page.locator(".tried li").count() == 2
        for link in page.locator(".choose a").all():
            assert link.bounding_box()["height"] >= 44
        page.locator(".choose a").first.click()
        page.wait_for_url("**/results?s=*")
        assert page.locator(".tried li").count() == 1
        fits(page)
    else:
        assert "There is no finished day yet." in page.inner_text("main")
