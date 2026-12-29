"""B-15 (#38) in a real Chrome, on the made-up prices of tests/raw_prices.py (or any others that are there)."""
import os
from pathlib import Path

import pytest

from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("BT-12")


@pytest.mark.tc("TC-B-15-4")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 390, 1440])
def test_the_page_of_the_last_day(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    page.click("text=Backtest of a day")
    page.wait_for_url("**/backtest")
    assert page.inner_text("h1") == "Backtest of a day" and page.locator("[data-env-bar]").inner_text() == BAR
    assert page.locator("h2.day").count() == 1
    page.click("nav[aria-label=Days] a")
    page.wait_for_url("**/backtest?date=**#result")
    top = page.locator("h2.day").bounding_box()["y"]
    assert 40 <= top <= 120 or page.evaluate("scrollY + innerHeight >= document.body.scrollHeight - 1")
    page.locator("summary").last.click()
    assert "Times a stopped leg is sold again" in page.inner_text("main")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    for box in page.locator("main nav a, main button, main input, main summary").all():
        assert box.bounding_box()["height"] >= 44, box.inner_text()
    page.click("#pick button")  # the same day again
    page.wait_for_load_state()
    page.wait_for_function("document.getElementById('message').textContent === ''")
    shots = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))
    shots.mkdir(exist_ok=True)
    page.screenshot(path=str(shots / f"backtest-{width}-{scheme}.png"), full_page=True)
