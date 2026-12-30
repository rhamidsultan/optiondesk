"""Which version this is (PBI S0-05)."""
from __future__ import annotations

import importlib

from optiondesk import __version__


def build_info() -> tuple[str, str]:
    """(version, commit) written into the image at build time; never read from the process environment."""
    try:
        build = importlib.import_module("optiondesk._build")
    except ModuleNotFoundError:
        return __version__, "unknown"
    return str(build.VERSION), str(build.COMMIT)
