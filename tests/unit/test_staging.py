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


@pytest.mark.parametrize("script", ["provision.sh", "deploy.sh", "egress-block.sh", "lib.sh", "passkey.sh",
                                    "prices.sh", "send-prices.command"])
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
    assert (tmp_path / "state" / "addresses").read_text().splitlines()[0] == "203.0.113.7 api.kite.trade"


def _lib(call, *path_dirs, **env):
    path = ":".join([*map(str, path_dirs), "/usr/bin", "/bin"])
    return subprocess.run(["bash", "-c", f'set -euo pipefail; . "{ROOT}/deploy/lib.sh"; {call}'],
                          env={"PATH": path, **env}, capture_output=True, text=True)


@pytest.mark.parametrize("code,ok", [(7, True), (0, False), (6, False), (28, False), (22, False), (127, False)])
def test_only_a_refused_connection_proves_the_block(tmp_path, code, ok):
    (tmp_path / "curl").write_text(f"#!/bin/bash\nexit {code}\n")
    (tmp_path / "curl").chmod(0o755)
    assert (_lib("host_blocked", tmp_path).returncode == 0) is ok


def test_a_kite_variable_dropped_on_the_way_is_still_seen():
    """sudo cleans the environment; `env -i` does the same here. The parent still holds the variable."""
    inner = f'env -i PATH=/usr/bin:/bin bash -c \'. "{ROOT}/deploy/lib.sh"; kite_env_present\'; exit $?'
    clean = {"PATH": "/usr/bin:/bin"}
    found = subprocess.run(["bash", "-c", inner], env={**clean, "KITE_API_KEY": "x"})
    assert found.returncode == 0
    if not any(k.startswith("KITE_") for k in os.environ):
        assert subprocess.run(["bash", "-c", inner], env=clean).returncode == 1


def test_the_container_probe_refuses_an_answering_broker_and_an_unknown_name():
    import http.server
    import sys
    import threading
    probe = _lib('printf %s "$CONTAINER_PROBE"').stdout.replace("443", "int(sys.argv.pop())")
    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = str(server.server_port)

    def ask(host):
        code = probe.replace("for host in sys.argv[1:]:", "port = int(sys.argv.pop())\nfor host in sys.argv[1:]:")
        code = code.replace("int(sys.argv.pop()), type", "port, type")
        return subprocess.run([sys.executable, "-c", code, host, port], capture_output=True, text=True)
    assert "reachable" in ask("127.0.0.1").stderr
    server.shutdown()
    server.server_close()
    assert ask("127.0.0.1").returncode == 0
    assert ask("no-such-host.invalid").returncode != 0


def test_egress_block_needs_an_address_for_both_broker_hosts(tmp_path):
    (tmp_path / "getent").write_text('#!/bin/bash\n[ "$2" = api.kite.trade ] && echo "203.0.113.7 STREAM x"\n')
    (tmp_path / "nft").write_text("#!/bin/bash\ncat >/dev/null\n")
    for f in ("getent", "nft"):
        (tmp_path / f).chmod(0o755)
    r = subprocess.run(["bash", str(ROOT / "deploy" / "egress-block.sh")], capture_output=True, text=True,
                       env={"PATH": f"{tmp_path}:/usr/bin:/bin", "OD_EGRESS_STATE": str(tmp_path / "s" / "a")})
    assert r.returncode == 1 and "kite.zerodha.com" in r.stderr


def test_the_block_is_loaded_at_boot_before_docker():
    text = PROVISION.read_text()
    assert "Before=docker.service" in text and "systemctl enable optiondesk-egress-block.service" in text


def test_a_container_that_cannot_start_reaches_the_rollback():
    assert 'if start "$REF" && smoke "$REF"' in DEPLOY.read_text()


def test_a_server_opens_443_on_every_address_unless_ci_says_otherwise():
    text = (ROOT / "deploy" / "compose.server.yaml").read_text()
    assert [ln.strip() for ln in text.splitlines() if ":443" in ln and "- " in ln] == ['- "${OD_WEB_PORT:-443}:443"']
    for script in (DEPLOY, PROVISION, ROOT / "deploy" / "passkey.sh"):
        assert "OD_WEB_PORT" not in script.read_text(), script.name
