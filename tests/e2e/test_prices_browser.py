"""F-11 (#12) in a real Chrome: the price history page on a phone and a Mac, with or without prices behind it."""
import os
from pathlib import Path

import pytest

from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("DATA-09")


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 390, 1440])
def test_from_the_start_page_to_the_prices(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    shots = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))
    shots.mkdir(exist_ok=True)
    add(page)
    page.click("text=Price history")
    page.wait_for_url("**/data")
    assert page.inner_text("h1") == "Price history" and page.locator("[data-env-bar]").inner_text() == BAR
    assert "No prices here yet" in page.inner_text("main") or page.locator("table.month a.d").count()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    for box in page.locator("main a").all():
        assert box.bounding_box()["height"] >= 44, box.inner_text()
    page.screenshot(path=str(shots / f"prices-{width}-{scheme}.png"), full_page=True)
    page.click("text=‹ More")
    page.wait_for_selector("[data-page=more]")
    assert page.inner_text("h1") == "More"
