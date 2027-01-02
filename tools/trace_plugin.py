"""pytest plugin: registers the req/tc markers and writes trace.json (test id -> markers)."""
from __future__ import annotations

import json


def junit_key(nodeid: str, name: str) -> str:
    """junit's key: nodeid `tests/unit/test_x.py::TestCls::test_y[p]` -> `tests.unit.test_x.TestCls::test_y[p]`."""
    prefix = nodeid[: -len(name)].removesuffix("::") if nodeid.endswith(name) else nodeid.rsplit("::", 1)[0]
    parts = prefix.split("::")  # the name (with any "::" inside parameter ids) is already cut off
    module = parts[0].removesuffix(".py").replace("/", ".")
    return ".".join([module, *parts[1:]]) + "::" + name


def pytest_configure(config):
    config.addinivalue_line("markers", "req(*ids): requirement IDs this test proves")
    config.addinivalue_line("markers", "real_fills: with the measured slippage of settings.toml, not a round one")
    config.addinivalue_line("markers", "tc(*ids): test case IDs this test automates")
    config._trace = {}


def pytest_collection_modifyitems(session, config, items):
    for item in items:
        marks = {"req": [], "tc": []}
        for name in ("req", "tc"):
            for m in item.iter_markers(name):
                marks[name].extend(m.args)
        if marks["req"] or marks["tc"]:
            config._trace[junit_key(item.nodeid, item.name)] = marks


def pytest_unconfigure(config):
    if getattr(config, "_trace", None) is not None:
        with open("trace.json", "w") as f:
            json.dump(config._trace, f, indent=1, sort_keys=True)
