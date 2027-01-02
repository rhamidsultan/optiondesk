"""Names the stored prices, so that a result says which ones it was made with."""
from __future__ import annotations

import hashlib
import json

from optiondesk.prices import importer
from optiondesk.prices.quality import basis
from optiondesk.prices.store import Store


def price_version(store: Store) -> str:
    """Changes whenever other prices were imported, they were checked in another way, or days that waited for their
    check got it."""
    log = importer.read_log(store)
    units = {key: unit["sha256"] for key, unit in log["units"].items()}
    return hashlib.sha256(json.dumps([basis(), units, log.get("to_check", [])], sort_keys=True).encode()
                          ).hexdigest()[:16]
