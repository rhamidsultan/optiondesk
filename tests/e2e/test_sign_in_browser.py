"""B-19 (#42) in a real Chrome with a virtual passkey device, against the pull request's test environment."""
import os
import re
import shlex
import subprocess
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api") if not os.environ.get("CI") else __import__(
    "playwright.sync_api", fromlist=["x"])

pytestmark = [pytest.mark.req("USR-02"), pytest.mark.req("SEC-03")]
tc = pytest.mark.tc
BAR = "TEST: not live, no real orders"


def admin(*args: str) -> str:
    """The server command, as deploy/passkey.sh runs it. CI says how to reach the app container."""
    command = os.environ.get("OD_E2E_ADMIN")
    if not command:
        pytest.fail("OD_E2E_ADMIN is not set (see .github/workflows/ci.yml)")
    return subprocess.run([*shlex.split(command), *args], check=True, capture_output=True, text=True).stdout


def link() -> str:
    found = re.findall(r"https?://\S+", admin("add"))
    assert len(found) == 1
    return found[0]


@pytest.fixture(scope="module")
def chrome():
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        yield browser
        browser.close()


@pytest.fixture
def device(chrome, base_url):
    """A fresh phone with its own passkey store."""
    made = []

    def make(width=390, height=780, scheme="light"):
        context = chrome.new_context(viewport={"width": width, "height": height}, color_scheme=scheme,
                                     base_url=base_url)
        page = context.new_page()
        cdp = context.new_cdp_session(page)
        cdp.send("WebAuthn.enable")
        cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {
            "protocol": "ctap2", "transport": "internal", "hasResidentKey": True, "hasUserVerification": True,
            "isUserVerified": True, "automaticPresenceSimulation": True}})
        made.append(context)
        return page
    yield make
    for c in made:
        c.close()


def add(page) -> None:
    page.goto(link())
    page.click("#enrol")
    page.wait_for_selector("[data-page=home]")


@tc("TC-B-19-1")
@tc("TC-B-19-6")
@tc("TC-B-19-22")
def test_add_a_device_sign_out_and_sign_in_again(device):
    page = device()
    page.goto("/")
    assert page.url.endswith("/signin")
    add(page)
    cookies = [c for c in page.context.cookies() if "od_session" in c["name"]]
    assert len(cookies) == 1 and cookies[0]["httpOnly"] and cookies[0]["sameSite"] == "Strict"
    page.goto("/more")
    page.click("#sign-out")
    page.wait_for_url("**/signin")
    page.go_back()
    page.wait_for_timeout(500)
    assert page.locator("#sign-out").count() == 0            # "back" does not bring the page back
    page.goto("/signin")
    page.click("#sign-in")
    page.wait_for_selector("[data-page=home]")
    page.goto("/more")
    assert "Signed in on" in page.inner_text("main")


@tc("TC-B-19-8")
def test_a_used_link_and_a_device_without_a_passkey_say_so(device):
    page = device()
    used = link()
    page.goto(used)
    page.click("#enrol")
    page.wait_for_selector("[data-page=home]")
    other = device()
    other.goto(used)
    other.click("#enrol")
    other.locator("#message").filter(has_text="used already").wait_for()
    assert other.is_enabled("#enrol")


@tc("TC-B-19-4")
@tc("TC-B-19-23")
def test_an_open_page_loses_access(device):
    page = device()
    add(page)
    number = admin("list").strip().splitlines()[-1].split()[0]
    admin("remove", number)
    assert page.evaluate("fetch('/api/anything').then(r => r.status)") == 401
    page.reload()
    assert page.url.endswith("/signin")
    add(page)                                                # and when its time is over it leaves by itself
    page.evaluate("document.body.dataset.expires = '1'; document.dispatchEvent(new Event('visibilitychange'))")
    page.wait_for_url("**/signin#ended")
    page.locator("#message").filter(has_text="Your sign-in has ended").wait_for()
    page.goto("/more")                                       # "Sign out" on a page whose passkey is gone leaves it too
    admin("remove", admin("list").strip().splitlines()[-1].split()[0])
    page.click("#sign-out")
    page.wait_for_url("**/signin#ended")


def test_a_slow_or_cancelled_sign_in_says_so(device):
    page = device()
    page.route("**/api/auth/sign-in/options", lambda route: None)      # the server never answers
    page.goto("/signin")
    page.evaluate("AbortSignal.timeout = () => { const c = new AbortController(); setTimeout(() => c.abort(), 700);"
                  " return c.signal; }")
    page.click("#sign-in")
    page.locator("#message").filter(has_text="Signing in").wait_for(timeout=400)
    page.locator("#message").filter(has_text="did not answer").wait_for()
    assert page.is_enabled("#sign-in")
    page.unroute("**/api/auth/sign-in/options")
    page.click("#sign-in")                                             # no passkey on this phone
    page.locator("#message").filter(has_text="No passkey was used").wait_for()


def test_links_and_buttons_are_big_enough_to_tap(device):
    page = device()
    for path in ("/signin", "/enrol"):
        page.goto(path)
        for box in page.locator("a, button").all():
            assert box.bounding_box()["height"] >= 44, path


@tc("TC-B-19-29")
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [390, 1440])
def test_every_page_names_its_environment(device, width, scheme):
    page = device(width, 780, scheme)
    shots = Path(os.environ.get("OD_E2E_SHOTS", "e2e-logs"))
    shots.mkdir(exist_ok=True)

    def check(name):
        bar = page.locator("[data-env-bar]")
        assert bar.inner_text() == BAR and bar.bounding_box()["y"] == 0
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.screenshot(path=str(shots / f"{name}-{width}-{scheme}.png"))
    page.goto("/signin")
    check("signin")
    page.goto("/enrol#wrong")
    page.click("#enrol")
    page.locator("#message").filter(has_text="used already or has run out").wait_for()
    check("enrol-refused")
    add(page)
    check("home")
    page.goto("/nothing-here")
    assert "Not found" in page.inner_text("main")
    check("not-found")
