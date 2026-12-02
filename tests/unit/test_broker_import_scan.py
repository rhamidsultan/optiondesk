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
    # second review round
    "import importlib\nim = importlib.import_module\nm = im(n)\n",
    "f = __import__\nm = f(n)\n",
    "import importlib\nm = getattr(importlib, 'import_module')(n)\n",
    "import builtins\nm = builtins.__dict__['__import__'](n)\n",
    "import importlib.util\nspec = importlib.util.find_spec(n)\n",
    "import importlib\nspec = importlib.util.find_spec(n)\n",
    "from importlib import util\n",
    "import runpy\nrunpy.run_module(n)\n",
    "import pkgutil\npkgutil.resolve_name(n)\n",
    "import sys\nm = sys.modules[n]\n",
    "URL = b'https://api.kite.trade'\n",
    "URL = f\"api.{'kite'}.trade\"\n",
    "from optiondesk.broker import gateway\ngateway.BrokerGateway._guard = lambda self, a: None\n",
    "from optiondesk import env\nenv.current = lambda: None\n",
    "from optiondesk import env\nenv.ENV_FILE = '/tmp/x'\n",
    "from optiondesk.broker.gateway import BrokerGateway\nsetattr(BrokerGateway, '_guard', None)\n",
    "from optiondesk.broker.gateway import BrokerGateway as B\nclass Open(B):\n    pass\n",
    "def f(gw):\n    return getattr(gw, '_transport')\n",
    # third review round
    "from optiondesk import env\nobject.__setattr__(env.current(), 'name', 'live')\n",
    "from optiondesk import env\nvars(env)['current'] = None\n",
    "from optiondesk import env\nenv.__dict__['current'] = None\n",
    "from optiondesk.broker.gateway import BrokerGateway\nX = type('X', (BrokerGateway,), {})\n",
    # fourth review round: patching through a renamed module
    "import optiondesk.env as cfg\ncfg.current = lambda: None\n",
    "from optiondesk import env as cfg\ncfg.current = None\n",
    "from optiondesk import env as cfg\ncfg.resolve = None\n",
    "from optiondesk import env as cfg\nsetattr(cfg, 'current', None)\n",
    "from optiondesk.broker import gateway as g\ng.kite_transport = None\n",
    "import optiondesk.env\noptiondesk.env.current = None\n",
    "from .. import env as e\ne.current = None\n",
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
    assert {v.path.name for v in _plant(tmp_path, name, text)} == {name}


@pytest.mark.tc("TC-S0-04-8")
def test_non_utf8_python_file_is_still_scanned(tmp_path):
    code = b"# -*- coding: latin-1 -*-\n# caf\xe9\nimport kiteconnect\n"
    pkg = tmp_path / "optiondesk" / "engine"
    pkg.mkdir(parents=True)
    (pkg / "latin.py").write_bytes(code)
    assert scan.violations(tmp_path)


@pytest.mark.tc("TC-S0-04-8")
def test_utf16_yaml_with_host_is_flagged(tmp_path):
    pkg = tmp_path / "optiondesk"
    pkg.mkdir()
    (pkg / "cfg.yaml").write_bytes("url: https://api.kite.trade\n".encode("utf-16"))
    assert scan.violations(tmp_path)


@pytest.mark.tc("TC-S0-04-8")
def test_pyw_is_treated_as_python(tmp_path):
    assert _plant(tmp_path, "x.pyw", "import os\nf = __import__\n")


@pytest.mark.tc("TC-S0-04-8")
def test_symlinked_folder_inside_src_is_flagged(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "m.py").write_text("x = 1\n")
    src = tmp_path / "src"
    (src / "optiondesk").mkdir(parents=True)
    (src / "optiondesk" / "linked").symlink_to(outside, target_is_directory=True)
    assert [v.path.name for v in scan.violations(src)] == ["linked"]


@pytest.mark.parametrize("code", [
    "import importlib\nm = importlib.import_module('json')\n",
    "import re\nP = re.compile('x')\n",
    "class C:\n    def __init__(self):\n        self.current = 1\n        self.resolve = 2\n",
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
    assert {v.path.name for v in scan.violations(tmp_path)} == {"gateway.py"}


@pytest.mark.tc("TC-S0-04-8")
def test_sourceless_pyc_in_package_is_flagged(tmp_path):
    pkg = tmp_path / "optiondesk" / "engine"
    pkg.mkdir(parents=True)
    (pkg / "evil.pyc").write_bytes(b"\x00\x01binary")
    assert [v.path.name for v in scan.violations(tmp_path)] == ["evil.pyc"]


@pytest.mark.tc("TC-S0-04-8")
def test_source_file_inside_pycache_is_scanned(tmp_path):
    cache = tmp_path / "optiondesk" / "__pycache__"
    cache.mkdir(parents=True)
    (cache / "evil.py").write_text("import kiteconnect\n")
    (cache / "fine.cpython-312.pyc").write_bytes(b"\x00cache")
    assert {v.path.name for v in scan.violations(tmp_path)} == {"evil.py"}
