"""S0-05 (#19): the release gate refuses anything but a green main commit, and a final tag only promotes an rc."""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tools import release

SHA = "a" * 40


def runs(*items):
    return {"check_runs": [{"id": i, "name": n, "status": s, "conclusion": c, "app": {"slug": "github-actions"}}
                           for i, n, s, c in items]}


class FakeShell:
    """Stands in for git and gh: on_main, the check runs, and the tags on the commit."""

    def __init__(self, on_main=True, check_runs=None, tags=()):
        self.on_main, self.check_runs, self.tags, self.calls = on_main, check_runs, list(tags), []

    def __call__(self, cmd):
        self.calls.append(cmd)
        if cmd[:2] == ["git", "merge-base"]:
            rc, out = (0 if self.on_main else 1), ""
        elif cmd[:2] == ["gh", "api"]:
            rc, out = 0, json.dumps(self.check_runs if self.check_runs is not None else runs((1, "checks", "completed",
                                                                                              "success")))
        elif cmd[:3] == ["git", "tag", "--points-at"]:
            rc, out = 0, "\n".join(self.tags)
        else:
            raise AssertionError(f"unexpected command {cmd}")
        return subprocess.CompletedProcess(cmd, rc, out, "")


@pytest.fixture
def shell(monkeypatch):
    def install(**kw):
        fake = FakeShell(**kw)
        monkeypatch.setattr(release, "_run", fake)
        return fake
    return install


@pytest.mark.tc("TC-S0-05-3")
def test_rc_tag_on_green_main_plans_rc_and_sha_tags(shell):
    shell()
    out = release.plan("v0.1.0-rc.1", SHA, "o/r")
    assert out == {"version": "0.1.0-rc.1", "kind": "rc", "image": "ghcr.io/rhamidsultan/optiondesk",
                   "sha_tag": f"sha-{SHA}"}


@pytest.mark.tc("TC-S0-05-1")
def test_final_tag_promotes_the_rc_on_the_same_commit(shell):
    shell(tags=["v0.1.0-rc.1", "v0.1.0-rc.2", "v0.1.0", "v0.0.9-rc.1"])
    out = release.plan("v0.1.0", SHA, "o/r")
    assert out["kind"] == "final" and out["rc_version"] == "0.1.0-rc.2"


@pytest.mark.tc("TC-S0-05-1")
def test_final_tag_without_an_rc_on_that_commit_is_refused(shell):
    shell(tags=["v0.1.0", "v0.2.0-rc.1"])
    with pytest.raises(release.ReleaseError, match="only promotes an rc"):
        release.plan("v0.1.0", SHA, "o/r")


@pytest.mark.tc("TC-S0-05-2")
def test_commit_not_on_main_is_refused_before_anything_else(shell):
    fake = shell(on_main=False)
    with pytest.raises(release.ReleaseError, match="not on main"):
        release.plan("v0.1.0-rc.1", SHA, "o/r")
    assert not any(c[:2] == ["gh", "api"] for c in fake.calls)


@pytest.mark.tc("TC-S0-05-5")
@pytest.mark.parametrize("check_runs", [
    runs((1, "checks", "completed", "failure")),
    runs((1, "checks", "in_progress", None)),
    runs((1, "checks", "completed", "success"), (2, "checks", "completed", "failure")),  # latest run wins
    runs((1, "lint", "completed", "success")),  # no `checks` run at all
    {"check_runs": [{"id": 1, "name": "checks", "status": "completed", "conclusion": "success",
                     "app": {"slug": "someone-else"}}]},  # a lookalike from another app
])
def test_commit_whose_ci_is_not_green_is_refused(shell, check_runs):
    shell(check_runs=check_runs)
    with pytest.raises(release.ReleaseError, match="not success"):
        release.plan("v0.1.0-rc.1", SHA, "o/r")


@pytest.mark.parametrize("tag", ["0.1.0", "v0.1", "v0.1.0-rc.0", "v0.1.0-beta.1", "v0.1.0-rc.1;rm -rf /", "v01.0"])
def test_malformed_tags_are_refused(shell, tag):
    shell()
    with pytest.raises(release.ReleaseError):
        release.plan(tag, SHA, "o/r")


def test_short_or_odd_sha_is_refused(shell):
    shell()
    with pytest.raises(release.ReleaseError, match="full 40-character"):
        release.plan("v0.1.0-rc.1", "abc123", "o/r")


def test_cli_prints_outputs_and_exits_nonzero_on_refusal(shell, capsys):
    shell()
    assert release.main(["plan", "--tag", "v0.1.0-rc.1", "--sha", SHA, "--repo", "o/r"]) == 0
    assert "kind=rc" in capsys.readouterr().out
    shell(on_main=False)
    assert release.main(["plan", "--tag", "v0.1.0-rc.1", "--sha", SHA, "--repo", "o/r"]) == 1
    assert "release refused" in capsys.readouterr().err


def serve(body):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.mark.tc("TC-S0-05-4")
def test_smoke_passes_when_version_and_commit_match():
    srv = serve({"env": "test", "version": "0.1.0-rc.1", "commit": SHA})
    try:
        release.smoke(f"http://127.0.0.1:{srv.server_port}", "0.1.0-rc.1", SHA, tries=2, wait=0)
    finally:
        srv.shutdown()


@pytest.mark.tc("TC-S0-05-4")
def test_smoke_fails_on_a_different_build():
    srv = serve({"env": "test", "version": "0.1.0-rc.1", "commit": "b" * 40})
    try:
        with pytest.raises(release.ReleaseError, match="smoke failed"):
            release.smoke(f"http://127.0.0.1:{srv.server_port}", "0.1.0-rc.1", SHA, tries=2, wait=0)
    finally:
        srv.shutdown()


@pytest.mark.tc("TC-S0-05-4")
def test_app_reports_the_version_baked_into_the_image(monkeypatch):
    from fastapi.testclient import TestClient

    from optiondesk import env
    from optiondesk.web.app import create_app

    monkeypatch.setenv("OD_VERSION", "0.1.0-rc.1")
    monkeypatch.setenv("OD_COMMIT", SHA)
    body = TestClient(create_app(environment=env.Environment("test"))).get("/version").json()
    assert body == {"env": "test", "version": "0.1.0-rc.1", "commit": SHA}
