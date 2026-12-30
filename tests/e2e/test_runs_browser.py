"""B-18 (#41) and B-14 (#37) in a real Chrome, with the app's own worker, on the prices that are there."""
import os
from pathlib import Path

import pytest

from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("BT-09", "BT-14", "BT-10")
SHOTS = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))


def fits(page) -> None:
    wide = page.evaluate("""() => [...document.querySelectorAll('main *')].filter((e) =>
        e.getBoundingClientRect().right > innerWidth + 0.5 && !e.closest('svg, .wide'))
        .map((e) => e.outerHTML.slice(0, 80))""")
    assert wide == [] and page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    for box in page.locator("main nav a, main button, main input:visible, main select:visible, main summary").all():
        assert box.bounding_box()["height"] >= 44, box.inner_text()


@pytest.mark.tc("TC-B-18-5")
@pytest.mark.parametrize("width, scheme", [(320, "light"), (390, "dark"), (1440, "light")])
def test_a_backtest_from_asking_to_deleting(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    page.click("text=Backtests")
    page.wait_for_url("**/runs")
    assert page.inner_text("h1") == "Backtests" and page.locator("[data-env-bar]").inner_text() == BAR
    page.click("summary")
    for name in ("vix_min", "vix_jump_pct", "max_gap_pct"):
        page.fill(f"#{name}", "0")
    page.fill("#vix_max", "100")
    page.select_option("#skip_events", "no")
    page.fill("#reentries", "2.5")
    SHOTS.mkdir(exist_ok=True)
    fits(page)
    page.click("#ask [type=submit]")
    page.wait_for_selector("#message:not(:empty)")
    assert page.inner_text("#message").startswith("“Times a stopped leg is sold again” must be a whole number")
    page.screenshot(path=str(SHOTS / f"runs-form-{width}-{scheme}.png"), full_page=True)
    page.wait_for_timeout(300)  # the picture moves the page
    page.fill("#reentries", "2")
    page.click("#ask [type=submit]")
    page.wait_for_url("**/runs?id=*")
    page.wait_for_selector("dl.tiles", timeout=60_000)  # it was done, and the page loaded itself again
    page.click("summary")  # what was changed
    text = page.inner_text("main")
    assert "Times a stopped leg is sold again: 2 (usually 1)" in text and "How sure is this" in text
    for summary in page.locator("summary").all()[1:]:
        summary.click()
    fits(page)
    page.screenshot(path=str(SHOTS / f"runs-one-{width}-{scheme}.png"), full_page=True)
    page.locator("table.trades a").first.click()
    page.wait_for_url("**/backtest?date=*&run=*")
    assert "The backtest this day belongs to" in page.inner_text("main")
    page.go_back()
    page.dblclick("#delete")  # a double tap only asks
    assert page.inner_text("#delete") == "Tap again to delete it"
    page.wait_for_timeout(700)
    page.click("#delete")
    page.wait_for_url("**/runs")
