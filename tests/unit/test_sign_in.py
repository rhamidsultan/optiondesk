"""B-19 (#42): sign in with a passkey. Each test names its case; the cases are in the PBI."""
from __future__ import annotations

import logging
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from starlette.routing import WebSocketRoute

from optiondesk import env
from optiondesk.auth import admin, settings
from optiondesk.auth.passkeys import BAD_SIGN_IN
from optiondesk.auth.settings import AuthSettings, SettingsError
from optiondesk.auth.store import Store
from optiondesk.web.app import CHECKS, FONTS, OPEN, create_app
from tests.soft_passkey import SoftPasskey

pytestmark = [pytest.mark.req("USR-02"), pytest.mark.req("SEC-03")]
tc = pytest.mark.tc
ROOT = Path(__file__).resolve().parents[2]
HOST = "203-0-113-10.sslip.io"
ORIGIN = f"https://{HOST}"
A, B = "198.51.100.1", "198.51.100.2"


class Clock:
    def __init__(self) -> None:
        self.t = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.t

    def go(self, **k: float) -> None:
        self.t += timedelta(**k)


class World:
    """The app on its web address, with a clock we move."""

    def __init__(self, url: str, name: str = "staging", hours: float = 12) -> None:
        self.url, self.clock = url, Clock()
        self.store = Store(url, self.clock)
        self.store.create_schema()
        self.settings = AuthSettings(url, ORIGIN, hours)
        self.app = create_app(env.Environment(name), "a" * 40, "0.0.0", self.settings, self.store)

    def browser(self, address: str = A, agent: str = "iPhone", origin: str | None = ORIGIN) -> TestClient:
        headers = {"x-forwarded-proto": "https", "x-forwarded-for": address, "user-agent": agent}
        if origin:
            headers["origin"] = origin
        return TestClient(self.app, base_url=ORIGIN, headers=headers, follow_redirects=False)

    def enrol(self, browser: TestClient, code: str | None = None, key: SoftPasskey | None = None):
        code = code or self.store.new_link("owner")
        key = key or SoftPasskey(ORIGIN, HOST)
        r = browser.post("/api/auth/enrol/options", json={"code": code})
        if r.status_code != 200:
            return key, r
        return key, browser.post("/api/auth/enrol", json={
            "code": code, "token": r.json()["token"], "credential": key.create(r.json()["options"])})

    def sign_in(self, browser: TestClient, key: SoftPasskey, **how):
        r = browser.post("/api/auth/sign-in/options", json={})
        assert r.status_code == 200, r.text
        return browser.post("/api/auth/sign-in", json={"token": r.json()["token"],
                                                       "credential": key.get(r.json()["options"], **how)})

    def rows(self, sql: str) -> list[tuple]:
        with psycopg.connect(self.url) as c:
            return c.execute(sql).fetchall()


