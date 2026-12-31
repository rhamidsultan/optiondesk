"""F-19 (#185) in a real Chrome: look up the market rules of a day on a phone."""
import os
from pathlib import Path

import pytest

from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = [pytest.mark.req("MKT-01"), pytest.mark.req("MKT-03")]
tc = pytest.mark.tc


def show(page, day):
    page.fill("#day", day)
    page.click("#pick button")
    page.wait_for_url(f"**/rules?date={day}")


@tc("TC-F-19-16")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 390, 1440])
def test_from_the_start_page_to_the_rules(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    shots = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))
    shots.mkdir(exist_ok=True)
    add(page)
    page.click("text=Market rules")
    page.wait_for_url("**/rules")
    assert page.input_value("#day") in page.content() and "NIFTY, " in page.inner_text("h2.day")
    show(page, "2026-10-19")
    page.click("summary")
    bar = page.locator("[data-env-bar]")
    assert bar.inner_text() == BAR and bar.bounding_box()["y"] == 0
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    for box in page.locator("main a, main button, main input, main summary").all():
        assert box.bounding_box()["height"] >= 44, box.inner_text()
    page.screenshot(path=str(shots / f"rules-{width}-{scheme}.png"), full_page=True)


@tc("TC-F-19-17")
def test_choose_a_day_and_step(device):  # noqa: F811
    page = device()
    add(page)
    page.goto("/rules")
    show(page, "2026-12-24")
    page.get_by_role("link", name="Next trading day").click()
    page.wait_for_url("**/rules?date=2026-12-28")
    assert page.input_value("#day") == "2026-12-28" and "Mon 28 Dec 2026" in page.inner_text("h2.day")
    page.get_by_role("link", name="Previous trading day").click()
    page.wait_for_url("**/rules?date=2026-12-24")
    show(page, "2026-10-05")
    assert "3,510 units" in page.inner_text("main")
    show(page, "2026-12-25")
    assert "NSE is closed: Christmas. Next trading day: Mon 28 Dec 2026." in page.inner_text(".status")
    page.press("#day", "Enter")                               # the keyboard works too
    page.wait_for_url("**/rules?date=2026-12-25")


def test_it_says_what_it_is_doing(device):  # noqa: F811
    page = device()
    add(page)
    page.goto("/rules?date=2026-12-24")
    page.fill("#day", "2026-12-25")
    assert page.inner_text("#message") == "Tap Show to see this day."
    page.fill("#day", "")
    page.click("#pick button")
    assert page.inner_text("#message") == "Choose a day first."
    tap = "s => { document.querySelector(s).click(); return document.getElementById('message').textContent; }"
    assert page.evaluate(tap, ".steps a:last-child") == "Loading…"
    page.wait_for_url("**/rules?date=2026-12-28")
    assert page.inner_text("#message") == ""
    page.go_back()                                                    # the date field names the day that is shown
    page.wait_for_url("**/rules?date=2026-12-24")
    page.wait_for_function("document.getElementById('day').value === '2026-12-24'")
    page.fill("#day", "2029-01-01")                                   # outside the tables: the page itself explains it
    page.click("#pick button")
    page.locator(".status").filter(has_text="The rules here cover").wait_for()


@tc("TC-F-19-18")
def test_signed_out_means_no_rules(device):  # noqa: F811
    page = device()
    add(page)
    page.goto("/rules?date=2026-12-29")
    page.goto("/more")
    page.click("#sign-out")
    page.wait_for_url("**/signin")
    page.goto("/rules?date=2026-12-29")
    assert page.url.endswith("/signin")
    page.click("#sign-in")
    page.wait_for_selector("[data-page=home]")
    page.goto("/rules")                                       # and an open page leaves when the sign-in ends
    page.evaluate("document.body.dataset.expires = '1'; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_url("**/signin#ended")
