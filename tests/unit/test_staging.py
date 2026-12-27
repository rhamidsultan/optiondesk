"""S0-06 (#20): staging provisioning refuses broker credentials, and the guard check proves refusals on a server."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from optiondesk import env
from optiondesk.broker import guard_check
from optiondesk.broker.gateway import GUARDED

pytestmark = pytest.mark.req("SEC-09")

ROOT = Path(__file__).resolve().parents[2]
PROVISION = ROOT / "deploy" / "provision.sh"
DEPLOY = ROOT / "deploy" / "deploy.sh"


def run(script, *args, extra_env=None):
    e = {"PATH": "/usr/bin:/bin", "HOME": "/tmp"}
    e.update(extra_env or {})
    return subprocess.run(["bash", str(script), *args], capture_output=True, text=True, env=e)


@pytest.fixture
def etc(tmp_path):
    d = tmp_path / "etc-optiondesk"
    d.mkdir()
    return d


@pytest.mark.tc("TC-S0-06-1")
def test_dry_run_with_kite_variable_in_the_shell_exits_1(etc):
    r = run(PROVISION, "--env", "staging", "--dry-run", "--etc-dir", str(etc), extra_env={"KITE_API_KEY": "x"})
    assert r.returncode == 1 and "KITE_" in r.stderr


@pytest.mark.tc("TC-S0-06-1")
@pytest.mark.parametrize("line", ["KITE_API_KEY=x", "export KITE_ACCESS_TOKEN=y", "  KITE_API_SECRET=z"])
def test_dry_run_with_kite_line_in_the_env_file_exits_1(etc, line):
    (etc / "env").write_text(f"OD_ENV=staging\n{line}\n")
    r = run(PROVISION, "--env", "staging", "--dry-run", "--etc-dir", str(etc))
    assert r.returncode == 1 and "KITE_" in r.stderr


@pytest.mark.tc("TC-S0-06-1")
def test_dry_run_clean_passes_and_changes_nothing(etc):
    r = run(PROVISION, "--env", "staging", "--dry-run", "--etc-dir", str(etc))
    assert r.returncode == 0 and "checks passed" in r.stdout
    assert list(etc.iterdir()) == []


@pytest.mark.parametrize("args,why", [
    (["--env", "live", "--dry-run"], "must be staging"),
    (["--env", "prod", "--dry-run"], "must be staging"),
    (["--dry-run"], "must be staging"),
    (["--env", "staging", "--etc-dir", "/tmp/x"], "only allowed with --dry-run"),
])
def test_provision_refuses_anything_but_staging(args, why):
    r = run(PROVISION, *args)
    assert r.returncode == 1 and why in r.stderr


def test_provision_never_turns_live_into_staging(etc):
    (etc / "env").write_text("OD_ENV=live\n")
    r = run(PROVISION, "--env", "staging", "--dry-run", "--etc-dir", str(etc))
    assert r.returncode == 1 and "live" in r.stderr


@pytest.mark.parametrize("args,extra,why", [
    (["0.1"], {}, "usage"),
    (["0.1.0-rc.0"], {}, "usage"),
    (["0.1.0;id"], {}, "usage"),
    (["0.1.0-rc.1", "--image", "ghcr.io/x/y;id"], {}, "bad --image"),
    (["0.1.0-rc.1"], {"KITE_ACCESS_TOKEN": "x"}, "KITE_"),
])
def test_deploy_refuses_bad_arguments_and_broker_variables_before_anything_else(args, extra, why):
    r = run(DEPLOY, *args, extra_env=extra)
    assert r.returncode == 1 and why in r.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="checks the non-root refusal")
def test_deploy_needs_root():
    r = run(DEPLOY, "0.1.0-rc.1")
    assert r.returncode == 1 and "root" in r.stderr


@pytest.mark.parametrize("script", ["provision.sh", "deploy.sh", "egress-block.sh"])
def test_scripts_pass_shellcheck(script):
    shellcheck = shutil.which("shellcheck")
    if not shellcheck:
        pytest.skip("shellcheck not installed (it is in the dev extra, so CI runs it)")
    r = subprocess.run([shellcheck, str(ROOT / "deploy" / script)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


# --- guard_check (AC4) ------------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _fresh_env_cache():
    env.current.cache_clear()
    yield
    env.current.cache_clear()


@pytest.mark.tc("TC-S0-06-5")
@pytest.mark.parametrize("name", ["staging", "test", "dev"])
def test_guard_check_passes_where_every_call_is_refused(monkeypatch, name):
    monkeypatch.setattr(env, "current", lambda: env.Environment(name))
    code, lines = guard_check.run()
    assert code == 0
    assert [ln for ln in lines if ln.startswith("refused: ")] == [f"refused: {m}" for m in GUARDED]


def test_guard_check_refuses_to_run_on_live(monkeypatch):
    monkeypatch.setattr(env, "current", lambda: env.Environment("live"))
    code, lines = guard_check.run()
    assert code == 2 and "live" in lines[0]


@pytest.mark.tc("TC-S0-06-5")
def test_guard_check_fails_if_the_guard_lets_a_call_through(monkeypatch):
    monkeypatch.setattr(env, "current", lambda: env.Environment("staging"))
    from optiondesk.broker import gateway
    monkeypatch.setattr(gateway.BrokerGateway, "_guard", lambda self, action: None)
    code, lines = guard_check.run()
    assert code == 1 and "FAILED" in lines[-1]


def test_egress_block_survives_several_runs_at_once(tmp_path):
    """The timer and provision.sh can start it together on a new server (seen in CI on 27 Dec 2026)."""
    stubs = tmp_path / "bin"
    stubs.mkdir()
    for name, body in {"getent": "echo '203.0.113.7 STREAM x'", "nft": "cat >/dev/null"}.items():
        (stubs / name).write_text(f"#!/bin/bash\n{body}\n")
        (stubs / name).chmod(0o755)
    env = {"PATH": f"{stubs}:/usr/bin:/bin", "OD_EGRESS_STATE": str(tmp_path / "state" / "addresses")}
    runs = [subprocess.Popen(["bash", str(ROOT / "deploy" / "egress-block.sh")], env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for _ in range(12)]
    for r in runs:
        out, _ = r.communicate(timeout=60)
        assert r.returncode == 0, out
    assert (tmp_path / "state" / "addresses").read_text() == "203.0.113.7\n"
