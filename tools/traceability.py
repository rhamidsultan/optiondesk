"""Requirement -> test case -> result matrix from pytest markers and a junit report.

    pytest --junitxml=junit.xml -p tools.trace_plugin      # writes trace.json (markers per test)
    python tools/traceability.py trace.json junit.xml [--strict] > traceability.md

--strict fails on a requirement ID that is not in docs/requirements-ids.txt, on a test case ID that does not
match TC_ID (for example TC-S0-02-3, TC-F-01-1, TC-B-10a-2), and on a marked test with no result in the junit report.
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DELIVERY = "(delivery)"  # tests of delivery chores, which serve no product requirement
TC_ID = re.compile(r"^TC-[A-Z0-9]+-\d{2}[a-z]?-\d+$")


def known_ids(path: Path = ROOT / "docs" / "requirements-ids.txt") -> dict[str, str]:
    ids = {}
    for line in path.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            parts = line.split(None, 1)
            ids[parts[0]] = parts[1] if len(parts) > 1 else ""
    return ids


def results(junit: str) -> dict[str, str]:
    out = {}
    for case in ET.parse(junit).getroot().iter("testcase"):
        name = f"{case.get('classname')}::{case.get('name')}"
        state = "pass"
        for child in case:
            if child.tag in ("failure", "error"):
                state = "FAIL"
            elif child.tag == "skipped":
                state = "skipped"
        out[name] = state
    return out


def matrix(trace: dict[str, dict], res: dict[str, str]) -> dict[str, list[tuple[str, str, str]]]:
    rows: dict[str, list[tuple[str, str, str]]] = {}
    for test, marks in trace.items():
        state = res.get(test, "not run")
        for req in marks.get("req") or [DELIVERY]:
            for tc in marks.get("tc", []) or ["-"]:
                rows.setdefault(req, []).append((tc, test, state))
    return rows


def render(rows: dict[str, list[tuple[str, str, str]]], ids: dict[str, str]) -> str:
    lines = ["| Requirement | Level | Test case | Test | Result |", "| --- | --- | --- | --- | --- |"]
    for req in sorted(rows):
        level = "-" if req == DELIVERY else ids.get(req, "UNKNOWN").split()[0]
        for tc, test, state in sorted(rows[req]):
            lines.append(f"| {req} | {level} | {tc} | `{test}` | {state} |")
    missing = [i for i in ids if i not in rows]
    if missing:
        lines += ["", f"Requirements with no test yet: {', '.join(missing)}"]
    return "\n".join(lines)


def unknown(rows: dict, ids: dict) -> list[str]:
    return sorted(r for r in rows if r not in ids and r != DELIVERY)


def malformed_tcs(rows: dict[str, list[tuple[str, str, str]]]) -> list[str]:
    return sorted({tc for entries in rows.values() for tc, _, _ in entries if tc != "-" and not TC_ID.match(tc)})


def main(argv: list[str]) -> int:
    strict = "--strict" in argv
    args = [a for a in argv if a != "--strict"]
    trace = json.loads(Path(args[0]).read_text())
    ids = known_ids()
    rows = matrix(trace, results(args[1]))
    print(render(rows, ids))
    bad = unknown(rows, ids)
    odd = malformed_tcs(rows)
    missing = sorted({test for entries in rows.values() for _, test, state in entries if state == "not run"})
    if missing:
        print(f"\nMarked tests with no result in junit: {', '.join(missing)}", file=sys.stderr)
    if bad:
        print(f"\nUnknown requirement IDs: {', '.join(bad)}", file=sys.stderr)
    if odd:
        print(f"\nTest case IDs not in the form TC-<PBI>-<n>: {', '.join(odd)}", file=sys.stderr)
    return 1 if strict and (bad or odd or missing) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
