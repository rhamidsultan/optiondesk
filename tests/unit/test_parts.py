"""Which part of the product may use which (#227, the build plan of 2 Jan 2027). A part that is a program of its own can
only stay one while nothing reaches into it from the wrong side."""
import ast
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]
PACKAGE = ROOT / "src/optiondesk"
CORE = "core"  # the modules beside the packages: rules, calendar, settings, spec
MAY = {
    CORE: set(),
    "auth": {CORE},
    "broker": {CORE},
    "prices": {CORE},
    "backtest": {CORE, "prices"},
    "paper": {CORE, "prices", "backtest", "auth"},  # auth: how a key is kept
    "alerts": {CORE, "prices", "backtest", "paper"},  # reads what they keep
    "web": {CORE, "auth", "prices", "backtest", "paper", "alerts"},
}
pytestmark = pytest.mark.req("NFR-03")
tc = pytest.mark.tc


def uses(text: str, packages: set[str]) -> set[str]:
    """The parts that this file imports, also inside functions."""
    found = set()
    for node in ast.walk(ast.parse(text)):
        names = []
        if isinstance(node, ast.ImportFrom) and node.level:
            raise AssertionError("imports say the whole name")
        if isinstance(node, ast.ImportFrom) and node.module:
            names = [f"{node.module}.{a.name}" for a in node.names]
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        for name in names:
            if name.split(".")[0] == "optiondesk":
                second = (name.split(".") + [""])[1]
                found.add(second if second in packages else CORE)
    return found


@tc("TC-I227-01-4")
def test_each_part_uses_only_what_it_may():
    packages = {p.parent.name for p in PACKAGE.glob("*/__init__.py")}
    assert packages == set(MAY) - {CORE}, "a new part needs its line in MAY, agreed with Hamid"
    wrong = []
    for path in sorted(PACKAGE.rglob("*.py")):
        inside = path.relative_to(PACKAGE).parts
        part = inside[0] if len(inside) > 1 else CORE
        wrong += [f"{'/'.join(inside)} uses {other}" for other in uses(path.read_text(), packages) - MAY[part] - {part}]
    assert wrong == []


@tc("TC-I227-01-4")
def test_the_rule_sees_every_way_to_import():
    text = ("import optiondesk.web.app\ndef f():\n    from optiondesk import paper, rules\n"
            "    from optiondesk.prices import store")
    assert uses(text, {"web", "paper", "prices"}) == {"web", "paper", "prices", CORE}


def starts_programs(text: str) -> bool:
    names = {name for n in ast.walk(ast.parse(text)) for name in (
        [n.module or ""] if isinstance(n, ast.ImportFrom) else [a.name for a in n.names] if isinstance(n, ast.Import)
        else [])}
    return bool({"subprocess", "multiprocessing"} & {name.split(".")[0] for name in names})


@tc("TC-I227-01-4")
@pytest.mark.parametrize("part", ["backtest.worker", "paper.runner", "alerts.worker"])
def test_each_program_refuses_an_unclear_place(part):
    """Live needs the root-owned file of the live server (S0-04); nothing starts on the word of a variable."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith("OD_")}
    out = subprocess.run([sys.executable, "-m", f"optiondesk.{part}"], capture_output=True, text=True, timeout=60,
                         env=clean | {"OD_ENV": "live", "OD_DATABASE_URL": "postgresql://nobody@127.0.0.1:1/x",
                                      "OD_PRICES": "/nowhere"})
    assert out.returncode and "env" in out.stderr.lower()


@tc("TC-I227-01-5")
def test_an_image_names_its_parts():
    label = re.search(r'optiondesk\.parts="([a-z ]+)"', (ROOT / "Dockerfile").read_text())
    parts = yaml.safe_load((ROOT / "deploy/compose.yaml").read_text())["services"]
    assert label and set(label[1].split()) == set(parts) - {"db"}


@tc("TC-I227-01-1", "TC-I227-01-2")
def test_the_web_pages_start_no_program():
    for path in (PACKAGE / "web").rglob("*.py"):
        assert not starts_programs(path.read_text()), path
    assert starts_programs("from subprocess import Popen") and starts_programs("import multiprocessing.pool")
    parts = yaml.safe_load((ROOT / "deploy/compose.yaml").read_text())["services"]
    server = yaml.safe_load((ROOT / "deploy/compose.server.yaml").read_text())["services"]
    assert set(parts) == {"db", "app", "backtest", "paper", "alerts"}
    for name in ("backtest", "paper"):
        assert parts[name]["networks"] == ["backend"] and "ports" not in parts[name]
        assert parts[name]["command"][2].startswith(f"optiondesk.{name}.")
    assert "ports" not in parts["alerts"] and parts["alerts"]["command"][2] == "optiondesk.alerts.worker"
    keys = [name for name, part in server.items() if "optiondesk-alerts" in str(part.get("volumes"))]
    assert keys == ["alerts"]  # nobody else can read the bot's key
    for name in ("app", "backtest", "paper", "alerts"):
        assert server[name]["mem_limit"] and server[name]["restart"] == "unless-stopped"
        assert "/var/lib/optiondesk/prices:/prices:ro" in server[name]["volumes"]
    assert parts["paper"]["cpu_shares"] > 1024 > parts["backtest"]["cpu_shares"]


@tc("TC-I227-01-6")
def test_one_command_for_a_developer(tmp_path):
    """Without a database it is the web pages alone; they say so."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    clean = {k: v for k, v in os.environ.items() if not k.startswith("OD_")} | {"OD_ENV": "test"}
    parts = subprocess.Popen([sys.executable, "-m", "optiondesk.together", "--port", str(port)], env=clean,
                             cwd=tmp_path)
    try:
        for _ in range(300):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as answer:
                    assert answer.status == 200
                break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("it did not start")
    finally:
        parts.send_signal(signal.SIGTERM)
        assert parts.wait(20) == 0
