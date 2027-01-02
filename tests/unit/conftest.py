"""What every unit test starts from."""
from dataclasses import replace
from decimal import Decimal
from functools import cache

import pytest

from optiondesk import settings


@pytest.fixture(autouse=True)
def _flat_slippage(request):
    """Tests of the rules count with a round 0.25, so that a new measurement (settings.toml) leaves them alone.
    `real_fills` asks for the measured table. It has a MonkeyPatch of its own: the test's one must end before the test
    file's own fixtures do."""
    with pytest.MonkeyPatch.context() as patch:
        if "real_fills" not in request.keywords:
            flat = replace(settings.load_fills(), market_slippage=Decimal("0.25"))
            patch.setattr("optiondesk.settings.fills", cache(lambda: flat))
        yield
