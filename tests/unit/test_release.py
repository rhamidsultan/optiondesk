"""S0-05 (#19): the release gate refuses anything but a green main commit, and a final tag only promotes an rc."""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import yaml

from tools import release

SHA = "a" * 40


def runs(*items, total=None):
    """Workflow runs of ci.yml for one commit: (run_number, status, conclusion)."""
    rs = [{"run_number": n, "run_attempt": 1, "status": st, "conclusion": c} for n, st, c in items]
    return {"total_count": len(rs) if total is None else total, "workflow_runs": rs}


class FakeShell:
    """Stands in for git and gh: on_main, the check runs, and the tags on the commit."""

    def __init__(self, on_main=True, check_runs=None, tags=()):
        self.on_main, self.check_runs, self.tags, self.calls = on_main, check_runs, list(tags), []

    def __call__(self, cmd):
        self.calls.append(cmd)
        if cmd[:3] == ["git", "rev-list", "--first-parent"]:
            rc, out = 0, ("b" * 40 + "\n" + (SHA + "\n" if self.on_main else ""))
        elif cmd[:2] == ["gh", "api"]:
            assert "actions/workflows/ci.yml/runs?head_sha=" in cmd[2] and "event=push&branch=main" in cmd[2]
            rc, out = 0, json.dumps(self.check_runs if self.check_runs is not None else runs((1, "completed",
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
    shell(tags=["v0.1.0-rc.9", "v0.1.0-rc.10", "v0.1.0-rc.2", "v0.1.0", "v0.0.9-rc.1"])
    out = release.plan("v0.1.0", SHA, "o/r")
    assert out["kind"] == "final" and out["rc_version"] == "0.1.0-rc.10"
    assert out["rc_versions"] == "0.1.0-rc.2 0.1.0-rc.9 0.1.0-rc.10"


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
    runs((1, "completed", "failure")),
    runs((1, "in_progress", None)),
    runs((1, "completed", "success"), (2, "completed", "failure")),  # the latest run wins
    runs(),  # ci never ran on main for this commit
    runs((1, "completed", "success"), total=150),  # more than one page: refuse rather than guess
])
def test_commit_whose_ci_is_not_green_is_refused(shell, check_runs):
    shell(check_runs=check_runs)
    with pytest.raises(release.ReleaseError, match="not success"):
        release.plan("v0.1.0-rc.1", SHA, "o/r")


@pytest.mark.parametrize("tag", ["0.1.0", "v0.1", "v0.1.0-rc.0", "v0.1.0-beta.1", "v0.1.0-rc.1;rm -rf /", "v01.0",
                                 "v0.1.0\n"])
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
def test_app_reports_the_build_baked_into_the_package_not_the_environment(monkeypatch):
    import types

    from fastapi.testclient import TestClient

    from optiondesk import build, env
    from optiondesk.web import app as web

    real = build.importlib.import_module
    fake = types.SimpleNamespace(VERSION="0.1.0-rc.1", COMMIT=SHA)
    monkeypatch.setattr(build.importlib, "import_module",
                        lambda name: fake if name == "optiondesk._build" else real(name))
    monkeypatch.setenv("OD_VERSION", "9.9.9")
    monkeypatch.setenv("OD_COMMIT", "f" * 40)
    body = TestClient(web.create_app(environment=env.Environment("test"))).get("/version").json()
    assert body == {"env": "test", "version": "0.1.0-rc.1", "commit": SHA}


def test_without_build_info_the_app_says_unknown():
    from optiondesk.build import build_info
    version, commit = build_info()
    assert commit == "unknown"


# --- the workflow and its shell helpers ------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]


def workflow():
    return yaml.safe_load((ROOT / ".github/workflows/release.yml").read_text())


@pytest.mark.tc("TC-S0-05-2")
def test_release_steps_run_under_pipefail_and_only_after_the_gate():
    wf = workflow()
    assert wf["defaults"]["run"]["shell"] == "bash"
    steps = wf["jobs"]["image"]["steps"]
    gate = next(i for i, st in enumerate(steps) if st.get("id") == "plan")
    for i, st in enumerate(steps):
        run = st.get("run", "")
        if any(w in run for w in ("docker push", "imagetools create", "tag_digest", "docker login")):
            assert i > gate, st["name"]
        if any(w in run for w in ("docker push", "tag_digest")):
            assert "steps.plan.outputs.kind" in st.get("if", ""), st["name"]
    assert "tools/release.py plan" in steps[gate]["run"]
    assert wf["permissions"] == {"contents": "read", "packages": "write", "actions": "read"}


FAKE_DOCKER = r'''#!/usr/bin/env bash
# fake docker for tests: registry is a directory of files <tag> holding a digest
reg="$FAKE_REG"
if [ "$1 $2 $3" = "buildx imagetools inspect" ]; then
  ref="${@: -1}"; key="${ref//[\/:@]/_}"
  [ -f "$reg/ERROR" ] && { echo "connection refused" >&2; exit 1; }
  if [[ "$ref" == *@sha256:* ]]; then echo "${ref##*@}"; exit 0; fi
  [ -f "$reg/$key" ] && { cat "$reg/$key"; exit 0; }
  echo "ERROR: $ref: not found" >&2; exit 1
elif [ "$1 $2 $3" = "buildx imagetools create" ]; then
  tag="$6"; src="$7"; key="${tag//[\/:@]/_}"; echo "${src##*@}" > "$reg/$key"; echo "create $tag" >> "$reg/LOG"
elif [ "$1" = "pull" ]; then exit 0
elif [ "$1" = "inspect" ]; then cat "$reg/REVISION"
else echo "unexpected docker $*" >&2; exit 2
fi
'''
D1 = "sha256:" + "1" * 64
D2 = "sha256:" + "2" * 64


@pytest.fixture
def registry(tmp_path):
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "docker").write_text(FAKE_DOCKER)
    (bindir / "docker").chmod(0o755)
    reg = tmp_path / "reg"
    reg.mkdir()

    def put(tag, digest):
        (reg / f"ghcr.io_rhamidsultan_optiondesk_{tag}").write_text(digest + "\n")

    def run(script):
        env = {"PATH": f"{bindir}:/usr/bin:/bin", "FAKE_REG": str(reg), "IMAGE": "ghcr.io/rhamidsultan/optiondesk"}
        return subprocess.run(["bash", "-eo", "pipefail", "-c", f"source {ROOT}/tools/release_lib.sh\n{script}"],
                              capture_output=True, text=True, env=env)

    return types_ns(reg=reg, put=put, run=run)