@pytest.fixture
def url() -> str:
    url = os.environ.get("OD_TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("OD_TEST_DATABASE_URL must be set in CI")
        pytest.skip("needs a Postgres: set OD_TEST_DATABASE_URL")
    with psycopg.connect(url, autocommit=True) as c:
        c.execute("DROP SCHEMA public CASCADE")
        c.execute("CREATE SCHEMA public")
    return url


@pytest.fixture
def w(url) -> World:
    return World(url)


def ok(browser: TestClient) -> bool:
    return browser.get("/").status_code == 200


# ---- AC1
@tc("TC-B-19-1")
def test_sign_in_sets_protected_session_cookie(w):
    key, _ = w.enrol(w.browser())
    phone = w.browser()
    r = w.sign_in(phone, key)
    cookies = r.headers.get_list("set-cookie")
    assert r.status_code == 200 and len(cookies) == 1
    assert cookies[0].startswith("__Host-od_session=")
    for part in ("HttpOnly", "Secure", "SameSite=strict", "Path=/", "Max-Age=43200"):
        assert part in cookies[0]
    assert "Domain" not in cookies[0] and ok(phone)


@tc("TC-B-19-2")
def test_session_ends_at_default_12_hours(w):
    phone = w.browser()
    w.enrol(phone)
    token = phone.cookies["__Host-od_session"]
    w.clock.go(hours=11, minutes=59, seconds=59)
    assert ok(phone)
    w.clock.go(seconds=1)
    r = w.browser().get("/api/anything", headers={"cookie": f"__Host-od_session={token}"})
    assert r.status_code == 401


@tc("TC-B-19-3")
def test_activity_does_not_extend_session(url):
    w = World(url, hours=1)
    phone = w.browser()
    w.enrol(phone)
    for _ in range(11):
        w.clock.go(minutes=5)
        assert ok(phone)
    w.clock.go(minutes=4, seconds=59)
    assert ok(phone)
    w.clock.go(seconds=1)
    assert not ok(phone)


@tc("TC-B-19-5")
def test_bad_passkey_answers_are_refused(w):
    key, _ = w.enrol(w.browser())
    texts = set()

    def refused(r, browser):
        texts.add(r.json()["error"])
        assert r.status_code == 400 and "set-cookie" not in r.headers and not ok(browser)

    for how in ({"spoil": True}, {"origin": "https://evil.example"}, {"verified": False}):
        b = w.browser(B)
        refused(w.sign_in(b, key, **how), b)
    b = w.browser(B)
    refused(w.sign_in(b, SoftPasskey(ORIGIN, HOST)), b)              # never registered
    other = SoftPasskey(ORIGIN, HOST)                                  # a known passkey's name, another key
    other.id = key.id
    refused(w.sign_in(b, other), b)
    o = b.post("/api/auth/sign-in/options", json={}).json()             # a challenge is good for one try
    answer = {"token": o["token"], "credential": key.get(o["options"])}
    assert w.browser(B).post("/api/auth/sign-in", json=answer).status_code == 200
    refused(b.post("/api/auth/sign-in", json=answer), b)
    o = b.post("/api/auth/sign-in/options", json={}).json()             # and for 5 minutes
    w.clock.go(minutes=5)
    refused(b.post("/api/auth/sign-in", json={"token": o["token"], "credential": key.get(o["options"])}), b)
    assert texts == {BAD_SIGN_IN}


@pytest.mark.parametrize("body", [b"", b"[]", b"{", b'{"token": 5}', b'{"token": "x"}',
                                  b'{"token": "x", "credential": []}',
                                  b'{"token": "x", "credential": {"id": 7}}', b"[" * 30000, b"x" * 40000,
                                  b'{"token": "\\ud800", "credential": {}}'])
def test_malformed_sign_ins_are_refused_quietly(w, body):
    r = w.browser().post("/api/auth/sign-in", content=body)
    assert r.status_code == 400 and "error" in r.json()


# ---- AC2
@tc("TC-B-19-6")
def test_add_prints_one_link_that_adds_one_passkey(w, monkeypatch, capsys):
    monkeypatch.setattr(admin.settings, "load", lambda _: w.settings)
    monkeypatch.setattr(admin.env, "current", lambda: env.Environment("staging"))
    monkeypatch.setattr(admin, "Store", lambda _: w.store)
    assert admin.main(["add"]) == 0
    links = re.findall(r"https?://\S+", capsys.readouterr().out)
    assert len(links) == 1 and links[0].startswith(f"{ORIGIN}/enrol#")
    admin.main(["list"])
    assert "No passkeys yet" in capsys.readouterr().out
    key, r = w.enrol(w.browser(), links[0].split("#")[1])
    assert r.status_code == 200
    admin.main(["list"])
    out = capsys.readouterr().out
    assert out.count("\n") == 1 and "iPhone" in out and "27 Dec 2026 17:30 IST" in out
    assert w.sign_in(w.browser(), key).status_code == 200


@tc("TC-B-19-7")
def test_link_stops_at_15_minutes(w):
    for wait, status, count in ((dict(minutes=14, seconds=59), 200, 1), (dict(minutes=15), 400, 1)):
        code, key, b = w.store.new_link("owner"), SoftPasskey(ORIGIN, HOST), w.browser()
        w.clock.go(minutes=11)
        o = b.post("/api/auth/enrol/options", json={"code": code}).json()
        w.clock.go(**wait)
        w.clock.go(minutes=-11)
        r = b.post("/api/auth/enrol", json={"code": code, "token": o["token"], "credential": key.create(o["options"])})
        assert r.status_code == status and len(w.store.passkeys()) == count


@tc("TC-B-19-8")
def test_used_link_is_refused(w):
    code = w.store.new_link("owner")
    assert w.enrol(w.browser(), code)[1].status_code == 200
    w.clock.go(minutes=1)
    assert w.enrol(w.browser(), code)[1].status_code == 400 and len(w.store.passkeys()) == 1


@tc("TC-B-19-9")
def test_failed_registration_does_not_use_up_link(w):
    code, b = w.store.new_link("owner"), w.browser()
    o = b.post("/api/auth/enrol/options", json={"code": code}).json()
    bad = SoftPasskey(ORIGIN, HOST).create(o["options"], verified=False)
    assert b.post("/api/auth/enrol", json={"code": code, "token": o["token"], "credential": bad}).status_code == 400
    w.clock.go(minutes=5)
    assert w.enrol(b, code)[1].status_code == 200 and len(w.store.passkeys()) == 1


@tc("TC-B-19-10")
def test_link_used_twice_at_once_adds_one_passkey(w):
    for n in range(1, 21):
        code = w.store.new_link("owner")
        tries = []
        for _ in range(2):
            b, key = w.browser(), SoftPasskey(ORIGIN, HOST)
            o = b.post("/api/auth/enrol/options", json={"code": code}).json()
            tries.append((b, {"code": code, "token": o["token"], "credential": key.create(o["options"])}))
        with ThreadPoolExecutor(2) as pool:
            got = sorted(pool.map(lambda t: t[0].post("/api/auth/enrol", json=t[1]).status_code, tries))
        assert got == [200, 400] and len(w.store.passkeys()) == n
        w.clock.go(minutes=6)                                          # the refused tries must not add up to a block


@tc("TC-B-19-11")
def test_wrong_link_is_refused(w):
    code = w.store.new_link("owner")
    for bad in (code[:-1] + ("A" if code[-1] != "A" else "B"), "", code + " "):
        assert w.browser().post("/api/auth/enrol/options", json={"code": bad}).status_code == 400
    assert w.store.passkeys() == []


def test_a_newer_link_and_a_removal_cancel_links(w):
    first, second = w.store.new_link("owner"), w.store.new_link("owner")
    assert w.enrol(w.browser(), first)[1].status_code == 400
    assert w.enrol(w.browser(), second)[1].status_code == 200
    third = w.store.new_link("owner")
    assert w.store.remove_passkey(w.store.passkeys()[0].id)
    assert w.enrol(w.browser(), third)[1].status_code == 400


def test_a_device_is_not_added_twice(w):
    key, _ = w.enrol(w.browser())
    _, r = w.enrol(w.browser(), key=key)
    assert r.status_code == 400 and "already" in r.json()["error"] and len(w.store.passkeys()) == 1


def test_no_link_or_session_in_logs_or_database(w, caplog):
    caplog.set_level(logging.DEBUG)
    code, b = w.store.new_link("owner"), w.browser()
    w.enrol(b, code)
    secrets = (code, b.cookies["__Host-od_session"])
    kept = str([w.rows(f"SELECT * FROM {t}") for t in ("auth_log", "passkey_links", "sessions", "auth_challenges")])
    assert not any(s in caplog.text or s in kept for s in secrets)


# ---- AC3
def fail(w: World, times: int, address: str = A, kind: str = "sign-in") -> list[int]:
    b, out = w.browser(address), []
    for _ in range(times):
        r = (b.post("/api/auth/sign-in", json={"token": "x", "credential": {}}) if kind == "sign-in"
             else b.post("/api/auth/enrol/options", json={"code": "wrong"}))
        out.append(r.status_code)
    return out


@tc("TC-B-19-12")
@tc("TC-B-19-13")
def test_eleventh_try_after_ten_failures_is_429_and_logged(w):
    key, _ = w.enrol(w.browser(B))
    assert fail(w, 10) == [400] * 10
    b = w.browser(A)
    for _ in range(3):
        r = w.sign_in(b, key)
        assert r.status_code == 429 and "set-cookie" not in r.headers
    assert len(w.rows(f"SELECT 1 FROM auth_log WHERE event = 'blocked' AND address = '{A}'")) == 1
    assert w.sign_in(w.browser(B), key).status_code == 200
    assert w.sign_in(b, key).status_code == 429


@tc("TC-B-19-14")
def test_block_ends_after_15_minutes(w):
    key, _ = w.enrol(w.browser(B))
    fail(w, 5)
    w.clock.go(minutes=4, seconds=59)
    fail(w, 5)                                                         # no try until just before the end
    w.clock.go(minutes=14, seconds=59)
    assert w.sign_in(w.browser(A), key).status_code == 429
    w.clock.go(seconds=1)
    assert w.sign_in(w.browser(A), key).status_code == 200


@tc("TC-B-19-15")
def test_failures_outside_5_minutes_do_not_block(w):
    key, _ = w.enrol(w.browser(B))
    fail(w, 1)
    w.clock.go(minutes=4)
    fail(w, 8)
    w.clock.go(minutes=1, seconds=1)
    fail(w, 1)
    assert w.sign_in(w.browser(A), key).status_code == 200


@tc("TC-B-19-16")
def test_sign_in_and_link_failures_count_together(w):
    assert fail(w, 5) + fail(w, 5, kind="link") == [400] * 10
    assert fail(w, 1) + fail(w, 1, kind="link") == [429, 429]


def test_many_tries_at_once_do_not_slip_past_the_limit(w):
    with ThreadPoolExecutor(20) as pool:
        got = [s for r in pool.map(lambda _: fail(w, 1), range(30)) for s in r]
    assert got.count(400) == 10 and got.count(429) == 20


@tc("TC-B-19-17")
def test_forged_forwarded_address_does_not_avoid_block(w):
    """Our web server puts the real address last; whatever the client sent stands before it."""
    codes = [fail(w, 1, f"203.0.113.{i}, {A}")[0] for i in range(11)]
    assert codes == [400] * 10 + [429] and fail(w, 1, B) == [400]


@pytest.mark.parametrize("wait", [dict(minutes=5, seconds=1), dict(minutes=10)])
def test_a_pause_does_not_avoid_the_block(w, wait):
    key, _ = w.enrol(w.browser(B))
    fail(w, 10)
    w.clock.go(**wait)
    assert w.sign_in(w.browser(A), key).status_code == 429
    assert len(w.rows("SELECT 1 FROM auth_log WHERE event = 'blocked'")) == 1


def test_steady_guessing_gets_ten_tries_per_quarter_hour(w):
    got = []
    for _ in range(12):
        got += fail(w, 10)
        w.clock.go(minutes=5)
    assert got.count(400) == 40 and len(w.rows("SELECT 1 FROM auth_log WHERE event = 'blocked'")) == 4


def test_an_ipv6_network_counts_as_one_address(w):
    assert [fail(w, 1, f"2001:db8:1:2::{i}")[0] for i in range(11)][-1] == 429
    assert fail(w, 1, "2001:db8:1:3::1") == [400]


def test_an_open_session_is_not_affected_by_a_block(w):
    phone = w.browser(A)
    w.enrol(phone)
    assert fail(w, 11)[-1] == 429 and ok(phone)


# ---- AC4
@tc("TC-B-19-18")
def test_plain_http_and_wrong_host_are_refused(w):
    phone = w.browser()
    w.enrol(phone)
    for change in ({"x-forwarded-proto": "http"}, {"host": "evil.example"}, {"host": "203.0.113.10"},
                   {"host": f"{HOST}:8443"}):
        r = phone.get("/", headers=change)
        assert r.status_code in (403, 421) and "Signed in on" not in r.text
    bare = TestClient(w.app, base_url="http://127.0.0.1:8000")
    assert bare.get("/health").status_code == bare.get("/version").status_code == 200
    assert bare.get("/").status_code == 421 and bare.post("/health").status_code == 421


@tc("TC-B-19-19")
def test_changes_need_the_apps_origin(w):
    phone = w.browser(origin=None)
    phone.headers["origin"] = ORIGIN
    w.enrol(phone)
    del phone.headers["origin"]
    changing = [r.path for r in w.app.routes if isinstance(r, APIRoute) and r.methods - {"GET", "HEAD"}]
    assert "/api/auth/sign-out" in changing
    for path in changing:
        for origin in ("https://evil.example", "null", f"http://{HOST}", None):
            r = phone.post(path, json={}, headers={"origin": origin} if origin else {})
            assert r.status_code == 403, (path, origin)
    assert ok(phone)
    assert phone.post("/api/auth/sign-out", headers={"origin": ORIGIN}).status_code == 200 and not ok(phone)


# ---- AC5
@tc("TC-B-19-20")
def test_every_protected_route_refuses_signed_out(w):
    routes = [r for r in w.app.routes if isinstance(r, APIRoute) and r.path not in OPEN]
    assert {r.path for r in routes} >= {"/", "/api/auth/sign-out"}
    for cookie in ({}, {"cookie": "__Host-od_session=made-up"}):
        for r in routes:
            for method in r.methods:
                got = w.browser().request(method, r.path, headers=cookie)
                if r.path.startswith("/api/"):
                    assert got.status_code == 401
                else:
                    assert got.status_code == 303 and got.headers["location"] == "/signin"
        assert w.browser().get("/no-such-page", headers=cookie).status_code == 303
        assert w.browser().get("/api/no-such", headers=cookie).status_code == 401
        assert w.browser().get("/static/../app.py", headers=cookie).status_code == 303


@tc("TC-B-19-21")
def test_public_routes_open_and_show_no_data(w):
    w.enrol(w.browser(agent="SecretDevice iPhone"))
    for path in sorted(p for p in OPEN if not p.startswith("/api/")):
        r = w.browser().get(path)
        assert r.status_code == 200 and "owner" not in r.text and "Signed in on" not in r.text, path


def test_without_the_database_nobody_is_signed_in(w, monkeypatch):
    phone = w.browser()
    w.enrol(phone)
    monkeypatch.setattr(w.store, "_url", "postgresql://od@127.0.0.1:1/none")
    assert phone.get("/").status_code == 503 and phone.get("/api/x").status_code == 503
    assert phone.post("/api/auth/sign-in/options", json={}).status_code == 503
    assert w.browser().get("/").status_code == 503 and w.browser().get("/api/x").status_code == 503
    assert phone.get("/health").status_code == 200


# ---- AC6, AC7, AC9
@tc("TC-B-19-22")
def test_signed_out_cookie_stops_working(w):
    one, two = w.browser(), w.browser(B)
    key, _ = w.enrol(one)
    w.sign_in(two, key)
    copied = {"cookie": f"__Host-od_session={one.cookies['__Host-od_session']}"}
    assert one.post("/api/auth/sign-out").status_code == 200
    assert w.browser().get("/", headers=copied).status_code == 303
    assert w.browser().post("/api/auth/sign-out", headers=copied).status_code == 401
    assert ok(two)


@tc("TC-B-19-23")
@tc("TC-B-19-24")
def test_remove_ends_passkey_and_its_sessions_at_once(w, monkeypatch, capsys):
    monkeypatch.setattr(admin.settings, "load", lambda _: w.settings)
    monkeypatch.setattr(admin.env, "current", lambda: env.Environment("staging"))
    monkeypatch.setattr(admin, "Store", lambda _: w.store)
    a1, a2, b1 = w.browser(), w.browser(), w.browser(B, agent="Macintosh")
    key1, _ = w.enrol(a1)
    w.sign_in(a2, key1)
    key2, _ = w.enrol(b1)
    for wrong in (["remove", "9"], ["remove", "abc"], ["remove"], ["remove", "-1"], ["remove", "²"], []):
        assert admin.main(wrong) != 0
    assert len(w.store.passkeys()) == 2 and ok(a1) and ok(a2)
    capsys.readouterr()
    assert admin.main(["remove", str(w.store.passkeys()[0].id)]) == 0
    assert not ok(a1) and not ok(a2) and ok(b1)
    assert w.sign_in(w.browser(), key1).status_code == 400
    assert w.sign_in(w.browser(B), key2).status_code == 200
    assert admin.main(["remove", str(w.store.passkeys()[0].id)]) == 0
    assert w.enrol(w.browser())[1].status_code == 200       # the last one can go, and `add` brings access back


@tc("TC-B-19-27")
def test_passkeys_and_sessions_survive_a_restart(w):
    phone = w.browser()
    key, _ = w.enrol(phone)
    again = World(w.url)
    again.clock.t = w.clock.t + timedelta(hours=1)
    later = again.browser()
    cookie = {"cookie": f"__Host-od_session={phone.cookies['__Host-od_session']}"}
    assert later.get("/", headers=cookie).status_code == 200
    assert again.sign_in(later, key).status_code == 200


# ---- AC10, settings
@tc("TC-B-19-30")
@pytest.mark.parametrize("name", ["dev", "test", "staging", "live"])
def test_environment_label_matches_od_env(url, name):
    w = World(url, name)
    phone = w.browser()
    w.enrol(phone)
    texts = [w.browser().get("/signin"), w.browser().get("/enrol"), phone.get("/"), phone.get("/nothing-here"),
             w.browser().get("/", headers={"host": "evil.example"})]
    assert [r.status_code for r in texts] == [200, 200, 200, 404, 421]
    for r in texts:
        assert ("STAGING" in r.text) is (name == "staging")
        assert (f"{name.upper()}: not live, no real orders" in r.text) is (name != "live")
        assert ("LIVE: real money" in r.text) is (name == "live")


@pytest.mark.parametrize("name,environ", [
    ("staging", {}), ("live", {}), ("staging", {"OD_DATABASE_URL": "x"}),
    ("staging", {"OD_DATABASE_URL": "x", "OD_PUBLIC_ORIGIN": f"http://{HOST}"}),
    ("staging", {"OD_DATABASE_URL": "x", "OD_PUBLIC_ORIGIN": "http://localhost:8000"}),
    ("test", {"OD_DATABASE_URL": "x", "OD_PUBLIC_ORIGIN": f"http://{HOST}"}),
    ("staging", {"OD_DATABASE_URL": "x", "OD_PUBLIC_ORIGIN": f"{ORIGIN}/path"}),
    *[("staging", {"OD_DATABASE_URL": "x", "OD_PUBLIC_ORIGIN": ORIGIN, "OD_SESSION_HOURS": h})
      for h in ("0", "-1", "abc", "nan", "169")]])
def test_unsafe_settings_stop_the_app(name, environ):
    with pytest.raises(SettingsError):
        settings.load(env.Environment(name), environ)


def test_settings_defaults():
    s = settings.load(env.Environment("staging"), {"OD_DATABASE_URL": "x", "OD_PUBLIC_ORIGIN": ORIGIN})
    assert s and (s.session_hours, s.rp_id, s.host) == (12, HOST, HOST)
    assert settings.load(env.Environment("dev"), {}) is None


def test_a_made_up_host_cannot_reach_a_closed_page(w):
    for host in ("x/health?", "x/version#", f"{HOST}/health?"):
        assert w.browser().get("/", headers={"host": host}).status_code == 421


def test_there_is_no_websocket_the_gate_would_not_see(w):
    assert not [r for r in w.app.routes if isinstance(r, WebSocketRoute)]


def test_every_open_path_is_meant_to_be_open():
    assert CHECKS == {"/health", "/version"}
    assert OPEN - CHECKS - FONTS == {
        "/signin", "/enrol", "/static/app.css", "/static/app.js", "/api/auth/sign-in/options",
                             "/api/auth/sign-in", "/api/auth/enrol/options", "/api/auth/enrol", "/api/feed"}
