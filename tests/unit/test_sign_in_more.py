"""B-19 (#42), written by the tester: the cases test_sign_in.py leaves open, and attempts to break sign-in."""
from __future__ import annotations

import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.routing import APIRoute

from optiondesk import env
from optiondesk.auth import admin
from optiondesk.web.app import OPEN
from tests.soft_passkey import SoftPasskey
from tests.unit.test_sign_in import HOST, ORIGIN, ROOT, A, B, World, fail, ok, url, w  # noqa: F401  (url, w: fixtures)

pytestmark = [pytest.mark.req("USR-02"), pytest.mark.req("SEC-03")]
tc = pytest.mark.tc
COOKIE = "__Host-od_session"
MARKER = "MARKER-7431"


@pytest.fixture
def command(w, monkeypatch, capsys):  # noqa: F811
    """deploy/passkey.sh without the container: returns (exit code, stdout, stderr)."""
    monkeypatch.setattr(admin.settings, "load", lambda _: w.settings)
    monkeypatch.setattr(admin.env, "current", lambda: env.Environment("staging"))
    monkeypatch.setattr(admin, "Store", lambda _: w.store)

    def run(*args: str) -> tuple[int, str, str]:
        capsys.readouterr()
        code = admin.main(list(args))
        return code, *capsys.readouterr()
    return run


# ---- AC1
@tc("TC-B-19-5")
def test_refused_sign_ins_leave_no_session_row(w):  # noqa: F811
    key, _ = w.enrol(w.browser())
    before = w.rows("SELECT count(*) FROM sessions")
    for how in ({"spoil": True}, {"origin": "https://evil.example"}, {"verified": False}):
        assert w.sign_in(w.browser(B), key, **how).status_code == 400
    assert w.sign_in(w.browser(B), SoftPasskey(ORIGIN, HOST)).status_code == 400
    assert w.rows("SELECT count(*) FROM sessions") == before == [(1,)]


@tc("TC-B-19-5")
def test_one_answer_sent_many_times_at_once_makes_one_session(w):  # noqa: F811
    key, _ = w.enrol(w.browser())
    for _ in range(5):
        b = w.browser(B)
        o = b.post("/api/auth/sign-in/options", json={}).json()
        answer = {"token": o["token"], "credential": key.get(o["options"])}
        with ThreadPoolExecutor(4) as pool:
            got = sorted(pool.map(lambda _, a=answer: w.browser(B).post("/api/auth/sign-in", json=a).status_code,
                                  range(4)))
        assert got == [200, 400, 400, 400]
        w.clock.go(minutes=6)


@tc("TC-B-19-5")
def test_a_challenge_for_adding_a_device_does_not_sign_in(w):  # noqa: F811
    key, _ = w.enrol(w.browser())
    b = w.browser(B)
    o = b.post("/api/auth/enrol/options", json={"code": w.store.new_link("owner")}).json()
    assert b.post("/api/auth/sign-in", json={"token": o["token"],
                                             "credential": key.get(o["options"])}).status_code == 400
    assert not ok(b)


@tc("TC-B-19-5")
@pytest.mark.parametrize("path,text", [("/api/auth/sign-in", '{"token": "\\ud800", "credential": {}}'),
                                       ("/api/auth/enrol/options", '{"code": "\\ud800"}')])
def test_half_a_character_is_refused_like_any_bad_input(w, path, text):  # noqa: F811
    r = w.browser().post(path, content=text)
    assert r.status_code == 400


# ---- AC2
@tc("TC-B-19-10")
def test_two_devices_twenty_times_add_one_each_time(w):  # noqa: F811
    for n in range(1, 21):
        code, start, tries = w.store.new_link("owner"), Barrier(2), []
        for _ in range(2):
            b, key = w.browser(), SoftPasskey(ORIGIN, HOST)
            o = b.post("/api/auth/enrol/options", json={"code": code}).json()
            tries.append((b, {"code": code, "token": o["token"], "credential": key.create(o["options"])}))

        def finish(t, start=start):
            start.wait()
            return t[0].post("/api/auth/enrol", json=t[1]).status_code
        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(finish, tries)) == [200, 400]
        assert len(w.store.passkeys()) == n
        w.clock.go(minutes=6)


@tc("TC-B-19-11")
def test_empty_or_missing_link_code_is_refused(w):  # noqa: F811
    w.store.new_link("owner")
    for sent in ({"code": ""}, {}, {"code": None}):
        assert w.browser().post("/api/auth/enrol/options", json=sent).status_code == 400
    assert w.store.passkeys() == []


def test_a_link_replaced_or_a_phone_removed_while_adding_is_refused(w):  # noqa: F811
    w.enrol(w.browser())
    for cancel in (lambda: w.store.new_link("owner"), lambda: w.store.remove_passkey(w.store.passkeys()[0].id)):
        code, b, key = w.store.new_link("owner"), w.browser(), SoftPasskey(ORIGIN, HOST)
        o = b.post("/api/auth/enrol/options", json={"code": code}).json()
        cancel()
        before = len(w.store.passkeys())
        r = b.post("/api/auth/enrol", json={"code": code, "token": o["token"], "credential": key.create(o["options"])})
        assert r.status_code == 400 and len(w.store.passkeys()) == before


