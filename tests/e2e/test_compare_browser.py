"""Values of one setting side by side in a real Chrome (PBI #215). Needs the made-up prices, as the other tests here."""
import os

import pytest

from tests.e2e.test_runs_browser import fits
from tests.e2e.test_sign_in_browser import add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("BT-14")
SHOTS = os.environ.get("OD_E2E_SHOTS", "")


@pytest.mark.tc("TC-I215-01-1", "TC-I215-01-2", "TC-I215-01-5", "TC-I215-01-6")
@pytest.mark.parametrize("width, scheme", [(320, "dark"), (390, "light"), (1280, "light")])
def test_compare_stops_from_asking_to_deleting(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    page.goto("/runs")
    page.click("main >> text=Compare")
    page.wait_for_url("**/compare")
    fits(page)
    page.click("text=The other settings")
    for name, value in {"vix_min": "0", "vix_max": "100", "vix_jump_pct": "0", "max_gap_pct": "0"}.items():
        page.fill(f"#{name}", value)
    page.select_option("#skip_events", "no")
    page.fill("#values", "30, 40")
    lots = page.input_value("#lots")
    page.fill("#lots", "")
    page.click("#ask [type=submit]")
    page.wait_for_selector("#message:has-text('Fill in')")
    assert page.get_attribute("#values", "aria-invalid") is None
    assert page.evaluate("document.activeElement.id") == "message"
    page.fill("#lots", lots)
    page.fill("#values", "30")
    page.click("#ask [type=submit]")
    page.wait_for_selector("#message:has-text('2 to 6 different values')")
    assert page.evaluate("document.activeElement.id") == "values"
    assert page.get_attribute("#values", "aria-invalid") == "true"
    page.select_option("#setting", "entry_time")
    assert "09:20, 09:35" in page.inner_text("#hint")
    page.select_option("#setting", "leg_stop_pct")
    page.fill("#values", "20, 30, 900")
    page.click("#ask [type=submit]")
    page.wait_for_url("**/compare?id=*")
    page.wait_for_selector("#delete", timeout=90_000)
    assert page.locator(".tried li").count() == 3 and page.locator(".tried .best").count() == 1
    fits(page)
    for cell in page.locator(".tried dd").all():  # nothing has to be swiped into view
        box = cell.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= width and box["width"] > 0
    if SHOTS:
        page.screenshot(path=f"{SHOTS}/compare-{width}-{scheme}.png", full_page=True)
    page.click("#delete")
    page.wait_for_selector("#delete:has-text('Tap again')")
    page.wait_for_timeout(700)
    page.click("#delete")
    page.wait_for_url("**/runs")
    assert "Compare several values" in page.inner_text("main") and "20%, 30%, 900%" not in page.inner_text("main")