def types_ns(**kw):
    import types
    return types.SimpleNamespace(**kw)


@pytest.mark.tc("TC-S0-05-1")
def test_tag_digest_adds_a_new_tag_with_the_same_digest(registry):
    r = registry.run(f"tag_digest {D1} 0.1.0")
    assert r.returncode == 0, r.stderr
    assert registry.run("digest $IMAGE:0.1.0").stdout.strip() == D1


@pytest.mark.tc("TC-S0-05-1")
def test_tag_digest_never_moves_an_existing_tag(registry):
    registry.put("0.1.0", D2)
    r = registry.run(f"tag_digest {D1} 0.1.0")
    assert r.returncode == 1 and "refusing to move" in r.stderr
    assert not (registry.reg / "LOG").exists()


def test_tag_digest_is_a_no_op_when_already_right(registry):
    registry.put("0.1.0", D1)
    assert registry.run(f"tag_digest {D1} 0.1.0").returncode == 0
    assert not (registry.reg / "LOG").exists()


@pytest.mark.tc("TC-S0-05-1")
def test_unreadable_registry_fails_instead_of_matching(registry):
    (registry.reg / "ERROR").write_text("")
    assert registry.run("digest $IMAGE:0.1.0").returncode != 0
    r = registry.run("digest_or_absent $IMAGE:0.1.0")
    assert r.returncode != 0 and "cannot read" in r.stderr
    assert registry.run(f"tag_digest {D1} 0.1.0").returncode != 0


def test_missing_tag_reads_as_absent(registry):
    assert registry.run("digest_or_absent $IMAGE:0.1.0").stdout.strip() == "absent"


def test_require_revision(registry):
    (registry.reg / "REVISION").write_text(SHA + "\n")
    assert registry.run(f"require_revision $IMAGE@{D1} {SHA}").returncode == 0
    assert registry.run(f"require_revision $IMAGE@{D1} {'b' * 40}").returncode == 1


def test_registry_errors_that_mention_not_found_are_not_absent(registry, tmp_path):
    fake = registry.reg.parent / "bin" / "docker"
    fake.write_text("#!/usr/bin/env bash\n"
                    "echo 'ERROR: failed to authorize: fetching token: 404 Not Found' >&2; exit 1\n")
    r = registry.run("digest_or_absent $IMAGE:sha-x")
    assert r.returncode != 0 and "cannot read" in r.stderr


@pytest.mark.tc("TC-S0-05-2")
def test_gate_step_refuses_a_tag_that_is_not_the_pushed_commit(tmp_path):
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    git = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "init.defaultBranch=main"]
    subprocess.run([*git, "init", "-q", "--bare", str(origin)], check=True)
    subprocess.run([*git, "clone", "-q", str(origin), str(work)], check=True, capture_output=True)
    for msg in ("a", "b"):
        subprocess.run([*git, "-C", str(work), "commit", "-q", "--allow-empty", "-m", msg], check=True)
    subprocess.run([*git, "-C", str(work), "push", "-q", "origin", "HEAD:main"], check=True)
    a = subprocess.run(["git", "-C", str(work), "rev-parse", "HEAD~1"], capture_output=True, text=True).stdout.strip()
    subprocess.run([*git, "-C", str(work), "tag", "v0.1.0-rc.1"], check=True)  # tag on b
    subprocess.run([*git, "-C", str(work), "checkout", "-q", a], check=True)  # but the build context is a
    step = next(st for st in workflow()["jobs"]["image"]["steps"] if st.get("id") == "plan")
    out = tmp_path / "out"
    env = {"PATH": "/usr/bin:/bin", "TAG": "v0.1.0-rc.1", "GITHUB_SHA": a, "GITHUB_OUTPUT": str(out),
           "GITHUB_REPOSITORY": "o/r", "HOME": str(tmp_path)}
    r = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", step["run"]], cwd=work, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 1 and "is not the pushed commit" in r.stdout
    assert "kind=" not in (out.read_text() if out.exists() else "")