def test_two_adds_at_once_leave_one_link(w):  # noqa: F811
    w.store.new_link("owner")
    for _ in range(20):
        start = Barrier(4)

        def add(_, start=start):
            start.wait()
            return w.store.new_link("owner")
        with ThreadPoolExecutor(4) as pool:
            codes = list(pool.map(add, range(4)))
        assert sum(w.store.link_user(c) is not None for c in codes) == 1


# ---- AC3
@tc("TC-B-19-14")
@pytest.mark.parametrize("wait", [dict(minutes=5), dict(minutes=6), dict(minutes=14, seconds=59)])
def test_the_block_holds_when_the_next_try_comes_late(w, wait):  # noqa: F811
    """AC3: any further try gets 429 until 15 minutes after the 10th failure, also if none was made in between."""
    key, _ = w.enrol(w.browser(B))
    assert fail(w, 10) == [400] * 10
    w.clock.go(**wait)
    assert w.sign_in(w.browser(A), key).status_code == 429


@tc("TC-B-19-14")
def test_the_block_ends_at_15_minutes_without_a_try_in_between(w):  # noqa: F811
    key, _ = w.enrol(w.browser(B))
    fail(w, 10)
    w.clock.go(minutes=15)
    assert w.sign_in(w.browser(A), key).status_code == 200


@tc("TC-B-19-12")
def test_the_block_is_logged_with_address_and_time(w):  # noqa: F811
    fail(w, 11)
    assert w.rows("SELECT address, at FROM auth_log WHERE event = 'blocked'") == [(A, w.clock.t)]


def test_correct_sign_ins_never_block(w):  # noqa: F811
    key, _ = w.enrol(w.browser(B))
    assert [w.sign_in(w.browser(A), key).status_code for _ in range(15)] == [200] * 15


# ---- AC4, AC5
@tc("TC-B-19-20")
def test_signed_out_answers_hold_no_stored_data(w):  # noqa: F811
    w.enrol(w.browser())
    w.rows(f"UPDATE passkeys SET device = '{MARKER}' RETURNING 1")
    w.rows(f"UPDATE users SET name = '{MARKER}' RETURNING 1")
    paths = [r.path for r in w.app.routes if isinstance(r, APIRoute) and r.path not in OPEN]
    for path in [*paths, "/none", "/api/none", "/openapi.json", "/docs", "/signin/", "//", "/static/", "/health/x"]:
        for cookie in ("", f"{COOKIE}=made-up"):
            for method in ("GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS"):
                r = w.browser().request(method, path, headers={"cookie": cookie} if cookie else {})
                assert r.status_code == (401 if path.startswith("/api/") else 303), (method, path)
                assert MARKER not in r.text


@tc("TC-B-19-20")
def test_a_route_added_later_is_closed_too(w):  # noqa: F811
    w.app.add_api_route("/api/later", lambda: {"x": MARKER})
    w.app.add_api_route("/later", lambda: {"x": MARKER})
    api, page = w.browser().get("/api/later"), w.browser().get("/later")
    assert api.status_code == 401 and page.status_code == 303 and MARKER not in api.text + page.text


@tc("TC-B-19-21")
@pytest.mark.parametrize("passkeys", [0, 3])
def test_sign_in_page_and_its_files_are_the_same_whatever_is_stored(url, passkeys):  # noqa: F811
    empty = World(url)

    def read():
        page = empty.browser().get("/signin")
        files = re.findall(r'(?:src|href)="([^"]+)"', page.text)
        assert len(files) == 2
        got = [page, *(empty.browser().get(f) for f in (*files, "/enrol", "/health", "/version"))]
        assert [r.status_code for r in got] == [200] * len(got)
        return [r.text for r in got]
    before = read()
    for _ in range(passkeys):
        empty.enrol(empty.browser())
    assert read() == before


@pytest.mark.parametrize("cookie", [{}, {"cookie": f"{COOKIE}=made-up"}])
def test_without_the_database_a_page_and_an_api_answer_503(w, monkeypatch, cookie):  # noqa: F811
    """AC5: both answer 503, with or without a cookie."""
    monkeypatch.setattr(w.store, "_url", "postgresql://od@127.0.0.1:1/none")
    b = w.browser()
    assert [b.get(p, headers=cookie).status_code for p in ("/", "/api/x")] == [503, 503]


