"""The tabs and the start page in a real Chrome (PBI #213)."""
import pytest

from tests.e2e.test_runs_browser import fits
from tests.e2e.test_sign_in_browser import add, chrome, device  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("PAP-06")


@pytest.mark.tc("TC-I213-01-1", "TC-I213-01-7")
@pytest.mark.parametrize("width, scheme", [(320, "dark"), (390, "light"), (1440, "light")])
def test_the_tabs_are_within_reach_and_cover_nothing(device, width, scheme):  # noqa: F811
    page = device(width, 780, scheme)
    add(page)
    tabs = {"Paper": "/paper", "Chart": "/straddle", "Backtests": "/runs", "More": "/more", "Home": "/"}
    for text, path in tabs.items():
        page.click(f".tabs >> text='{text}'")
        page.wait_for_url(f"**{path}")
        page.wait_for_load_state()
        assert page.inner_text(".tabs [aria-current]").strip() == text
        fits(page)
        for tab in page.locator(".tabs a").all():
            box = tab.bounding_box()
            assert box["height"] >= 44 and box["width"] >= 44
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        bar = page.locator(".tabs").bounding_box()
        for box in [e.bounding_box() for e in page.locator("main > *:visible").all()][-2:]:
            if box and box["height"] > 1:  # the end of the page is above the tabs, or beside them
                assert box["y"] + box["height"] <= bar["y"] + 1 or box["x"] >= bar["x"] + bar["width"]


@pytest.mark.tc("TC-I213-01-6")
def test_a_span_with_one_tap(device):  # noqa: F811
    page = device(390, 780, "light")
    add(page)
    page.goto("/runs")
    first, last = page.input_value("#from"), page.input_value("#to")
    assert page.inner_text(".spans [aria-pressed=true]") == "All"
    page.fill("#from", last)
    page.dispatch_event("#from", "change")
    assert page.locator(".spans [aria-pressed=true]").count() == 0
    page.click(".spans >> text=All")
    assert (page.input_value("#from"), page.input_value("#to")) == (first, last)


@pytest.mark.tc("TC-I213-01-2")
def test_the_start_page_says_when_it_is_old(device):  # noqa: F811
    page = device(390, 780, "light")
    add(page)
    before = page.get_attribute("#now", "data-seen")
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    page.evaluate("document.getElementById('now').dataset.seen = 'older'")  # as if something new had come
    page.wait_for_selector("#now:not([data-seen=older])")
    assert page.get_attribute("#now", "data-seen").split()[0] == before.split()[0]
    assert any(u.endswith("/api/paper") for u in asked)
    page.evaluate("document.addEventListener('click', (e) => e.preventDefault())")  # stay here, to look at the line
    page.click("text=Paper trading ›")
    page.click(".menu >> text=Market rules")
    assert "loading" in page.get_attribute("body", "class")
    page.context.set_offline(True)
    page.wait_for_selector("#lost:not([hidden])")
    assert "No connection. What you see is old" in page.inner_text("#lost")
    page.context.set_offline(False)
    page.wait_for_selector("#lost", state="hidden")
