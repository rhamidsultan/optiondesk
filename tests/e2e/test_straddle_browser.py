"""F-20 (#193) in a real Chrome, on the made-up prices of tests/raw_prices.py (or any others that are there)."""
import json
import os
from pathlib import Path

import pytest

from tests.e2e.test_sign_in_browser import BAR, add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("UX-07")


@pytest.mark.tc("TC-F-20-10")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [320, 390, 1440])
def test_the_line_follows_the_finger_and_the_keys(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    page.click("text=Straddle chart")
    page.wait_for_url("**/straddle")
    assert page.inner_text("h1") == "Straddle chart" and page.locator("[data-env-bar]").inner_text() == BAR
    points = json.loads(page.get_attribute("#chart", "data-points"))

    def says(i: int) -> str:
        at, both, call, put, index, _ = points[i]
        nifty = "no price" if index is None else f"{index:,.2f}"
        return f"{at} both {both:.2f}, call {call:.2f}, put {put:.2f}, NIFTY {nifty}"

    assert "Touch the chart" in page.inner_text("#readout")
    drawing = page.locator("#chart svg").first
    drawing.scroll_into_view_if_needed()
    box = drawing.bounding_box()
    page.mouse.move(box["x"] + 0.5, box["y"] + box["height"] / 2)
    assert page.inner_text("#readout") == says(0)
    middle = len(points) // 2
    scale = box["width"] / float(page.get_attribute("#chart", "data-width"))
    page.mouse.move(box["x"] + points[middle][5] * scale, box["y"] + box["height"] / 2)
    assert page.inner_text("#readout") == says(middle)
    page.focus("#chart")
    for key, i in (("ArrowLeft", middle - 1), ("PageUp", middle - 16), ("ArrowRight", middle - 15), ("End", -1),
                   ("Home", 0)):
        page.keyboard.press(key)
        assert page.inner_text("#readout") == says(i)
    assert page.locator(".cross.on").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    for box in page.locator("main a, main button, main input, main summary").all():
        assert box.bounding_box()["height"] >= 44, box.inner_text()
    shots = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))
    shots.mkdir(exist_ok=True)
    page.screenshot(path=str(shots / f"straddle-{width}-{scheme}.png"), full_page=True)


@pytest.mark.tc("TC-F-20-11")
def test_another_time_strike_expiry_and_day(device):  # noqa: F811
    page = device(390, 780, "light")
    add(page)
    page.click("text=Straddle chart")
    page.fill("#time", "11:00")
    page.click("#pick button")
    page.wait_for_url("**time=11%3A00#result")
    assert "If sold at 11:00" in page.inner_text("main")
    top = page.locator("h2.day").bounding_box()["y"]
    assert 40 <= top <= 120, "the answer is at the top of the screen, below the bar"
    money = page.inner_text("h2.day").split()[0]
    page.click("nav[aria-label=Strikes] a:last-child")
    page.wait_for_url("**strike=**")
    higher = page.inner_text("h2.day").split()[0]
    assert int(higher.replace(",", "")) == int(money.replace(",", "")) + 50
    page.click("nav[aria-label=Expiries] a:last-child")
    page.wait_for_url("**expiry=**")
    assert page.inner_text("h2.day").split()[0] == higher and "If sold at 11:00" in page.inner_text("main")
    page.fill("#time", "12:00")
    page.click("#pick button")
    page.wait_for_url("**time=12%3A00&**")
    assert "strike=" in page.url and "expiry=" in page.url  # the same contracts at another time
    page.go_back()
    page.click("text=at the money")
    assert page.inner_text("h2.day").split()[0] == money
    page.click("nav[aria-label=Days] a")
    page.wait_for_url(lambda u: "strike" not in u and "time=11%3A00" in u)
    page.go_back()
    assert page.inner_text("h2.day").split()[0] == money and page.input_value("#time") == "11:00"
    page.fill("#time", "")
    page.click("#pick button")
    assert "Choose a day and a time first." in page.inner_text("#message")


@pytest.mark.parametrize("width", [320, 390])
def test_everything_fits_with_text_twice_as_large(device, width):  # noqa: F811
    page = device(width, 780, "light")
    add(page)
    page.click("text=Straddle chart")
    page.click("summary")
    page.evaluate("""() => [...document.querySelectorAll('main *')].filter((e) => !e.closest('svg'))
        .map((e) => [e, parseFloat(getComputedStyle(e).fontSize)])
        .forEach(([e, size]) => e.style.setProperty('font-size', 2 * size + 'px', 'important'))""")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    for name in ("#day", "#time"):  # the whole date and time can be read
        assert page.evaluate(f"document.querySelector('{name}').clientWidth") >= 230, name