@tc("TC-B-19-19")
def test_a_foreign_page_cannot_add_a_device_or_sign_in(w):  # noqa: F811
    key, _ = w.enrol(w.browser())
    code, b = w.store.new_link("owner"), w.browser()
    new = SoftPasskey(ORIGIN, HOST)
    add = b.post("/api/auth/enrol/options", json={"code": code}).json()
    sign = b.post("/api/auth/sign-in/options", json={}).json()
    calls = {"/api/auth/enrol": {"code": code, "token": add["token"], "credential": new.create(add["options"])},
             "/api/auth/sign-in": {"token": sign["token"], "credential": key.get(sign["options"])}}
    rows = "SELECT (SELECT count(*) FROM passkeys), (SELECT count(*) FROM sessions)"
    for path, sent in calls.items():
        for origin in ("https://evil.example", "null", f"http://{HOST}", ""):
            assert b.post(path, json=sent, headers={"origin": origin}).status_code == 403
    assert w.rows(rows) == [(1, 1)]
    assert [b.post(p, json=sent).status_code for p, sent in calls.items()] == [200, 200]
    assert w.rows(rows) == [(2, 3)]


# ---- AC6, AC7, AC9
@tc("TC-B-19-22")
def test_sign_out_twice_and_copied_cookie_on_an_api(w):  # noqa: F811
    one = w.browser()
    w.enrol(one)
    copied = {"cookie": f"{COOKIE}={one.cookies[COOKIE]}"}
    assert one.post("/api/auth/sign-out").status_code == 200
    assert w.browser().get("/api/anything", headers=copied).status_code == 401
    assert one.post("/api/auth/sign-out").status_code < 500


@tc("TC-B-19-23")
@tc("TC-B-19-24")
def test_list_numbers_each_passkey_and_wrong_numbers_say_so(w, command):  # noqa: F811
    phone, mac = w.browser(), w.browser(B, agent="Macintosh")
    w.enrol(phone)
    w.enrol(mac)
    code, out, _ = command("list")
    assert code == 0 and re.findall(r"^(\d+)  (iPhone|Mac)", out, re.M) == [("1", "iPhone"), ("2", "Mac")]
    for wrong in (["remove", "9"], ["remove", "abc"], ["remove"]):
        code, _, err = command(*wrong)
        assert code != 0 and err.strip()
    assert command("list")[1] == out and ok(phone) and ok(mac)


@tc("TC-B-19-27")
def test_signed_out_and_expired_sessions_stay_ended_after_a_restart(w):  # noqa: F811
    kept, gone = w.browser(), w.browser(B)
    key, _ = w.enrol(kept)
    w.sign_in(gone, key)
    cookies = [{"cookie": f"{COOKIE}={b.cookies[COOKIE]}"} for b in (kept, gone)]
    gone.post("/api/auth/sign-out")
    again = World(w.url)
    again.clock.t = w.clock.t
    assert [again.browser().get("/api/x", headers=c).status_code for c in cookies] == [404, 401]
    again.clock.go(hours=12)
    assert [again.browser().get("/api/x", headers=c).status_code for c in cookies] == [401, 401]
    assert again.sign_in(again.browser(), key).status_code == 200


@tc("TC-B-19-11")
@tc("TC-B-19-24")
@pytest.mark.parametrize("uid,reached", [("1000", False), ("0", True)])
def test_only_root_reaches_the_container(tmp_path, uid, reached):
    """With an app container that answers, so that only the root check can refuse."""
    for name, does in (("id", f"echo {uid}"), ("docker", '[ "$1" = ps ] && echo c1 || echo "$@" >> "$0.ran"')):
        (tmp_path / name).write_text(f"#!/bin/sh\n{does}\n")
        (tmp_path / name).chmod(0o755)
    for args in (["add"], ["remove", "1"]):
        r = subprocess.run(["bash", str(ROOT / "deploy/passkey.sh"), *args], capture_output=True, text=True,
                           env={"PATH": f"{tmp_path}:/usr/bin:/bin"})
        assert (r.returncode == 0) is reached
    assert (tmp_path / "docker.ran").exists() is reached


# ---- AC10
@tc("TC-B-19-30")
@pytest.mark.parametrize("name", ["dev", "test", "staging", "live"])
def test_error_pages_name_their_environment(url, name, monkeypatch):  # noqa: F811
    w = World(url, name)  # noqa: F811
    phone = w.browser()
    w.enrol(phone)

    def broken():
        raise RuntimeError(MARKER)
    w.app.add_api_route("/broken", broken)
    pages = [phone.get("/broken"), phone.get("/", headers={"x-forwarded-proto": "http"}),
             phone.post("/", headers={"origin": "null"}), phone.post("/")]
    monkeypatch.setattr(w.store, "_url", "postgresql://od@127.0.0.1:1/none")
    pages.append(phone.get("/"))
    assert [r.status_code for r in pages] == [500, 403, 403, 405, 503]
    for r in pages:
        assert MARKER not in r.text
        bar = "LIVE: real money" if name == "live" else f"{name.upper()}: not live, no real orders"
        assert bar in r.text and ("STAGING" in r.text) is (name == "staging")
        assert name != "live" or ("not live" not in r.text and "no real orders" not in r.text)
