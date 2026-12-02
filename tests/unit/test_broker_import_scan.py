"""S0-04 AC6 (#18): only optiondesk.broker.gateway may touch the broker SDK or its hosts."""
from pathlib import Path

import pytest

from tools import check_broker_imports as scan

pytestmark = pytest.mark.req("SEC-09")

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.tc("TC-S0-04-5")
def test_repo_src_has_kiteconnect_only_in_gateway():
    assert scan.violations(ROOT / "src") == []


@pytest.mark.tc("TC-S0-04-8")
@pytest.mark.parametrize("code", [
    "import kiteconnect\n",
    "from kiteconnect import KiteConnect\n",
    "import importlib\nm = importlib.import_module('kiteconnect')\n",
    "m = __import__(\"kiteconnect\")\n",
    "URL = 'https://api.kite.trade/orders'\n",
    "LOGIN = 'https://kite.zerodha.com/connect/login'\n",
])
def test_sample_module_outside_gateway_is_flagged(tmp_path, code):
    pkg = tmp_path / "optiondesk" / "engine"
    pkg.mkdir(parents=True)
    (pkg / "sneaky.py").write_text(code)
    assert [v.path.name for v in scan.violations(tmp_path)] == ["sneaky.py"]


def test_same_code_inside_gateway_is_allowed(tmp_path):
    pkg = tmp_path / "optiondesk" / "broker"
    pkg.mkdir(parents=True)
    (pkg / "gateway.py").write_text("import kiteconnect\nURL = 'https://api.kite.trade'\n")
    assert scan.violations(tmp_path) == []
