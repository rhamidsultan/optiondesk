"""The Mac's script that sends raw price files (PBI F-11, #12), against a server made of a folder."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "deploy" / "send-prices.command"
pytestmark = [pytest.mark.req("DATA-09"),
              pytest.mark.skipif(not shutil.which("rsync"), reason="needs rsync (the CI runner and macOS have it)")]

SSH = """#!/bin/bash
# stands in for ssh: skips its options and the host, notes what sudo should do, runs the rest here
while [[ "$1" == -* ]]; do shift 2; done; shift
case "$*" in sudo*) echo "$*" >> "$OD_TEST_LOG" ;; *) exec bash -c "$*" ;; esac
"""


@pytest.fixture
def mac(tmp_path):
    for name in ("truedata/underlying/NIFTY_50_1min.csv.gz", "truedata/underlying/NIFTY_BANK_1min.csv.gz",
                 "truedata/options/NIFTY/2026-01-27/23500CE.csv.gz", "truedata/options/BANKNIFTY/2026-01-27/1CE.csv.gz",
                 "truedata/options/NIFTY/.DS_Store", "spot/NIFTY_minute.csv"):
        path = tmp_path / "data dir" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    (tmp_path / "days").mkdir()
    (tmp_path / "days" / "2026-12-29.tar.gz").write_text("day")
    (tmp_path / "days" / "2026-12-29.sha256sums").write_text("sums")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "ssh").write_text(SSH)
    (tmp_path / "bin" / "ssh").chmod(0o755)
    (tmp_path / "my key.pem").write_text("not a key")
    (tmp_path / "staging.env").write_text(f'OD_HOST="ubuntu@203.0.113.10"\nOD_KEY="{tmp_path}/my key.pem"\n')
    return tmp_path


def send(mac: Path, **more: str) -> subprocess.CompletedProcess:
    env = os.environ | {"PATH": f"{mac / 'bin'}:{os.environ['PATH']}", "OD_STAGING_CONF": str(mac / "staging.env"),
                        "OD_RAW_DATA": str(mac / "data dir"), "OD_RAW_RECORDED": str(mac / "days"),
                        "OD_INCOMING": str(mac / "server"), "OD_TEST_LOG": str(mac / "log")} | more
    return subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL)


def test_only_what_the_import_needs_is_sent_and_then_brought_in(mac):
    for _ in range(2):
        r = send(mac)
        assert r.returncode == 0, r.stderr
    server = mac / "server"
    assert sorted(str(p.relative_to(server)) for p in server.rglob("*") if p.is_file()) == [
        "sec1/2026-12-29.tar.gz", "spot/NIFTY_minute.csv", "truedata/options/NIFTY/2026-01-27/23500CE.csv.gz",
        "truedata/underlying/NIFTY_50_1min.csv.gz"]
    assert "Zerodha minutes: nothing on this Mac" in r.stdout
    assert (mac / "log").read_text().splitlines() == [
        "sudo ~/optiondesk/deploy/prices.sh prepare", "sudo ~/optiondesk/deploy/prices.sh import"] * 2


def test_without_a_server_or_files_it_says_so_and_sends_nothing(mac):
    r = send(mac, OD_STAGING_CONF=str(mac / "none.env"))
    assert r.returncode == 1 and "No server set" in r.stdout
    r = send(mac, OD_RAW_DATA=str(mac / "nowhere"))
    assert r.returncode == 1 and "There is no folder" in r.stdout
    assert not (mac / "server").exists() and not (mac / "log").exists()
