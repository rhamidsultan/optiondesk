"""Fail unless a pull request title names its PBI, for example "feat(rules): dated lot sizes (#12)"."""
from __future__ import annotations

import re
import sys

PATTERN = re.compile(r"\(#\d+\)\s*$")


def ok(title: str) -> bool:
    return bool(PATTERN.search(title.strip()))


if __name__ == "__main__":
    title = " ".join(sys.argv[1:])
    if not ok(title):
        print(f"PR title must name its PBI, ending with (#<issue>): {title!r}")
        sys.exit(1)
