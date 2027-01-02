"""What every unit test starts from."""
from dataclasses import replace
from decimal import Decimal
from functools import cache

import pytest

from optiondesk import settings


@pytest.fixture(autouse=True)
def _flat_slippage(monkeypatch, request):
    """Tests of the rules count with a round 0.25, so that a new measurement (settings.toml) leaves them alone.
    `real_fills` asks for the measured table."""
    if "real_fills" not in request.keywords:
        flat = replace(settings.load_fills(), market_slippage=Decimal("0.25"))
        monkeypatch.setattr("optiondesk.settings.fills", cache(lambda: flat))
