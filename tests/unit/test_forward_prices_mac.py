"""The Mac's script that lets the Algo Lab server pass prices on (PBI P-01, #88), against servers made of folders."""
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
pytestmark = pytest.mark.req("DATA-04")
KEY = "k" * 43
SSH = f"""#!/bin/bash
# stands in for ssh: runs in a folder for each server, answers what sudo would, and notes it
while [[ "$1" == -* ]]; do shift 2; done; host="${{1#*@}}"; shift
cd "$OD_TEST/$host" || exit 1
echo "$host: $*" >> "$OD_TEST/log"
case "$*" in
  "sudo cat /etc/optiondesk/host") cat host ;;
  "sudo ~/optiondesk/deploy/feed.sh new") echo "{KEY}" ;;
  sudo*) cat > /dev/null ;;
  *) exec bash -c "$*" ;;
esac
"""


@pytest.fixture
def mac(tmp_path):
    for name in ("bin", "203.0.113.10", "203.0.113.20"):
        (tmp_path / name).mkdir()
    (tmp_path / "bin" / "ssh").write_text(SSH)
    (tmp_path / "bin" / "ssh").chmod(0o755)
    (tmp_path / "203.0.113.10" / "host").write_text("203-0-113-10.sslip.io\n")
    (tmp_path / "staging.env").write_text('OD_HOST="ubuntu@203.0.113.10"\nOD_KEY="/a key.pem"\n')
    (tmp_path / "server.env").write_text('ALGO_HOST="ubuntu@203.0.113.20"\nALGO_KEY="/b key.pem"\n')
    return tmp_path


def run(mac: Path, *what: str, **more: str) -> subprocess.CompletedProcess:
    env = os.environ | {"PATH": f"{mac / 'bin'}:{os.environ['PATH']}", "OD_STAGING_CONF": str(mac / "staging.env"),
                        "ALGO_SERVER_CONF": str(mac / "server.env"), "OD_TEST": str(mac)} | more
    script = ROOT / "deploy" / "forward-prices.command"
    return subprocess.run(["bash", str(script), *what], env=env, capture_output=True, text=True,
                          stdin=subprocess.DEVNULL)


@pytest.mark.tc("TC-P-01-5")
def test_the_key_goes_from_one_server_to_the_other_unseen(mac):
    r = run(mac)
    assert r.returncode == 0, r.stderr
    there = mac / "203.0.113.20" / ".od-forward"
    assert json.loads((there / "config.json").read_text()) == {
        "url": "https://203-0-113-10.sslip.io", "key": KEY, "folder": "/opt/algolab/data/sec1"}
    assert (there / "forward_prices.py").read_bytes() == (ROOT / "deploy/forward/forward_prices.py").read_bytes()
    assert (there / "config.json").stat().st_mode & 0o077 == 0
    assert KEY not in r.stdout + r.stderr + (mac / "log").read_text()
    assert (mac / "log").read_text().splitlines()[-1] == "203.0.113.20: sudo bash -s install"


def test_removing_it(mac):
    assert run(mac, "remove").returncode == 0
    assert (mac / "log").read_text().splitlines() == [
        "203.0.113.10: sudo ~/optiondesk/deploy/feed.sh remove", "203.0.113.20: sudo bash -s remove"]


def test_the_key_is_taken_back_also_when_the_other_server_is_away(mac):
    (mac / "203.0.113.20").rmdir()
    assert run(mac, "remove").returncode != 0
    assert (mac / "log").read_text() == "203.0.113.10: sudo ~/optiondesk/deploy/feed.sh remove\n"


@pytest.mark.parametrize("host, conf, says", [("", "staging.env", "does not say its web address"),
                                              ("a b; rm", "staging.env", "does not say its web address"),
                                              ("x.sslip.io", "none.env", "There is no")])
def test_nothing_is_set_up_when_something_is_missing(mac, host, conf, says):
    (mac / "203.0.113.10" / "host").write_text(host)
    r = run(mac, OD_STAGING_CONF=str(mac / conf))
    assert r.returncode == 1 and says in r.stdout and not (mac / "203.0.113.20" / ".od-forward").exists()
