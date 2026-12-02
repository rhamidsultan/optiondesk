"""S0-04 AC6 (#18): only optiondesk.broker.gateway may touch the broker SDK or its hosts."""
from pathlib import Path

import pytest

from tools import check_broker_imports as scan

pytestmark = pytest.mark.req("SEC-09")

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.tc("TC-S0-04-5")
def test_repo_src_has_kiteconnect_only_in_gateway():
    assert scan.violations(ROOT / "src") == []


def _plant(tmp_path, name, code):
    pkg = tmp_path / "optiondesk" / "engine"
    pkg.mkdir(parents=True)
    (pkg / name).write_text(code)
    return scan.violations(tmp_path)


@pytest.mark.tc("TC-S0-04-8")
@pytest.mark.parametrize("code", [
    "import kiteconnect\n",
    "import kiteconnect.connect as kc\n",
    "import os, kiteconnect\n",
    "from kiteconnect import KiteConnect\n",
    "from kiteconnect.connect import KiteConnect\n",
    "import importlib\nm = importlib.import_module('kiteconnect')\n",
    "import importlib\nm = importlib.import_module('kite' + 'connect')\n",
    "import importlib\nm = importlib.import_module(name='kiteconnect')\n",
    "from importlib import import_module as im\nm = im('kiteconnect')\n",
    "from importlib import import_module as im\nm = im(NAME)\n",
    "m = __import__(\"kiteconnect\")\n",
    "def f(name):\n    return __import__(name)\n",
    "exec('import ' + 'kite' + 'connect')\n",
    "eval('1')\n",
    "URL = 'https://api.kite.trade/orders'\n",
    "URL = 'https://api.kite' '.trade/orders'\n",
    "URL = 'https://api.kite' + '.trade/orders'\n",
    "WS = 'wss://ws.kite.trade'\n",
    "LOGIN = 'https://kite.zerodha.com/connect/login'\n",
    "def f(gw):\n    return gw._transport.place_order()\n",
    "from optiondesk.broker.gateway import BrokerGateway\nclass Open(BrokerGateway):\n    pass\n",
    "def broken(:\n",
])
def test_sample_module_outside_gateway_is_flagged(tmp_path, code):
    found = _plant(tmp_path, "sneaky.py", code)
    assert found and {v.path.name for v in found} == {"sneaky.py"}


@pytest.mark.tc("TC-S0-04-8")
@pytest.mark.parametrize("name,text", [
    ("settings.yaml", "broker_url: https://api.kite.trade\n"),
    ("page.html", "<a href='https://kite.zerodha.com'>x</a>\n"),
])
def test_hosts_in_non_python_files_are_flagged(tmp_path, name, text):
    assert [v.path.name for v in _plant(tmp_path, name, text)] == [name]


@pytest.mark.parametrize("code", [
    "import importlib\nm = importlib.import_module('json')\n",
    "import os\nx = os.path.join('a', 'b')\n",
    "URL = 'https://example.com'\n",
])
def test_clean_module_is_not_flagged(tmp_path, code):
    assert _plant(tmp_path, "clean.py", code) == []


def test_same_code_inside_gateway_is_allowed(tmp_path):
    pkg = tmp_path / "optiondesk" / "broker"
    pkg.mkdir(parents=True)
    (pkg / "gateway.py").write_text("import kiteconnect\nURL = 'https://api.kite.trade'\n")
    assert scan.violations(tmp_path) == []


def test_a_file_named_gateway_elsewhere_is_not_allowed(tmp_path):
    pkg = tmp_path / "other" / "optiondesk" / "broker"
    pkg.mkdir(parents=True)
    (pkg / "gateway.py").write_text("import kiteconnect\n")
    assert [v.path.name for v in scan.violations(tmp_path)] == ["gateway.py"]
