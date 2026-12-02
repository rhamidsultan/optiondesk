"""Fail if any module other than optiondesk/broker/gateway.py touches the broker SDK or the broker's hosts (S0-04 AC6).

    python tools/check_broker_imports.py [SRC_DIR]      # default: src
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

ALLOWED = ("optiondesk", "broker", "gateway.py")
PATTERNS = [
    re.compile(r"^\s*(import|from)\s+kiteconnect\b", re.M),
    re.compile(r"""import_module\(\s*['"]kiteconnect"""),
    re.compile(r"""__import__\(\s*['"]kiteconnect"""),
    re.compile(r"api\.kite\.trade"),
    re.compile(r"kite\.zerodha\.com"),
]


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    text: str


def violations(src: Path) -> list[Violation]:
    found = []
    for path in sorted(src.rglob("*.py")):
        if path.parts[-3:] == ALLOWED:
            continue
        text = path.read_text(errors="ignore")
        for pat in PATTERNS:
            for m in pat.finditer(text):
                line = text.count("\n", 0, m.start()) + 1
                found.append(Violation(path, line, m.group(0).strip()))
    return found


def main(argv: list[str]) -> int:
    bad = violations(Path(argv[0]) if argv else Path("src"))
    for v in bad:
        print(f"{v.path}:{v.line}: broker SDK or host outside optiondesk/broker/gateway.py: {v.text}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
