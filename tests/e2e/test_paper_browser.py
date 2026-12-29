"""P-03 (#90) in a real Chrome. Without live prices a session waits; to see one trade, start the app with OD_REPLAY."""
import os
import re
from pathlib import Path

import pytest

from tests.e2e.test_runs_browser import fits
from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("PAP-01", "PAP-06")
SHOTS = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))
OFF = {"vix_min": "0", "vix_max": "100", "vix_jump_pct": "0", "max_gap_pct": "0"}


@pytest.mark.tc("TC-P-03-6")
@pytest.mark.parametrize("width, scheme", [(320, "light"), (390, "dark"), (1440, "light")])
def test_a_session_from_starting_to_stopping(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    page.click("text=Paper trading")
    page.wait_for_url("**/paper")
    assert page.inner_text("h1") == "Paper trading" and page.locator("[data-env-bar]").inner_text() == BAR
    assert "No order is placed." in page.inner_text("main")
    page.click("#start button")
    page.wait_for_selector("#message:not(:empty)")
    assert "Close for the day at this loss" in page.inner_text("#message")
    page.fill("#day_stop", "9000")
    page.fill("#name", f"Phone {width}")
    page.click("#start summary")
    for name, value in OFF.items():
        page.fill(f"#{name}", value)
    page.select_option("#skip_events", "no")
    fits(page)
    SHOTS.mkdir(exist_ok=True)
    page.click("#start button")
    page.wait_for_url("**/paper?id=*")
    text = page.inner_text("main")
    assert page.inner_text("h1") == f"PAPER Phone {width}" and "No order is placed." in text
    fits(page)
    page.wait_for_selector("#now .status")  # about the prices
    page.screenshot(path=str(SHOTS / f"paper-one-{width}-{scheme}.png"), full_page=True)
    page.wait_for_timeout(300)
    page.click("[data-act=stop]")
    assert page.inner_text("[data-act=stop]") == "Tap again to stop this session"
    page.wait_for_timeout(700)
    page.click("[data-act=stop]")
    page.wait_for_selector("text=You stopped it on")  # without loading the page again
    assert page.locator("[data-act]").count() == 0
    page.click("text=‹ Paper trading")
    page.wait_for_url("**/paper")
    assert re.search(r"Stopped\s+PAPER Phone", page.inner_text("#now"))
    page.screenshot(path=str(SHOTS / f"paper-list-{width}-{scheme}.png"), full_page=True)
    fits(page)
