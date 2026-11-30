"""pytest plugin: registers the req/tc markers and writes trace.json (test id -> markers)."""
from __future__ import annotations

import json


def pytest_configure(config):
    config.addinivalue_line("markers", "req(*ids): requirement IDs this test proves")
    config.addinivalue_line("markers", "tc(*ids): test case IDs this test automates")
    config._trace = {}


def pytest_collection_modifyitems(session, config, items):
    for item in items:
        marks = {"req": [], "tc": []}
        for name in ("req", "tc"):
            for m in item.iter_markers(name):
                marks[name].extend(m.args)
        if marks["req"] or marks["tc"]:
            cls = item.nodeid.rsplit("::", 1)[0].replace("/", ".").removesuffix(".py")
            config._trace[f"{cls}::{item.name}"] = marks


def pytest_unconfigure(config):
    if getattr(config, "_trace", None) is not None:
        with open("trace.json", "w") as f:
            json.dump(config._trace, f, indent=1, sort_keys=True)
