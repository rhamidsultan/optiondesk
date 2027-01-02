"""Alerts and Health (#229) in a real Chrome. No bot is connected there."""
import os
from pathlib import Path

import pytest

from tests.e2e.test_runs_browser import fits
from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("MON-01", "MON-04")
SHOTS = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))


@pytest.mark.tc("TC-I229-01-6", "TC-I229-01-8")
@pytest.mark.parametrize("width, scheme", [(320, "dark"), (390, "light"), (1280, "light")])
def test_alerts_and_health(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    SHOTS.mkdir(exist_ok=True)
    page.locator(".tabs a", has_text="More").click()
    page.locator("main a", has_text="Alerts").click()
    page.wait_for_url("**/alerts")
    assert page.inner_text("h1") == "Alerts" and page.locator("[data-env-bar]").inner_text() == BAR
    assert page.locator(".tabs [aria-current]").inner_text().strip() == "More"
    assert "No message reaches you yet." in page.inner_text("main")
    fits(page)
    for label in page.locator(".switch").all():
        assert label.bounding_box()["height"] >= 44
    box = page.locator("[data-mute=trade]")
    assert box.is_checked()
    with page.expect_response("**/api/alerts/mute") as answer:
        box.click()
    assert answer.value.status == 200
    page.reload()
    assert not box.is_checked()
    with page.expect_response("**/api/alerts/mute"):
        box.click()
    page.reload()
    assert box.is_checked()
    page.screenshot(path=str(SHOTS / f"alerts-{width}-{scheme}.png"), full_page=True)
    page.goto(page.url.replace("/alerts", "/health-page"))
    assert page.inner_text("h1") == "Health" and page.locator(".health dt").count() == 11
    fits(page)
    page.screenshot(path=str(SHOTS / f"health-{width}-{scheme}.png"), full_page=True)
